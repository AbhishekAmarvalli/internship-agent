"""Hackathon section tests: source parsers, fee/mode/near-me labels, merge, rank, cache."""
from __future__ import annotations

import json
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

from internship_agent.hackathons import (
    build_hackathon_results,
    classify_location,
    dedupe_hackathons,
    fetch_devfolio,
    fetch_devpost,
    fetch_dorahacks,
    fetch_hack2skill,
    fetch_hackerearth,
    fetch_kaggle,
    fetch_mlh,
    fetch_techfests,
    fetch_unstop,
    load_hackathon_results,
    mlh_season_for,
    parse_devfolio_detail,
    parse_devfolio_listing,
    parse_devpost_payload,
    parse_dorahacks_payload,
    parse_hack2skill_payload,
    parse_hackerearth_payload,
    parse_kaggle_payload,
    parse_mlh_detail,
    parse_mlh_listing,
    parse_techfests,
    parse_unstop_payload,
    rank_hackathons,
    resolve_country,
    save_hackathon_cache,
    scan_fee_text,
    score_hackathon,
    write_hackathon_results,
)
from internship_agent.hackathons.feeds import collect_hackathons
from internship_agent.hackathons.feeds import (
    DEFAULT_COST_TEXT,
    _apply_devfolio_detail,
    _apply_mlh_detail,
    parse_date_range,
)
from internship_agent.models import Hackathon, Profile

from tests.helpers import make_config

NOW = datetime(2026, 12, 25, 9, 30, tzinfo=timezone.utc)
PROFILE = Profile(
    name="Test Student",
    skills=["Python", "Artificial Intelligence", "JavaScript", "SQL", "Backend"],
)


def _ts(year: int, month: int, day: int) -> int:
    return int(datetime(year, month, day, tzinfo=timezone.utc).timestamp())


def _hack(**overrides) -> Hackathon:
    base = dict(
        id="devfolio:ai-build",
        source="devfolio",
        title="AI Build Weekend",
        org="Campus Club",
        url="https://ai-build.devfolio.co/",
        apply_url="https://ai-build.devfolio.co/",
        mode="offline",
        location="Pune, India",
        city="Pune",
        region="Maharashtra",
        country="India",
        starts_at="2027-01-10",
        ends_at="2027-01-11",
        reg_deadline="2027-01-05",
        cost="free",
        cost_text="Free registration — stated on Devfolio (verify)",
        themes=["Artificial Intelligence"],
        skills=["Python"],
        description="Build AI agents with Python. Beginners welcome.",
        eligibility_text="Open to all undergraduate students",
        fetched_at=NOW.isoformat(),
        caveats=[],
    )
    base.update(overrides)
    return Hackathon(**base)


class HelperTests(unittest.TestCase):
    def test_parse_date_range_variants(self) -> None:
        self.assertEqual(
            parse_date_range("Nov 11, 2026 - Jan 11, 2027", default_year=2026),
            ("2026-11-11", "2027-01-11"),
        )
        self.assertEqual(
            parse_date_range("Jan 9 – 10, 2027", default_year=2026), ("2027-01-09", "2027-01-10")
        )
        self.assertEqual(
            parse_date_range("January 15-16, 2027", default_year=2026), ("2027-01-15", "2027-01-16")
        )
        self.assertEqual(
            parse_date_range("Feb 5 - 6, 2027", default_year=2026), ("2027-02-05", "2027-02-06")
        )
        self.assertEqual(parse_date_range("", default_year=2026), (None, None))
        self.assertEqual(parse_date_range("dates TBA", default_year=2026), (None, None))

    def test_fee_scanning_handles_markdown_and_currencies(self) -> None:
        free = scan_fee_text("**Registration Fee:** Free", "Devfolio")
        self.assertEqual(free[0], "free")
        self.assertIn("Free registration", free[1])
        self.assertIn("Devfolio", free[1])

        paid = scan_fee_text("- **Registration Fee:** \u20b9500", "Devfolio")
        self.assertEqual(paid[0], "paid")
        self.assertIn("\u20b9500", paid[1])
        self.assertEqual((paid[3], paid[4]), (500.0, "INR"))

        usd = scan_fee_text("Registration fee is USD 25 per team", "Example")
        self.assertEqual(usd[0], "paid")
        self.assertEqual((usd[3], usd[4]), (25.0, "USD"))

        no_fee = scan_fee_text("No registration fee for students.", "MLH")
        self.assertEqual(no_fee[0], "free")

        mixed = scan_fee_text("Free registration for students. Registration fee: \u20b9200 for professionals.", "Example")
        self.assertEqual(mixed[0], "unknown")
        self.assertIn("mixed", mixed[2].casefold())

        unknown = scan_fee_text("Join us for a weekend of building!", "Example")
        self.assertEqual(unknown[:2], ("unknown", DEFAULT_COST_TEXT))

    def test_country_resolution_is_conservative(self) -> None:
        self.assertEqual(resolve_country(location="Pune, Maharashtra, India"), "India")
        self.assertEqual(resolve_country(location="Chennai, Tamil Nadu"), "India")
        self.assertEqual(resolve_country(location="Berlin, Germany"), "Germany")
        self.assertEqual(resolve_country(location="Toronto, Ontario"), "Canada")
        self.assertEqual(resolve_country(location="Austin, TX"), "United States")
        self.assertEqual(resolve_country(location="Somewhere remote"), "")
        self.assertEqual(resolve_country(city="Pune", region="Maharashtra"), "India")


class SourceParserTests(unittest.TestCase):
    def test_devpost_payload(self) -> None:
        payload = {
            "hackathons": [
                {
                    "id": 101,
                    "title": "Agentic AI Sprint",
                    "url": "https://agentic-ai.devpost.com/",
                    "displayed_location": {"location": "Online"},
                    "submission_period_dates": "Nov 11, 2026 - Jan 11, 2027",
                    "themes": [{"name": "Artificial Intelligence"}, {"name": "Machine Learning"}],
                    "prize_amount": "$10,000",
                    "organization_name": "Cognizant",
                    "invite_only": False,
                },
                {
                    "id": 102,
                    "title": "Pune Campus Build",
                    "url": "https://pune-build.devpost.com/",
                    "displayed_location": {"location": "Pune, Maharashtra, India"},
                    "submission_period_dates": "Jan 8 - 9, 2027",
                    "themes": [],
                    "prize_amount": "$0",
                    "organization_name": "",
                    "invite_only": True,
                },
                {
                    "id": 103,
                    "title": "Old Hack",
                    "url": "https://old.devpost.com/",
                    "displayed_location": {"location": "Online"},
                    "submission_period_dates": "Jan 1 - 2, 2026",
                },
                {"id": 104, "title": "No URL", "url": "not-a-url"},
            ]
        }
        items = parse_devpost_payload(payload, now=NOW)
        self.assertEqual([h.id for h in items], ["devpost:101", "devpost:102"])
        first, second = items
        self.assertEqual(first.mode, "online")
        self.assertEqual(first.location, "Online")
        self.assertEqual(first.country, "")
        self.assertEqual(first.org, "Cognizant")
        self.assertEqual((first.starts_at, first.ends_at), ("2026-11-11", "2027-01-11"))
        self.assertIn("$10,000 total prize pool", first.prize_text)
        self.assertEqual(first.cost, "unknown")
        self.assertEqual(first.cost_text, DEFAULT_COST_TEXT)
        self.assertIn("Artificial Intelligence", first.themes)

        self.assertEqual(second.mode, "offline")
        self.assertEqual((second.country, second.city), ("India", "Pune"))
        self.assertTrue(second.invite_only)
        self.assertTrue(any("Invite-only" in c for c in second.caveats))
        self.assertIn("No cash prize", second.prize_text)

    def test_devfolio_listing_and_detail_enrichment(self) -> None:
        listing = {
            "props": {
                "pageProps": {
                    "dehydratedState": {
                        "queries": [
                            {
                                "state": {
                                    "data": {
                                        "open_hackathons": [
                                            {
                                                "uuid": "u1",
                                                "slug": "hacksprint-3",
                                                "name": "Hacksprint 3.0",
                                                "type": "HACKATHON",
                                                "starts_at": "2027-02-05T00:00:00Z",
                                                "ends_at": "2027-02-06T00:00:00Z",
                                                "is_online": False,
                                                "themes": [{"theme": {"name": "Open Innovation"}}],
                                                "settings": {
                                                    "reg_ends_at": "2026-12-28T00:00:00Z",
                                                    "external_apply_url": "",
                                                },
                                            },
                                            {
                                                "uuid": "u2",
                                                "slug": "old-one",
                                                "name": "Old Hack",
                                                "type": "HACKATHON",
                                                "ends_at": "2025-01-01T00:00:00Z",
                                            },
                                            {"uuid": "u3", "slug": "job-one", "name": "Not a hack", "type": "JOB"},
                                        ],
                                        "upcoming_hackathons": [],
                                    }
                                }
                            }
                        ]
                    }
                }
            }
        }
        items = parse_devfolio_listing(listing, now=NOW)
        self.assertEqual([h.id for h in items], ["devfolio:hacksprint-3"])
        item = items[0]
        self.assertEqual((item.mode, item.cost, item.location), ("offline", "unknown", ""))
        self.assertEqual(item.url, "https://hacksprint-3.devfolio.co/")
        self.assertEqual(item.reg_deadline, "2026-12-28")
        self.assertEqual(item.themes, ["Open Innovation"])

        detail = {
            "props": {
                "pageProps": {
                    "hackathon": {
                        "city": None,
                        "country": None,
                        "location": None,
                        "is_online": False,
                        "mode": None,
                        "settings": {"is_hybrid": False, "external_apply_url": "https://hacksprint.tech/apply"},
                        "team_min": 2,
                        "team_max": 5,
                        "tagline": "Build Bold. Ride Beyond.",
                        "desc": (
                            "## About HackSprint 3.0\n"
                            "A national-level hackathon from across India.\n"
                            "- **Mode:** Online Preliminary Round + Offline Final Round\n"
                            "- **Final Venue:** Karpagam Academy of Higher Education (KAHE), Coimbatore, Tamil Nadu\n"
                            "- **Final Duration:** 36 Hours\n"
                            "- **Team Size:** 2\u20135 members\n"
                            "- **Registration Fee:** Free\n"
                            "- **Application Deadline:** 28 December 2026"
                        ),
                        "faqs": [],
                        "themes": [],
                    }
                }
            }
        }
        info = parse_devfolio_detail(detail)
        self.assertEqual(info["cost"], "free")
        self.assertTrue(info["desc_hybrid"])
        self.assertIn("Karpagam Academy", info["venue_hint"])
        self.assertEqual(info["external_apply_url"], "https://hacksprint.tech/apply")

        _apply_devfolio_detail(item, info)
        self.assertEqual(item.mode, "hybrid")
        self.assertEqual(item.cost, "free")
        self.assertEqual(item.country, "India")
        self.assertIn("Karpagam Academy", item.venue)
        self.assertIn("Coimbatore", item.location)
        self.assertEqual(item.apply_url, "https://hacksprint.tech/apply")
        self.assertEqual(item.team_text, "Teams of 2\u20135 members")
        self.assertIn("HackSprint", item.description)

    def test_devfolio_detail_faq_fee_and_missing_detail_caveat(self) -> None:
        payload = {
            "props": {
                "pageProps": {
                    "hackathon": {
                        "city": "Pune",
                        "country": "India",
                        "location": "COEP Campus",
                        "is_online": False,
                        "settings": {"is_hybrid": True},
                        "desc": "A campus hackathon.",
                        "faqs": [{"question": "Is there a fee?", "answer": "No registration fee for students."}],
                        "themes": [{"theme": {"name": "Web3"}}],
                    }
                }
            }
        }
        info = parse_devfolio_detail(payload)
        self.assertEqual(info["cost"], "free")
        self.assertTrue(info["is_hybrid"])
        self.assertEqual(info["city"], "Pune")

        bare = _hack(source="devfolio", mode="offline", location="", city="", region="", country="")
        _apply_devfolio_detail(bare, {})
        self.assertTrue(any("detail page could not be loaded" in c for c in bare.caveats))

    def test_mlh_listing_detail_and_season(self) -> None:
        self.assertEqual(mlh_season_for(datetime(2026, 12, 25, tzinfo=timezone.utc)), 2027)
        self.assertEqual(mlh_season_for(datetime(2026, 7, 1, tzinfo=timezone.utc)), 2026)

        season = 2027
        listing = """
# MLH Season 2027

## Upcoming Events

| Event | Dates | Location | Format |
| --- | --- | --- | --- |
| [DeFy'27](https://www.mlh.com/events/defy-27.md) | Jan 9 – 10, 2027 | Chennai, Tamil Nadu | In Person |
| [Global Build](https://events.mlh.io/events/global-build) | Jan 20 – 22, 2027 | Online | Digital |
| [Techacks 5.0](https://www.mlh.com/events/techacks-5.md) | Jan 15 – 16, 2027 | Rajpura, Punjab | In Person |
| [Past Event](https://www.mlh.com/events/past.md) | Dec 1 – 2, 2026 | Pune, India | In Person |

## Past Events

| Event | Dates | Location | Format |
| --- | --- | --- | --- |
| [Older](https://www.mlh.com/events/older.md) | Oct 1 – 2, 2026 | Delhi, India | In Person |
"""
        items = parse_mlh_listing(listing, season, now=NOW)
        self.assertEqual([h.id for h in items], ["mlh:defy-27", "mlh:global-build", "mlh:techacks-5"])
        defy, glob, tech = items
        self.assertEqual((defy.mode, defy.city, defy.region, defy.country), ("offline", "Chennai", "Tamil Nadu", "India"))
        self.assertEqual(defy.url, "https://www.mlh.com/events/defy-27")
        self.assertEqual(defy.org, "MLH season 2027")
        self.assertEqual((defy.starts_at, defy.ends_at), ("2027-01-09", "2027-01-10"))
        self.assertEqual(glob.mode, "online")
        self.assertEqual(glob.location, "Online")
        self.assertEqual(tech.country, "India")

        detail_md = """
# DeFy'27

- **Dates:** Jan 9 – 10, 2027
- **Location:** Chennai, Tamil Nadu
- **Format:** In Person

[Registration and check-in on the event website](https://defy27.example.com/register)

## Prize Categories

- [Best AI Project](https://example.com/ai)
- [Best Web App](https://example.com/web)
"""
        info = parse_mlh_detail(detail_md)
        self.assertEqual(info["apply_url"], "https://defy27.example.com/register")
        self.assertEqual(info["format_text"], "In Person")
        self.assertEqual(info["location_text"], "Chennai, Tamil Nadu")
        self.assertEqual(info["dates_text"], "Jan 9 – 10, 2027")
        self.assertEqual(len(info["prize_categories"]), 2)

        _apply_mlh_detail(defy, info)
        self.assertEqual(defy.apply_url, "https://defy27.example.com/register")
        self.assertEqual(defy.mode, "offline")
        self.assertEqual((defy.city, defy.country), ("Chennai", "India"))
        self.assertEqual(defy.cost, "unknown")
        self.assertEqual(defy.prize_text, "2 prize categories listed on MLH (verify)")
        self.assertIn("Prize categories: Best AI Project", defy.description)
        self.assertFalse(any("Format not stated" in c for c in defy.caveats))

        # A detail page that states fees and format resolves caveats from the listing.
        unknown_item = parse_mlh_listing(
            "## Upcoming Events\n| Event | Dates | Location | Format |\n| --- | --- | --- | --- |\n"
            "| [Mystery Hack](https://www.mlh.com/events/mystery.md) | Feb 1 – 2, 2027 | TBA | TBA |\n",
            season,
            now=NOW,
        )[0]
        self.assertEqual(unknown_item.mode, "unknown")
        self.assertTrue(any("Format not stated on MLH" in c for c in unknown_item.caveats))
        _apply_mlh_detail(
            unknown_item,
            parse_mlh_detail(
                "- **Dates:** Feb 1 – 2, 2027\n- **Location:** Pune, Maharashtra\n- **Format:** Hybrid\n"
                "Registration is free for all participants.\n"
            ),
        )
        self.assertEqual(unknown_item.mode, "hybrid")
        self.assertEqual(unknown_item.country, "India")
        self.assertEqual(unknown_item.cost, "free")
        self.assertFalse(any("Format not stated" in c for c in unknown_item.caveats))

    def test_unstop_payload_free_paid_and_gates(self) -> None:
        payload = {
            "data": {
                "data": [
                    {
                        "id": 1872189,
                        "title": "CodeDreamer Hackathon",
                        "seo_url": "https://unstop.com/hackathons/codedreamer-1872189",
                        "region": "online",
                        "start_date": "2026-12-18",
                        "end_date": "2027-01-20",
                        "regn_open": 1,
                        "isPaid": False,
                        "payment_services": [],
                        "regnRequirements": {
                            "end_regn_dt": "2027-01-14",
                            "min_team_size": 1,
                            "max_team_size": 4,
                        },
                        "organisation": {"name": "JustCode"},
                        "required_skills": [{"skill": "Python"}, {"skill": "AI"}],
                        "filters": [{"type": "eligible", "name": "Engineering Students"}],
                        "prizes": [{"cash": 15000, "currencyCode": "INR"}],
                        "details": "<p>Build AI agents with Python</p>",
                    },
                    {
                        "id": 2000001,
                        "title": "Pune Robotics Jam",
                        "seo_url": "https://unstop.com/hackathons/pune-robotics-2000001",
                        "region": "offline",
                        "start_date": "2027-01-10",
                        "end_date": "2027-01-11",
                        "regn_open": 1,
                        "isPaid": True,
                        "payment_services": [{"amount": 299, "required": True}],
                        "regnRequirements": {"end_regn_dt": "2027-01-05"},
                        "address_with_country_logo": {
                            "address": "COEP Campus",
                            "city": "Pune",
                            "state": "Maharashtra",
                            "country": {"name": "India"},
                        },
                        "organisation": "Robotics Club",
                    },
                    {
                        "id": 2000002,
                        "title": "Paid Flag Only",
                        "seo_url": "https://unstop.com/hackathons/paid-flag-only-2000002",
                        "region": "online",
                        "start_date": "2027-02-01",
                        "end_date": "2027-02-05",
                        "isPaid": True,
                        "payment_services": [],
                        "regnRequirements": {"end_regn_dt": "2027-01-20"},
                        "filters": [{"type": "eligible", "name": "Postgraduate"}],
                    },
                    {
                        "id": 2000003,
                        "title": "Registration Passed",
                        "seo_url": "https://unstop.com/hackathons/registration-passed-2000003",
                        "region": "online",
                        "start_date": "2027-01-01",
                        "end_date": "2027-01-03",
                        "isPaid": False,
                        "regnRequirements": {"end_regn_dt": "2026-12-20"},
                    },
                ]
            }
        }
        items = parse_unstop_payload(payload, now=NOW)
        self.assertEqual([h.id for h in items], ["unstop:1872189", "unstop:2000001", "unstop:2000002"])
        free, paid, flag_only = items

        self.assertEqual((free.mode, free.cost, free.location), ("online", "free", "Online"))
        self.assertEqual(free.reg_deadline, "2027-01-14")
        self.assertEqual(free.skills, ["Python", "AI"])
        self.assertEqual(free.eligibility_text, "Engineering Students")
        self.assertEqual(free.team_text, "Teams of 1\u20134")
        self.assertIn("15,000", free.prize_text)
        self.assertIn("Build AI agents with Python", free.description)
        self.assertTrue(any("no registration payment" in c for c in free.caveats))

        self.assertEqual((paid.mode, paid.cost), ("offline", "paid"))
        self.assertEqual((paid.city, paid.region, paid.country), ("Pune", "Maharashtra", "India"))
        self.assertEqual((paid.fee_amount, paid.fee_currency), (299.0, "INR"))
        self.assertIn("\u20b9299", paid.cost_text)
        self.assertTrue(any("currency is assumed INR" in c for c in paid.caveats))

        self.assertEqual(flag_only.cost, "paid")
        self.assertIn("amount not stated", flag_only.cost_text)
        self.assertTrue(any("postgraduate" in c.casefold() for c in flag_only.caveats))

    def test_dorahacks_payload(self) -> None:
        payload = {
            "count": 5,
            "results": [
                {
                    "id": 2523,
                    "uname": "lnmhacks-9",
                    "title": "LNMHacks 9.0",
                    "owner": {"name": "LNMIIT"},
                    "venue_form": "IRL",
                    "venue_name": "LNMIIT",
                    "venue_address": "Rupa ki Nangal, Jaipur, Rajasthan",
                    "venue_country_id": 95,
                    "timeline_start": _ts(2027, 1, 22),
                    "timeline_end": _ts(2027, 1, 24),
                    "timeline_pre_register": _ts(2027, 1, 22),
                    "bonus_price": 100000,
                    "bonus_token": "INR",
                    "tags": "AI,Web3",
                    "visibility": 0,
                    "winner_announced": False,
                },
                {
                    "id": 2524,
                    "uname": "global-virtual",
                    "title": "Global Virtual Build",
                    "owner": {"name": "DoraHost"},
                    "venue_form": "Virtual",
                    "timeline_start": _ts(2027, 1, 10),
                    "timeline_end": _ts(2027, 1, 12),
                    "timeline_pre_register": _ts(2027, 1, 8),
                    "bonus_price": 0,
                    "tags": "AI",
                    "visibility": 0,
                },
                {
                    "id": 2525,
                    "uname": "ended-one",
                    "title": "Ended Hack",
                    "venue_form": "Virtual",
                    "timeline_end": _ts(2026, 12, 1),
                    "visibility": 0,
                },
                {
                    "id": 2526,
                    "uname": "winner-announced",
                    "title": "Winner Already Announced",
                    "venue_form": "Virtual",
                    "timeline_end": _ts(2027, 2, 1),
                    "visibility": 0,
                    "winner_announced": True,
                },
                {"id": 2527, "uname": "private", "title": "Private Hack", "venue_form": "Virtual", "visibility": 1},
            ],
        }
        items = parse_dorahacks_payload(payload, now=NOW)
        self.assertEqual([h.id for h in items], ["dorahacks:2523", "dorahacks:2524"])
        irl, virtual = items
        self.assertEqual(irl.mode, "offline")
        self.assertEqual(irl.country, "India")
        self.assertIn("LNMIIT", irl.location)
        self.assertEqual((irl.starts_at, irl.ends_at, irl.reg_deadline), ("2027-01-22", "2027-01-24", "2027-01-22"))
        self.assertIn("100,000 INR", irl.prize_text)
        self.assertEqual(irl.themes, ["AI", "Web3"])
        self.assertEqual(irl.url, "https://dorahacks.io/hackathon/lnmhacks-9")
        self.assertEqual(virtual.mode, "online")
        self.assertEqual(virtual.location, "Online")
        self.assertIn("No prize/bonus", virtual.prize_text)


class NearMeAndRankingTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.cfg = make_config(self.tmp.name, "")

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_classify_location_tiers(self) -> None:
        online = classify_location(_hack(mode="online", location="Online", city="", region="", country=""), self.cfg)
        self.assertEqual((online["tier"], online["near_me"]), ("online", False))
        self.assertEqual(online["label"], "Online — join from anywhere")

        near = classify_location(_hack(), self.cfg)
        self.assertEqual((near["tier"], near["near_me"]), ("near", True))
        self.assertEqual(near["label"], "Near you — Pune, India")
        self.assertIn("No home city is saved", near["note"])

        abroad = classify_location(_hack(country="Germany", city="Berlin", region="", location="Berlin, Germany"), self.cfg)
        self.assertEqual((abroad["tier"], abroad["near_me"]), ("abroad", False))
        self.assertEqual(abroad["label"], "Outside India — not near you")

        hybrid_abroad = classify_location(
            _hack(mode="hybrid", country="Germany", city="Berlin", region="", location="Berlin, Germany"), self.cfg
        )
        self.assertEqual(hybrid_abroad["tier"], "abroad")
        self.assertIn("online option", hybrid_abroad["note"])

        unknown = classify_location(_hack(location="", city="", region="", country="", venue=""), self.cfg)
        self.assertEqual((unknown["tier"], unknown["near_me"]), ("unknown", False))
        self.assertEqual(unknown["label"], "Location not stated — verify")

        # Saved home city / region narrows near-me without inventing a city.
        cfg_city = make_config(
            self.tmp.name + "/city",
            '[hackathons]\nhome_country = "India"\nhome_city = "Pune"\n',
        )
        match = classify_location(_hack(), cfg_city)
        self.assertEqual((match["tier"], match["near_me"]), ("near", True))
        self.assertEqual(match["label"], "Near you — Pune, India")
        self.assertIn("home city (Pune)", match["note"])

        mismatch = classify_location(_hack(), make_config(self.tmp.name + "/mumbai", '[hackathons]\nhome_city = "Mumbai"\n'))
        self.assertEqual((mismatch["tier"], mismatch["near_me"]), ("home_country", False))
        self.assertIn("not near Mumbai", mismatch["label"])

        cfg_region = make_config(self.tmp.name + "/region", '[hackathons]\nhome_region = "Maharashtra"\n')
        region = classify_location(_hack(), cfg_region)
        self.assertEqual((region["tier"], region["near_me"]), ("near", True))
        self.assertEqual(region["label"], "Near you — Maharashtra, India")

        # A different home country makes an Indian event "abroad".
        cfg_de = make_config(self.tmp.name + "/de", '[hackathons]\nhome_country = "Germany"\n')
        self.assertEqual(classify_location(_hack(), cfg_de)["tier"], "abroad")

    def test_free_near_beats_paid_abroad_and_breakdown_is_complete(self) -> None:
        near_free = score_hackathon(_hack(), PROFILE, self.cfg, NOW)
        abroad_paid = score_hackathon(
            _hack(
                id="x:paid", country="Germany", city="Berlin", region="", location="Berlin, Germany",
                cost="paid", cost_text="Paid registration — €25 listed on Devfolio (verify)", fee_amount=25.0, fee_currency="EUR",
                description="Enterprise blockchain summit for professionals only.",
                eligibility_text="Working professionals only",
                themes=["Web3/Blockchain"], skills=[],
            ),
            PROFILE,
            self.cfg,
            NOW,
        )
        self.assertGreater(near_free["score"], abroad_paid["score"])
        self.assertLessEqual(near_free["score"], 100.0)
        self.assertGreaterEqual(abroad_paid["score"], 0.0)
        self.assertTrue(near_free["near_me"])
        self.assertFalse(abroad_paid["near_me"])
        self.assertEqual(near_free["mode_label"], "In person")
        self.assertEqual(near_free["cost_label"], "Free")
        self.assertEqual(abroad_paid["cost_label"], "Paid")
        self.assertEqual(near_free["near_label"], "Near you — Pune, India")
        self.assertEqual(abroad_paid["near_label"], "Outside India — not near you")
        b = near_free["breakdown"]
        for key in ("skills", "relevance", "access", "cost", "timing", "beginner", "matched_skills",
                    "matched_learning", "matched_domains", "weights", "raw_score", "multiplier", "gates"):
            self.assertIn(key, b)
        self.assertIn("Python", b["matched_skills"])
        self.assertTrue(b["matched_learning"])
        self.assertIn("Artificial Intelligence", b["matched_learning"])
        self.assertIn("AI/ML", b["matched_domains"])
        self.assertEqual(near_free["apply_url"], "https://ai-build.devfolio.co/")
        self.assertEqual(near_free["status"], "upcoming")
        self.assertEqual(near_free["deadline"], "2027-01-05")
        self.assertEqual(near_free["deadline_kind"], "registration")
        self.assertTrue(any("Free registration" in r for r in near_free["reasons"]))
        self.assertTrue(any("Paid registration listed" in c for c in abroad_paid["caveats"]))
        self.assertTrue(any("professionals only" in c.casefold() for c in abroad_paid["caveats"]))
        self.assertEqual(abroad_paid["cost_text"], "Paid registration — €25 listed on Devfolio (verify)")

    def test_invite_only_and_passed_deadlines_are_gated(self) -> None:
        normal = score_hackathon(_hack(), PROFILE, self.cfg, NOW)
        invite = score_hackathon(_hack(id="x:invite", invite_only=True), PROFILE, self.cfg, NOW)
        self.assertIn("Invite-only — you need an invitation to join", invite["breakdown"]["gates"])
        self.assertAlmostEqual(invite["breakdown"]["multiplier"], 0.55)
        self.assertLess(invite["score"], normal["score"])
        self.assertTrue(any(c.startswith("Invite-only") for c in invite["caveats"]))

        passed = score_hackathon(_hack(id="x:passed", reg_deadline="2026-12-20"), PROFILE, self.cfg, NOW)
        self.assertEqual(passed["status"], "reg_closed")
        self.assertTrue(passed["expired"])
        self.assertIn("passed", passed["status_label"])
        self.assertIn("Registration deadline listed as passed — verify whether late entry is possible", passed["breakdown"]["gates"])
        self.assertAlmostEqual(passed["breakdown"]["multiplier"], 0.5)
        self.assertLess(passed["days_left"], 0)

        # No registration deadline: an in-progress event closes at its end date.
        in_progress = score_hackathon(
            _hack(id="x:now", starts_at="2026-12-20", ends_at="2026-12-30", reg_deadline=None),
            PROFILE, self.cfg, NOW,
        )
        self.assertEqual(in_progress["status"], "in_progress")
        self.assertEqual(in_progress["deadline"], "2026-12-30")
        self.assertEqual(in_progress["deadline_kind"], "submission")
        self.assertIn("In progress", in_progress["status_label"])

        ended = score_hackathon(
            _hack(id="x:ended", starts_at="2026-12-01", ends_at="2026-12-05", reg_deadline=None),
            PROFILE, self.cfg, NOW,
        )
        self.assertEqual(ended["status"], "ended")
        self.assertTrue(ended["expired"])
        self.assertIn("Event dates have passed — verify", ended["breakdown"]["gates"])

        unknown_dates = score_hackathon(
            _hack(id="x:tba", starts_at="", ends_at="", reg_deadline=None), PROFILE, self.cfg, NOW
        )
        self.assertEqual(unknown_dates["status"], "unknown")
        self.assertEqual(unknown_dates["status_label"], "Dates not stated — verify")
        self.assertIsNone(unknown_dates["deadline"])

    def test_eligibility_restrictions_become_caveats_not_rejections(self) -> None:
        hs = score_hackathon(
            _hack(eligibility_text="", description="High school students only. Build with Python."),
            PROFILE, self.cfg, NOW,
        )
        self.assertGreater(hs["score"], 0)
        self.assertTrue(any("high-school" in c.casefold() for c in hs["caveats"]))
        self.assertEqual(hs["breakdown"]["gates"], [])

        unstated = score_hackathon(_hack(eligibility_text="", description="Build with Python and AI."), PROFILE, self.cfg, NOW)
        self.assertIn("Eligibility not stated — verify", unstated["eligibility_note"])
        self.assertTrue(any("Eligibility not stated by the source" in c for c in unstated["caveats"]))

    def test_rank_sorts_by_score_then_deadline(self) -> None:
        rows = rank_hackathons(
            [
                _hack(id="a:slow", title="AI Build A", reg_deadline="2027-02-01"),
                _hack(id="b:fast", title="AI Build B", reg_deadline="2027-01-02"),
                _hack(id="c:far", title="Enterprise Summit", mode="online", location="Online", city="", region="",
                      country="", cost="paid", cost_text="Paid — $50", description="Blockchain for professionals only.",
                      themes=[], skills=[], eligibility_text="Professionals only"),
            ],
            PROFILE,
            self.cfg,
            now=NOW,
        )
        self.assertEqual(rows[0]["id"], "b:fast")
        self.assertEqual(rows[-1]["id"], "c:far")
        self.assertGreaterEqual(rows[0]["score"], rows[1]["score"])


class ExtraSourceTests(unittest.TestCase):
    def test_hackerearth_filters_to_hackathons_and_drops_past(self) -> None:
        payload = {
            "data": [
                {
                    "title": "AI Build Sprint", "slug": "ai-build", "type": "Hackathon",
                    "start": "2026-12-20 00:00:00", "end": "2027-01-10 00:00:00",
                    "url": "https://www.hackerearth.com/challenges/hackathon/ai-build/",
                    "company_name": "Acme", "min_team_size": 1, "max_team_size": 4,
                },
                {
                    "title": "Hiring Challenge", "slug": "hire", "type": "Hiring",
                    "start": "2026-12-20 00:00:00", "end": "2027-01-10 00:00:00",
                    "url": "https://www.hackerearth.com/challenges/hiring/hire/",
                },
                {
                    "title": "Past Hack", "slug": "past", "type": "Hackathon",
                    "start": "2026-01-01 00:00:00", "end": "2026-02-01 00:00:00",
                    "url": "https://www.hackerearth.com/challenges/hackathon/past/",
                },
            ]
        }
        items = parse_hackerearth_payload(payload, now=NOW)
        self.assertEqual([h.id for h in items], ["hackerearth:ai-build"])
        h = items[0]
        self.assertEqual(h.source, "hackerearth")
        self.assertEqual(h.org, "Acme")
        self.assertEqual((h.team_min, h.team_max), (1, 4))
        self.assertIn("Solo or teams", h.team_text)
        self.assertEqual((h.starts_at, h.ends_at), ("2026-12-20", "2027-01-10"))
        self.assertEqual(h.cost, "unknown")
        self.assertEqual(h.mode, "unknown")

    def test_hack2skill_modes_tickets_team_and_status(self) -> None:
        payload = {
            "success": True,
            "data": {
                "flagshipEvents": [
                    {
                        "_id": "ev1", "eventUrl": "ai-build", "title": "AI Build",
                        "status": "APPROVED",
                        "registrationStart": "2026-12-01T00:00:00.000Z",
                        "registrationEnd": "2027-01-05T00:00:00.000Z",
                        "customEventUrl": "https://hack2skill.com/event/ai-build",
                        "tags": {
                            "mode": {"value": "VIRTUAL"},
                            "ticket": {"value": "FREE"},
                            "teamSize": {"min": 1, "max": 4, "isHidden": False},
                            "technology": {"value": ["AI", "Web"]},
                        },
                    },
                    {
                        "_id": "ev2", "eventUrl": "paid-offline", "title": "Paid Offline",
                        "status": "APPROVED", "registrationEnd": "2027-01-05T00:00:00.000Z",
                        "tags": {
                            "mode": {"value": "IN_PERSON"},
                            "ticket": {"value": "PAID"},
                            "teamSize": {"min": 2, "max": 3},
                        },
                    },
                    {
                        "_id": "ev3", "eventUrl": "old", "title": "Closed Reg",
                        "status": "APPROVED", "registrationEnd": "2026-01-01T00:00:00.000Z",
                        "tags": {},
                    },
                    {
                        "_id": "ev4", "eventUrl": "pending", "title": "Pending",
                        "status": "PENDING", "registrationEnd": "2027-01-05T00:00:00.000Z",
                        "tags": {},
                    },
                ],
                "communityEvents": [
                    {
                        "_id": "ev5", "eventUrl": "comm", "title": "Community Hybrid",
                        "status": "APPROVED", "registrationEnd": "2027-01-05T00:00:00.000Z",
                        "tags": {"mode": {"value": "HYBRID"}, "ticket": {"value": "FREE"}},
                    }
                ],
            },
        }
        items = parse_hack2skill_payload(payload, now=NOW)
        self.assertEqual([h.id for h in items], ["hack2skill:ev1", "hack2skill:ev2", "hack2skill:ev5"])
        a, b, c = items
        self.assertEqual((a.mode, a.cost, a.team_min, a.team_max), ("online", "free", 1, 4))
        self.assertEqual(a.url, "https://hack2skill.com/event/ai-build")
        self.assertEqual(a.themes, ["AI", "Web"])
        self.assertEqual(a.reg_deadline, "2027-01-05")
        self.assertEqual((b.mode, b.cost, b.team_min, b.team_max), ("offline", "paid", 2, 3))
        self.assertEqual(b.url, "https://hack2skill.com/event/paid-offline")
        self.assertEqual((c.mode, c.cost), ("hybrid", "free"))

    def test_kaggle_rewards_team_and_deadline(self) -> None:
        payload = {
            "competitions": [
                {
                    "id": 123, "competitionName": "ai-2027", "title": "AI Challenge 2027",
                    "briefDescription": "Build models.",
                    "dateEnabled": "2026-12-20T00:00:00Z", "deadline": "2027-01-15T00:00:00Z",
                    "maxTeamSize": 5, "reward": {"id": "USD", "quantity": 50000},
                    "hostName": "Acme", "categories": [{"name": "ai", "displayName": "Artificial Intelligence"}],
                },
                {
                    "id": 124, "competitionName": "past", "title": "Past",
                    "deadline": "2026-01-01T00:00:00Z", "reward": {"id": "KUDOS"},
                    "hostName": "X",
                },
                {
                    "id": 125, "competitionName": "swag", "title": "Swag Sprint",
                    "deadline": "2027-02-01T00:00:00Z", "maxTeamSize": 1,
                    "reward": {"id": "SWAG", "quantity": 3},
                    "organization": {"name": "Org Name"},
                },
            ]
        }
        items = parse_kaggle_payload(payload, now=NOW)
        self.assertEqual([h.id for h in items], ["kaggle:123", "kaggle:125"])
        a, b = items
        self.assertIn("$50,000", a.prize_text)
        self.assertEqual((a.starts_at, a.ends_at, a.reg_deadline), ("2026-12-20", "2027-01-15", None))
        self.assertEqual((a.team_min, a.team_max), (1, 5))
        self.assertEqual(a.org, "Acme")
        self.assertEqual(a.themes, ["Artificial Intelligence"])
        self.assertEqual(a.url, "https://www.kaggle.com/competitions/ai-2027")
        self.assertEqual((a.mode, a.cost), ("online", "unknown"))
        self.assertIn("3 swag prizes", b.prize_text)
        self.assertEqual(b.org, "Org Name")
        self.assertEqual((b.team_min, b.team_max), (1, 1))

    def test_techfests_curated_and_extra_json(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        cfg = make_config(tmp.name, "")
        Path(cfg.data_dir).mkdir(parents=True, exist_ok=True)
        (Path(cfg.data_dir) / "techfests.json").write_text(
            json.dumps([
                {"id": "campus-1", "title": "Campus AI Fest", "url": "https://campus.example/fest",
                 "cost": "free", "team_min": 2, "team_max": 4, "mode": "offline", "country": "India"},
                {"title": "Bad URL", "url": "ftp://nope"},
            ]),
            encoding="utf-8",
        )
        items = fetch_techfests(cfg, now=NOW)
        ids = [h.id for h in items]
        self.assertIn("techfests:sih", ids)
        self.assertIn("techfests:campus-1", ids)
        self.assertEqual(len(ids), 2)
        sih = next(h for h in items if h.id == "techfests:sih")
        self.assertEqual(sih.cost, "free")
        self.assertEqual((sih.team_min, sih.team_max), (6, 6))
        extra = next(h for h in items if h.id == "techfests:campus-1")
        self.assertEqual((extra.team_min, extra.team_max), (2, 4))
        self.assertTrue(extra.caveats)
        self.assertEqual(parse_techfests([{"title": "", "url": "x"}]), [])


class DedupeAndBuildTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.cfg = make_config(
            self.tmp.name,
            """
[hackathons]
min_score = 25.0
max_dashboard_items = 40
cli_items = 10
home_country = "India"
""",
        )

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_dedupe_merges_same_event_and_keeps_conflicting_fees_unknown(self) -> None:
        mlh = _hack(
            id="mlh:techacks-5", source="mlh", title="Techacks 5.0", org="MLH season 2027",
            url="https://events.mlh.io/events/techacks-5", apply_url="https://events.mlh.io/events/techacks-5",
            mode="offline", city="Rajpura", region="Punjab", country="India", location="Rajpura, Punjab, India",
            venue="Rajpura, Punjab", starts_at="2027-01-15", ends_at="2027-01-16",
            reg_deadline=None, cost="unknown", cost_text=DEFAULT_COST_TEXT, themes=[], description="",
            eligibility_text="", caveats=["Eligibility not stated by the source — check that students can participate"],
        )
        devfolio = _hack(
            id="devfolio:techacks-5", source="devfolio", title="Techacks 5.0", org="Thapar",
            url="https://techacks-5.devfolio.co/", apply_url="https://techacks.tech",
            mode="offline", city="", region="", country="India", location="Punjab, India",
            starts_at="2027-01-15", ends_at="2027-01-16", reg_deadline="2026-12-31",
            cost="free", cost_text="Free registration — stated on Devfolio (verify)",
            cost_evidence="Registration Fee: Free", themes=["AI/ML"], description="A 36-hour hackathon with prizes.",
            prize_text="₹50,000 prize pool", caveats=[],
        )
        different_dates = _hack(
            id="mlh:techacks-6", source="mlh", title="Techacks 5.0", org="MLH season 2028",
            starts_at="2028-01-15", ends_at="2028-01-16", reg_deadline=None,
            cost="unknown", cost_text=DEFAULT_COST_TEXT, description="",
        )
        merged = dedupe_hackathons([mlh, devfolio, different_dates])
        self.assertEqual(len(merged), 2)
        combined = next(h for h in merged if h.ends_at == "2027-01-16")
        self.assertEqual(combined.id, "devfolio:techacks-5")
        self.assertEqual(combined.source, "devfolio")
        self.assertEqual(combined.cost, "free")
        self.assertEqual(combined.org, "Thapar")
        self.assertEqual(combined.reg_deadline, "2026-12-31")
        self.assertEqual(combined.apply_url, "https://techacks.tech")
        self.assertEqual(combined.prize_text, "₹50,000 prize pool")
        self.assertIn("MLH", combined.also_on)
        self.assertIn("A 36-hour hackathon", combined.description)

        conflict = dedupe_hackathons(
            [
                _hack(
                    id="mlh:techacks-5", source="mlh", title="Techacks 5.0", org="MLH season 2027",
                    mode="offline", city="Rajpura", region="Punjab", country="India",
                    location="Rajpura, Punjab, India", starts_at="2027-01-15", ends_at="2027-01-16",
                    reg_deadline=None, cost="free", cost_text="Free — MLH page says free registration",
                    description="", themes=[], skills=[], eligibility_text="", caveats=[],
                ),
                _hack(id="devfolio:paid", source="devfolio", title="Techacks 5.0", starts_at="2027-01-15",
                      ends_at="2027-01-16", reg_deadline=None, cost="paid", cost_text="Paid — ₹200",
                      fee_amount=200.0, fee_currency="INR"),
            ]
        )
        self.assertEqual(len(conflict), 1)
        self.assertEqual(conflict[0].cost, "unknown")
        self.assertEqual(conflict[0].cost_text, "Sources disagree on the fee — verify on the official page")
        self.assertTrue(any("Sources disagree" in c for c in conflict[0].caveats))
        self.assertIsNone(conflict[0].fee_amount)

    def _cache_one_source(self, items: list[Hackathon]) -> None:
        save_hackathon_cache(
            self.cfg,
            {
                "fetched_at": NOW.isoformat(),
                "sources": {"devfolio": {"fetched_at": NOW.isoformat(), "items": [h.to_dict() for h in items]}},
            },
        )

    def test_build_offline_from_cache_and_summary(self) -> None:
        items = [
            _hack(id="devfolio:ai-build", title="AI Build Weekend", mode="offline", cost="free"),
            _hack(id="devfolio:virtual", title="Online AI Sprint", mode="online", location="Online",
                  city="", region="", country="", cost="unknown", cost_text=DEFAULT_COST_TEXT),
            _hack(id="devfolio:abroad", title="Berlin AI Summit", mode="offline", country="Germany",
                  city="Berlin", region="", location="Berlin, Germany", cost="paid",
                  cost_text="Paid registration — €25", fee_amount=25.0, fee_currency="EUR",
                  starts_at="2027-02-01", ends_at="2027-02-02", reg_deadline="2027-01-20"),
            _hack(id="devfolio:ended", title="Ended Hack", starts_at="2026-12-01", ends_at="2026-12-03",
                  reg_deadline=None),
            _hack(id="devfolio:closed", title="Closed Registration Hack", starts_at="2027-01-20",
                  ends_at="2027-01-21", reg_deadline="2026-12-20"),
            _hack(id="devfolio:low-score", title="Low Score Webinar", description="A webinar for professionals only.",
                  themes=[], skills=[], mode="offline", country="Germany", city="Berlin", region="",
                  location="Berlin, Germany", cost="paid", cost_text="Paid — €10", eligibility_text="Professionals only",
                  starts_at="2027-03-01", ends_at="2027-03-02", reg_deadline="2027-02-20"),
        ]
        self._cache_one_source(items)

        # Default policy: free_only hides paid + fee-not-stated; hide_mismatches
        # hides explicit eligibility mismatches. Only the free, eligible event shows.
        results = build_hackathon_results(self.cfg, PROFILE, now=NOW, offline=True)
        self.assertTrue(results["enabled"])
        self.assertEqual(results["home"]["country"], "India")
        self.assertEqual(results["sources"]["devfolio"]["status"], "cached")
        self.assertEqual(results["sources"]["devfolio"]["count"], 6)
        self.assertEqual(results["sources"]["mlh"]["status"], "no_cache")
        self.assertEqual([it["id"] for it in results["items"]], ["devfolio:ai-build"])
        summary = results["summary"]
        self.assertEqual(summary["fetched"], 6)
        self.assertEqual(summary["active"], 4)
        self.assertEqual(summary["expired"], 1)
        self.assertEqual(summary["eligible"], 1)
        self.assertEqual(summary["shown"], 1)
        self.assertEqual(summary["hidden_paid"], 2)
        self.assertEqual(summary["hidden_fee_unknown"], 1)
        self.assertEqual(summary["hidden_eligibility"], 0)
        self.assertEqual(summary["near"], 1)
        self.assertEqual(summary["online"], 0)
        self.assertEqual(summary["offline"], 1)
        self.assertEqual(summary["free"], 1)
        self.assertEqual(summary["paid"], 0)
        self.assertEqual(summary["fee_unknown"], 0)
        self.assertEqual(summary["by_source"], {"devfolio": 1})
        self.assertEqual(summary["by_mode"], {"offline": 1})
        self.assertEqual(results["settings"]["fee_policy"], "free_only")
        self.assertEqual(results["settings"]["eligibility_policy"], "hide_mismatches")
        self.assertEqual(results["settings"]["team_preference"], "solo_or_small")
        self.assertEqual(results["settings"]["beginner_preference"], "no_preference")
        self.assertIn("re-check", results["settings"]["note"].casefold())
        first = results["items"][0]
        self.assertTrue(first["near_me"])
        self.assertEqual(first["near_label"], "Near you — Pune, India")
        self.assertEqual(first["mode_label"], "In person")
        self.assertEqual(first["cost_label"], "Free")
        self.assertIn("breakdown", first)

        # show_all + warn restores the old everything-visible view.
        all_cfg = make_config(
            self.tmp.name + "/all",
            """
[hackathons]
min_score = 25.0
max_dashboard_items = 40
cli_items = 10
fee_policy = "show_all"
eligibility_policy = "warn"
""",
        )
        save_hackathon_cache(
            all_cfg,
            {"fetched_at": NOW.isoformat(), "sources": {"devfolio": {"fetched_at": NOW.isoformat(), "items": [h.to_dict() for h in items]}}},
        )
        show = build_hackathon_results(all_cfg, PROFILE, now=NOW, offline=True)
        ids = [it["id"] for it in show["items"]]
        self.assertEqual(ids, ["devfolio:ai-build", "devfolio:virtual", "devfolio:abroad"])
        sum_all = show["summary"]
        self.assertEqual(sum_all["eligible"], 3)
        self.assertEqual(sum_all["paid"], 1)
        self.assertEqual(sum_all["fee_unknown"], 1)
        self.assertEqual(sum_all["online"], 1)
        self.assertEqual(sum_all["offline"], 2)
        by_id = {it["id"]: it for it in show["items"]}
        self.assertEqual(by_id["devfolio:virtual"]["near_label"], "Online — join from anywhere")
        self.assertEqual(by_id["devfolio:virtual"]["cost_label"], "Fee not stated")
        self.assertEqual(by_id["devfolio:abroad"]["near_label"], "Outside India — not near you")
        self.assertEqual(by_id["devfolio:abroad"]["cost_label"], "Paid")

    def test_policy_filters_free_only_and_eligibility_mismatches(self) -> None:
        items = [
            _hack(id="x:free-ok", title="AI Build Free OK", cost="free"),
            _hack(id="x:paid", title="AI Build Paid", cost="paid", cost_text="Paid — ₹200"),
            _hack(id="x:unknown", title="AI Build Unknown Fee", cost="unknown", cost_text=DEFAULT_COST_TEXT),
            _hack(id="x:highschool", title="AI Build High School", cost="free",
                  description="High school students only. AI with Python."),
            _hack(id="x:women", title="AI Build Women", cost="free",
                  description="Women-only hackathon. Build with Python and AI."),
            _hack(id="x:invite", title="AI Build Invite", cost="free", invite_only=True),
        ]
        self._cache_one_source(items)
        res = build_hackathon_results(self.cfg, PROFILE, now=NOW, offline=True)
        ids = {it["id"] for it in res["items"]}
        self.assertEqual(ids, {"x:free-ok", "x:women", "x:invite"})
        s = res["summary"]
        self.assertEqual(s["hidden_paid"], 1)
        self.assertEqual(s["hidden_fee_unknown"], 1)
        self.assertEqual(s["hidden_eligibility"], 1)
        by_id = {it["id"]: it for it in res["items"]}
        self.assertTrue(by_id["x:women"]["eligibility_soft"])
        self.assertIn("women_only", by_id["x:women"]["eligibility_soft"])
        self.assertIn("women-only", " ".join(by_id["x:women"]["caveats"]).casefold())
        self.assertIn("Invite-only", " ".join(by_id["x:invite"]["caveats"]))

    def test_team_preference_and_beginner_weight_are_configurable(self) -> None:
        solo = _hack(id="x:solo", title="Solo AI Build", team_text="Solo or teams up to 2", team_min=1, team_max=2,
                     description="Build AI agents with Python. Beginners welcome.")
        big = _hack(id="x:big", title="Big AI Build", team_text="Teams of 6–8", team_min=6, team_max=8,
                    description="Build AI agents with Python. Beginners welcome.")
        rows = {r["id"]: r for r in rank_hackathons([solo, big], PROFILE, self.cfg, now=NOW)}
        self.assertGreater(rows["x:solo"]["score"], rows["x:big"]["score"])
        self.assertGreater(rows["x:solo"]["breakdown"]["team_fit"], 0.0)
        self.assertGreater(rows["x:solo"]["breakdown"]["team_boost"], 1.0)

        cfg_any = make_config(self.tmp.name + "/any", '[hackathons]\nteam_preference = "any"\nbeginner_preference = "beginner_friendly"\n')
        rows_any = {r["id"]: r for r in rank_hackathons([solo, big], PROFILE, cfg_any, now=NOW)}
        self.assertEqual(rows_any["x:solo"]["breakdown"]["team_boost"], 1.0)
        self.assertEqual(rows_any["x:solo"]["score"], rows_any["x:big"]["score"])
        self.assertGreater(
            rows_any["x:solo"]["breakdown"]["weights"]["beginner"],
            rows["x:solo"]["breakdown"]["weights"]["beginner"],
        )
        res = build_hackathon_results(cfg_any, PROFILE, now=NOW, offline=True)
        self.assertEqual(res["settings"]["beginner_preference"], "beginner_friendly")

    def test_weekly_cache_freshness_and_force_refresh(self) -> None:
        cfg = make_config(
            self.tmp.name + "/weekly",
            "[hackathons]\ndevpost = true\ndevfolio = false\nmlh = false\nunstop = false\n"
            "dorahacks = false\nhackerearth = false\nhack2skill = false\nkaggle = false\n"
            "university_techfests = false\nrefresh_days = 7\n",
        )
        fresh_item = _hack(id="devpost:fresh", source="devpost", title="Fresh Cached")
        stale_item = _hack(id="devpost:stale", source="devpost", title="Stale Cached")
        fresh = {"fetched_at": NOW.isoformat(), "items": [fresh_item.to_dict()]}

        save_hackathon_cache(cfg, {"fetched_at": NOW.isoformat(), "sources": {"devpost": fresh}})
        fetched = [_hack(id="devpost:new", source="devpost", title="Newly Fetched")]
        with patch.dict("internship_agent.hackathons.feeds.FETCHERS", {"devpost": lambda c, n: fetched}):
            items, status = collect_hackathons(cfg, NOW, offline=False)
        self.assertEqual([h.id for h in items], ["devpost:fresh"])
        self.assertEqual(status["devpost"]["status"], "fresh_cache")

        # Older than refresh_days -> re-fetch.
        stale = {"fetched_at": (NOW - timedelta(days=8)).isoformat(), "items": [stale_item.to_dict()]}
        save_hackathon_cache(cfg, {"fetched_at": (NOW - timedelta(days=8)).isoformat(), "sources": {"devpost": stale}})
        with patch.dict("internship_agent.hackathons.feeds.FETCHERS", {"devpost": lambda c, n: fetched}):
            items, status = collect_hackathons(cfg, NOW, offline=False)
        self.assertEqual([h.id for h in items], ["devpost:new"])
        self.assertEqual(status["devpost"]["status"], "ok")

        # Fresh cache but force_refresh=True -> re-fetch.
        save_hackathon_cache(cfg, {"fetched_at": NOW.isoformat(), "sources": {"devpost": fresh}})
        with patch.dict("internship_agent.hackathons.feeds.FETCHERS", {"devpost": lambda c, n: fetched}):
            items, status = collect_hackathons(cfg, NOW, offline=False, force_refresh=True)
        self.assertEqual([h.id for h in items], ["devpost:new"])
        self.assertEqual(status["devpost"]["status"], "ok")

    def test_build_cap_includes_near_items_beyond_the_cap(self) -> None:
        items = [
            _hack(id=f"devfolio:online-{i}", title=f"Online AI Sprint {i}", mode="online", location="Online",
                  city="", region="", country="", cost="free", starts_at="2027-01-10", ends_at="2027-01-11",
                  reg_deadline="2027-01-05")
            for i in range(5)
        ]
        items.append(
            _hack(id="devfolio:near-far-out", title="Near AI Build", mode="offline", cost="free", city="Pune",
                  region="Maharashtra", country="India", location="Pune, India", starts_at="2027-03-01",
                  ends_at="2027-03-02", reg_deadline="2027-02-20")
        )
        self._cache_one_source(items)
        cfg = make_config(
            self.tmp.name + "/cap",
            """
[hackathons]
min_score = 0.0
max_dashboard_items = 2
cli_items = 2
""",
        )
        save_hackathon_cache(
            cfg,
            {"fetched_at": NOW.isoformat(), "sources": {"devfolio": {"fetched_at": NOW.isoformat(), "items": [h.to_dict() for h in items]}}},
        )
        results = build_hackathon_results(cfg, PROFILE, now=NOW, offline=True)
        ids = [it["id"] for it in results["items"]]
        self.assertEqual(len(ids), 3)
        self.assertIn("devfolio:near-far-out", ids)
        self.assertEqual(results["summary"]["shown"], 3)
        self.assertEqual(results["summary"]["eligible"], 6)
        stored = load_hackathon_results(cfg)
        self.assertIsNone(stored)

    def test_disabled_and_persistence_round_trip(self) -> None:
        disabled_cfg = make_config(self.tmp.name + "/off", "[hackathons]\nenabled = false\n")
        results = build_hackathon_results(disabled_cfg, PROFILE, now=NOW, offline=True)
        self.assertFalse(results["enabled"])
        self.assertEqual(results["items"], [])
        self.assertEqual(results["sources"], {})
        self.assertEqual(results["summary"]["eligible"], 0)

        self._cache_one_source([_hack()])
        results = build_hackathon_results(self.cfg, PROFILE, now=NOW, offline=True)
        path = write_hackathon_results(self.cfg, results)
        self.assertEqual(Path(path), Path(self.cfg.hackathons_matches_path))
        loaded = load_hackathon_results(self.cfg)
        assert loaded is not None
        self.assertEqual([it["id"] for it in loaded["items"]], ["devfolio:ai-build"])
        self.assertEqual(loaded["summary"], results["summary"])

        Path(self.cfg.hackathons_matches_path).write_text("{not json", encoding="utf-8")
        self.assertIsNone(load_hackathon_results(self.cfg))

    def test_fetchers_are_exported_and_disabled_sources_are_skipped(self) -> None:
        # Network is never touched here: all sources are disabled, so collect returns no calls.
        cfg = make_config(
            self.tmp.name + "/none",
            "[hackathons]\ndevpost = false\ndevfolio = false\nmlh = false\nunstop = false\n"
            "dorahacks = false\nhackerearth = false\nhack2skill = false\nkaggle = false\n"
            "university_techfests = false\n",
        )
        results = build_hackathon_results(cfg, PROFILE, now=NOW, offline=False)
        self.assertEqual(results["sources"], {})
        self.assertEqual(results["items"], [])
        for fn in (
            fetch_devpost, fetch_devfolio, fetch_mlh, fetch_unstop, fetch_dorahacks,
            fetch_hackerearth, fetch_hack2skill, fetch_kaggle, fetch_techfests,
        ):
            self.assertTrue(callable(fn))


if __name__ == "__main__":
    unittest.main()
