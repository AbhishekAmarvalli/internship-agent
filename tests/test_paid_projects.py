"""Tests for paid-project discovery: sources, enrichment, state, inventory, digest, dashboard and CLI."""
from __future__ import annotations

import contextlib
import io
import json
import os
import tempfile
import tomllib
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

from internship_agent.cli import main as cli_main
from internship_agent.dashboard import write_dashboard
from internship_agent.models import OssOpportunity, Profile
from internship_agent.notify.digest import send_digest
from internship_agent.notify.email import SendResult
from internship_agent.oss import (
    build_oss_results,
    build_proposal_draft,
    load_algora_legacy_imports,
    load_live_cache,
    load_source_cache,
    make_dedupe_key,
    merge_duplicate_opportunities,
    save_live_cache,
    save_source_cache,
    select_digest_picks,
    set_user_status,
    to_usd,
    usd_to_inr,
)
from internship_agent.oss.enrich import (
    effort_label,
    eligibility_mismatch,
    estimate_effort,
    estimate_portfolio_value,
    estimate_skill_level,
    format_pay_line,
    inr_note,
    region_mismatch,
    scam_signals_for,
    with_inr,
)
from internship_agent.oss.feeds import (
    _decode_next_flight,
    extract_superteam_detail,
    parse_algora_records,
    parse_bugcrowd_engagements,
    parse_cantina_opportunities,
    parse_code4rena_audits,
    parse_immunefi_html,
    parse_opire_rewards,
    parse_sherlock_contests,
    parse_superteam_listings,
)
from internship_agent.oss.rank import _is_stale_live, collect_opportunities
from internship_agent.oss.state import (
    empty_state,
    load_state,
    list_tracked,
    mark_picks_notified,
    save_state,
    state_counts,
    update_state_with_items,
)
from internship_agent.storage import Store

from tests.helpers import make_config

NOW = datetime(2026, 12, 25, 12, 0, tzinfo=timezone.utc)
REPO_ROOT = Path(__file__).resolve().parents[1]


def _cfg(tmp: str, toml_text: str = ""):
    return make_config(tmp, toml_text)


def _profile() -> Profile:
    return Profile(
        name="Test Student",
        skills=["Python", "SQL", "Java", "C++", "Machine Learning", "Pandas"],
        skill_weights={
            "Python": 1.2,
            "SQL": 1.0,
            "Java": 1.0,
            "C++": 1.0,
            "Machine Learning": 1.3,
            "Pandas": 1.1,
        },
    )


def _opp(**kw) -> OssOpportunity:
    base = dict(
        id="x",
        kind="bounty",
        title="Python SQL bug fix",
        org="Acme",
        url="https://example.org/task/1",
        apply_url="https://example.org/task/1",
        description="Fix a Python pandas SQL pipeline bug with tests.",
        pay_text="$100 USD bounty",
        pay_kind="bounty",
        pay_usd_est=100.0,
        pace="microtask",
        intensity="flexible",
        weekly_hours="Flexible; microtask",
        remote=True,
        india_eligible="check",
        student_ok=True,
        availability="open",
        deadline=None,
        deadline_text="Open now",
        timeline="microtask",
        skills=["Python", "SQL"],
        learning=["backend/APIs"],
        domains=["developer tools"],
        verified_on="2026-12-25",
        source_category="open_source_bounties",
        sources=["opire"],
        source="opire",
        live=True,
        trust_level="verified_platform",
        pay_currency="USD",
        pay_original=100.0,
        pay_original_text="$100",
        pay_basis="fixed",
        pay_kind_label="Cash bounty",
        effort="microtask",
        effort_estimated=True,
        funding_proof="Platform-managed pool",
        repo_activity="Active repo",
        clarity="detailed",
        caveats=["Check India payout."],
        dedupe_key="",
    )
    base.update(kw)
    return OssOpportunity(**base)


def _state_row(key: str, source: str, item_id: str | None = None) -> dict:
    return {
        "id": item_id or f"{source}:{key}",
        "dedupe_key": key,
        "title": f"Task {key}",
        "org": "Acme",
        "url": f"https://example.org/{key}",
        "apply_url": f"https://example.org/{key}",
        "source": source,
        "source_category": "open_source_bounties" if source == "opire" else "web3_tasks",
    }


# --------------------------------------------------------------------------- #
# Money / FX / labels
# --------------------------------------------------------------------------- #
class MoneyFxTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.cfg = _cfg(
            self.tmp.name,
            "[paid_oss]\nusd_inr_rate = 90.0\nfx_rate_date = \"2027-01-01\"\n",
        )

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_offline_fx_conversion_and_note(self) -> None:
        self.assertEqual(to_usd(100.0, "USDC", self.cfg), (100.0, ""))
        self.assertEqual(to_usd(100.0, "usdt", self.cfg), (100.0, ""))
        usd, note = to_usd(100.0, "EUR", self.cfg)
        self.assertAlmostEqual(usd, 108.0)
        self.assertIn("EUR->USD", note)
        usd_inr, note_inr = to_usd(9000.0, "INR", self.cfg)
        self.assertAlmostEqual(usd_inr, 100.0)
        self.assertIn("offline rate 90", note_inr)
        usd_unknown, note_unknown = to_usd(5.0, "SOL", self.cfg)
        self.assertIsNone(usd_unknown)
        self.assertIn("no offline USD rate", note_unknown)
        self.assertEqual(usd_to_inr(100.0, self.cfg), 9000.0)
        self.assertEqual(usd_to_inr(None, self.cfg), None)
        self.assertIn("90", inr_note(100.0, self.cfg))
        self.assertIn("2027-01-01", inr_note(100.0, self.cfg))

    def test_pay_lines_show_original_currency_usd_and_inr_estimate(self) -> None:
        line = format_pay_line(250, "USDC", self.cfg, basis="pool", label="Audit contest prize pool")
        self.assertIn("250 USDC", line)
        self.assertIn("prize pool", line)
        self.assertIn("Audit contest prize pool", line)
        self.assertIn("≈ ₹22,500 INR est.", line)
        self.assertIn("offline rate 90", line)
        self.assertIn("2027-01-01", line)

        max_line = format_pay_line(50, "USDC", self.cfg, basis="max", label="Security bug bounty")
        self.assertTrue(max_line.startswith("Up to 50 USDC"))
        self.assertIn("≈ ₹4,500 INR est.", max_line)

        eur_line = format_pay_line(100, "EUR", self.cfg, basis="fixed", label="Grant")
        self.assertIn("100 EUR", eur_line)
        self.assertIn("108 USD est.", eur_line)
        self.assertIn("≈ ₹9,720 INR est.", eur_line)

        unknown_line = format_pay_line(5, "SOL", self.cfg, basis="fixed", label="Bounty")
        self.assertIn("5 SOL", unknown_line)
        self.assertIn("no offline USD rate", unknown_line)
        self.assertNotIn("INR est.", unknown_line)

        self.assertEqual(with_inr("$10 USD", 10.0, self.cfg), "$10 USD · ≈ ₹900 INR est. (offline rate 90, 2027-01-01)")
        already = "$10 USD · ≈ ₹900 INR est."
        self.assertEqual(with_inr(already, 10.0, self.cfg), already)
        self.assertEqual(format_pay_line(None, "USD", self.cfg), "Reward not stated — verify on platform")

    def test_shipped_config_enables_all_sources_and_inventory_settings(self) -> None:
        data = tomllib.loads((REPO_ROOT / "config.toml").read_text(encoding="utf-8"))
        p = data["paid_oss"]
        for key in (
            "opire",
            "superteam",
            "cantina",
            "code4rena",
            "sherlock",
            "bugcrowd",
            "immunefi",
            "algora_legacy",
        ):
            self.assertIs(p.get(key), True, key)
        self.assertEqual(p.get("max_inventory_items"), 500)
        self.assertEqual(p.get("inventory_page_size"), 30)
        self.assertEqual(p.get("freshness_days"), 30)
        self.assertEqual(p.get("fx_rate_date"), "2026-12-25")
        self.assertIn("fx_rate_note", p)


# --------------------------------------------------------------------------- #
# Enrichment: effort, skill, trust, eligibility, dedupe, draft
# --------------------------------------------------------------------------- #
class EnrichTests(unittest.TestCase):
    def test_effort_and_skill_estimates_are_labelled_estimated(self) -> None:
        bucket, est = estimate_effort("Good first issue: typo fix")
        self.assertEqual((bucket, est), ("microtask", True))
        self.assertEqual(estimate_effort("This is a 2 days task")[0], "days")
        self.assertEqual(estimate_effort("Fix in a couple of hours")[0], "short")
        self.assertEqual(
            estimate_effort("Project", start="2026-12-20T00:00:00Z", end="2027-01-05T00:00:00Z")[0],
            "multi_week",
        )
        self.assertTrue(effort_label("microtask").endswith("(estimated)"))
        self.assertIn("Microtask (<2h)", effort_label("microtask"))
        self.assertEqual(effort_label("week", False), "About a week")

        self.assertEqual(estimate_skill_level("Good first issue for beginners")[0], "beginner")
        self.assertEqual(estimate_skill_level("Solidity smart contract audit", category="audit_contests")[0], "advanced")
        self.assertEqual(estimate_skill_level("Build a CRUD API")[0], "intermediate")
        self.assertEqual(estimate_portfolio_value("security_bounties", "beginner", 50), "high")
        self.assertEqual(estimate_portfolio_value("web3_tasks", "beginner", 50), "low")
        self.assertEqual(estimate_portfolio_value("web3_tasks", "intermediate", 500), "medium")
        self.assertEqual(estimate_portfolio_value("web3_tasks", "intermediate", 5000), "high")

    def test_scam_spam_and_eligibility_rules(self) -> None:
        self.assertTrue(scam_signals_for("Please pay a registration fee to join", "https://example.com"))
        self.assertTrue(scam_signals_for("Share your seed phrase to verify your wallet"))
        self.assertTrue(scam_signals_for("Solve hcaptcha forms for pay"))
        self.assertEqual(scam_signals_for("Fix pandas groupby bug", "https://github.com/acme/repo/issues/1"), [])

        self.assertIn("Regional eligibility", region_mismatch("United States") or "")
        self.assertIn("outside India", region_mismatch("Europe") or "")
        self.assertIsNone(region_mismatch("India"))
        self.assertIsNone(region_mismatch("Global"))
        self.assertIsNone(region_mismatch("India or global"))
        self.assertIsNone(region_mismatch(["India", "US"]))

        self.assertIsNotNone(eligibility_mismatch("Open to United States residents only"))
        self.assertIsNotNone(eligibility_mismatch("Must be a resident of Canada"))
        self.assertIsNotNone(eligibility_mismatch("Only open to residents of Germany"))
        self.assertIsNotNone(eligibility_mismatch("", region="United States"))
        self.assertIsNone(eligibility_mismatch("Open to anyone worldwide"))
        self.assertIsNone(eligibility_mismatch("Prefer US timezones but global applicants welcome"))
        self.assertIsNone(eligibility_mismatch("Based in India preferred? Open to all."))

    def test_dedupe_keys_normalise_github_issues_and_urls(self) -> None:
        a = make_dedupe_key("https://www.GitHub.com/Acme/Repo/issues/12?foo=1", "Title")
        b = make_dedupe_key("https://github.com/acme/repo/issues/12", "Other")
        self.assertEqual(a, "github:acme/repo#12")
        self.assertEqual(a, b)
        self.assertEqual(make_dedupe_key("https://Example.org/a/b/", ""), "url:example.org/a/b")
        self.assertEqual(make_dedupe_key("", "Python Task!", "Org X"), "text:org-x:python-task")
        self.assertEqual(make_dedupe_key("", "", ""), "")

    def test_merge_duplicate_opportunities_combines_sources_and_rewards(self) -> None:
        primary = _opp(
            id="opire:1",
            title="Fix pandas groupby bug",
            url="https://github.com/Acme/Data/issues/10",
            apply_url="https://github.com/Acme/Data/issues/10",
            pay_text="$100 USD bounty",
            pay_usd_est=100.0,
            pay_original=100.0,
            pay_original_text="$100",
            sources=["opire"],
            competition=2,
            claim_count=1,
            caveats=["Check India payout."],
            requirements=["Confirm issue open"],
            source_meta={"platform": "Opire"},
        )
        secondary = _opp(
            id="algora_legacy:1",
            source="algora_legacy",
            source_category="legacy_algora",
            live=False,
            trust_level="community",
            title="Fix pandas groupby bug",
            url="https://github.com/acme/data/issues/10",
            apply_url="https://github.com/acme/data/issues/10",
            pay_text="$150 USDC legacy bounty",
            pay_usd_est=150.0,
            pay_kind="bounty",
            pay_original=150.0,
            pay_original_text="150 USDC",
            pay_currency="USDC",
            pay_kind_label="Cash bounty",
            sources=["algora_legacy"],
            competition=5,
            linked_prs=3,
            claim_count=2,
            caveats=["Legacy Algora import"],
            requirements=["Verify funding"],
            skills=["JavaScript"],
            updated_at="2026-12-20T00:00:00+00:00",
            source_meta={"platform": "Legacy"},
        )
        merged = merge_duplicate_opportunities([primary, secondary])
        self.assertEqual(len(merged), 1)
        row = merged[0]
        self.assertEqual(row.id, "opire:1")
        self.assertEqual(row.sources, ["opire", "algora_legacy"])
        self.assertEqual(row.source_meta["merged_sources"], ["algora_legacy"])
        self.assertEqual(row.pay_usd_est, 150.0)
        self.assertEqual(row.pay_currency, "USDC")
        self.assertEqual(row.pay_original_text, "150 USDC")
        self.assertGreaterEqual(len(row.reward_summaries), 2)
        self.assertIn("Confirm issue open", row.requirements)
        self.assertIn("Verify funding", row.requirements)
        self.assertIn("Legacy Algora import", row.caveats)
        self.assertIn("JavaScript", row.skills)
        self.assertEqual(row.competition, 5)
        self.assertEqual(row.linked_prs, 3)
        self.assertEqual(row.claim_count, 2)
        self.assertEqual(row.updated_at, "2026-12-20T00:00:00+00:00")

        solo = merge_duplicate_opportunities(
            [OssOpportunity(id="solo", org="", kind="bounty", title="Solo", url="https://example.org/solo")]
        )[0]
        self.assertEqual(solo.sources, ["curated"])
        self.assertEqual(solo.dedupe_key, "url:example.org/solo")

    def test_merge_duplicate_prefers_known_solver_count_over_activity_proxy(self) -> None:
        known = _opp(
            id="opire:known",
            source="opire",
            title="Fix pandas bug",
            url="https://github.com/acme/data/issues/10",
            competition=2,
            competition_known=True,
            competition_text="2 solver(s) trying/claiming",
            caveats=["Check India payout."],
        )
        proxy = _opp(
            id="cantina:proxy",
            source="cantina",
            source_category="security_bounties",
            title="Fix pandas bug",
            url="https://github.com/acme/data/issues/10",
            competition=1233,
            competition_known=False,
            competition_text="1233 finding(s) submitted so far",
            caveats=[
                "Competition count not published — ranking assumes an estimated 8 competitors as a placeholder until verified",
                "Check India payout.",
            ],
        )
        merged = merge_duplicate_opportunities([proxy, known])[0]
        self.assertTrue(merged.competition_known)
        self.assertEqual(merged.competition, 2)
        self.assertEqual(merged.competition_text, "2 solver(s) trying/claiming")
        self.assertFalse(any("estimated 8 competitors" in c for c in merged.caveats))

    def test_superteam_winner_share_and_cantina_activity_proxy(self) -> None:
        cfg = _cfg(tempfile.mkdtemp())
        listings = [
            {
                "id": "prize1",
                "slug": "video-contest",
                "title": "Create & Earn Video Challenge",
                "status": "OPEN",
                "type": "bounty",
                "rewardAmount": 1000,
                "token": "USDC",
                "deadline": "2027-02-01",
                "description": "Share a video for a chance to win a 1000 USDC prize pool, with 30 winners selected.",
                "sponsor": {"name": "Acme", "isVerified": True},
                "_count": {"Submission": 200},
                "region": "Global",
            }
        ]
        prize = parse_superteam_listings(listings, cfg, now=NOW)[0][0]
        self.assertEqual(prize.pay_kind, "prize")
        self.assertEqual(prize.pay_kind_label, "Prize (winners selected)")
        self.assertEqual(prize.pay_basis, "pool")
        self.assertTrue(prize.competition_known is False)
        joined = " ".join(prize.caveats)
        self.assertIn("Prize/pool listing", joined)
        self.assertIn("Submission count is entries received", joined)

        payload = {
            "items": [
                {
                    "id": "c9",
                    "kind": "public_bounty",
                    "status": "live",
                    "name": "Activity proxy bounty",
                    "company": {"name": "Acme"},
                    "totalRewardPot": "1000",
                    "currencyCode": "USDC",
                    "totalFindings": 321,
                }
            ]
        }
        bug = parse_cantina_opportunities(payload, cfg, now=NOW)[0][0]
        self.assertEqual(bug.competition, 321)
        self.assertFalse(bug.competition_known)

        # Opire missing participant lists is unknown, not known zero.
        absent = parse_opire_rewards(
            [{
                "id": "z1",
                "title": "Fresh Python task",
                "url": "https://github.com/acme/data/issues/99",
                "pendingPrice": {"value": 5000, "unit": "USD_CENT"},
            }],
            now=NOW,
            cfg=cfg,
        )[0]
        self.assertEqual(absent.competition, 0)
        self.assertFalse(absent.competition_known)
        self.assertIn("Solver count not published", absent.competition_text)

        # Opire distinct union of trying + claiming users (no double count).
        listed = parse_opire_rewards(
            [{
                "id": "z2",
                "title": "Fresh Python task",
                "url": "https://github.com/acme/data/issues/100",
                "pendingPrice": {"value": 5000, "unit": "USD_CENT"},
                "tryingUsers": [{"id": "u1"}, {"id": "u2"}],
                "claimerUsers": [{"id": "u2"}, {"id": "u3"}],
            }],
            now=NOW,
            cfg=cfg,
        )[0]
        self.assertEqual(listed.competition, 3)
        self.assertTrue(listed.competition_known)

    def test_proposal_draft_contains_required_sections_and_never_posts(self) -> None:
        for item in (
            {"id": "a", "title": "Fix pandas bug", "org": "Acme", "effort": "short", "effort_estimated": True},
            {"id": "b", "title": "Audit contest", "org": "", "effort": "multi_week", "effort_estimated": True},
            {"id": "c", "title": "Minimal", "org": "", "effort": "microtask", "effort_estimated": False},
        ):
            draft = build_proposal_draft(item)
            self.assertIn("Problem understanding:", draft)
            self.assertIn("Proposed approach:", draft)
            self.assertIn("Test plan:", draft)
            self.assertIn("Time estimate:", draft)
            self.assertIn("Verification questions:", draft)
            self.assertIn("only a draft", draft)
            self.assertIn(item["title"], draft)


# --------------------------------------------------------------------------- #
# Source parsers
# --------------------------------------------------------------------------- #
class SourceParserTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.cfg = _cfg(self.tmp.name)

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_opire_parser_adds_inventory_metadata_and_inr(self) -> None:
        payload = [
            {
                "id": "r1",
                "title": "Fix pandas groupby bug",
                "url": "https://github.com/acme/data/issues/3",
                "organization": {"name": "acme"},
                "project": {"name": "data"},
                "programmingLanguages": ["python"],
                "pendingPrice": {"value": 5000, "unit": "USD_CENT"},
                "tryingUsers": [{"id": "u1"}, {"id": "u2"}],
                "claimerUsers": [{"id": "u1"}],
                "createdAt": "2026-12-01T00:00:00Z",
                "updatedAt": "2026-12-20T00:00:00Z",
            }
        ]
        opp = parse_opire_rewards(payload, now=NOW, cfg=self.cfg)[0]
        self.assertEqual(opp.pay_usd_est, 50.0)
        self.assertEqual(opp.competition, 2)
        self.assertEqual(opp.claim_count, 1)
        self.assertEqual(opp.linked_prs, 0)
        self.assertEqual(opp.source_category, "open_source_bounties")
        self.assertEqual(opp.pay_currency, "USD")
        self.assertIn("≈ ₹4,400 INR est.", opp.pay_text)
        self.assertTrue(any("India" in c for c in opp.caveats))
        self.assertEqual(opp.updated_at, "2026-12-20T00:00:00+00:00")
        self.assertEqual(opp.published_at, "2026-12-01T00:00:00+00:00")

    def test_superteam_listings_and_detail_extraction(self) -> None:
        detail_html = (
            '<html><script>{"props":{"pageProps":{"listing":'
            '{"description":"Build a Python pandas pipeline for a Solana data app.","region":"Worldwide",'
            '"skills":[{"skills":["Python","SQL"]}]}}}}</script></html>'
        )
        detail = extract_superteam_detail(detail_html)
        self.assertIn("pandas", detail["description"])
        self.assertEqual(extract_superteam_detail("<html></html>"), {})

        listings = [
            {
                "id": "st1",
                "slug": "py-task",
                "title": "Build Python data pipeline",
                "status": "OPEN",
                "type": "bounty",
                "rewardAmount": 500,
                "token": "USDC",
                "deadline": "2027-01-15",
                "sponsor": {"name": "Acme", "isVerified": True},
                "_count": {"Submission": 3},
                "region": "Global",
            },
            {"id": "st2", "slug": "closed", "title": "Closed", "status": "CLOSED", "rewardAmount": 50},
            {
                "id": "st3",
                "slug": "expired",
                "title": "Expired",
                "status": "OPEN",
                "rewardAmount": 50,
                "deadline": "2026-12-01",
            },
            {
                "id": "st4",
                "slug": "us-only",
                "title": "US Python task",
                "status": "OPEN",
                "rewardAmount": 100,
                "deadline": "2027-02-01",
                "region": "United States",
            },
            {
                "id": "st5",
                "slug": "grant",
                "title": "Data grant",
                "status": "OPEN",
                "type": "grant",
                "compensationType": "range",
                "rewardAmount": 0,
                "minRewardAsk": 1000,
                "maxRewardAsk": 2000,
                "token": "USDC",
                "deadline": "2027-02-15",
                "region": "Global",
            },
            {"id": "st6", "slug": "junk", "title": "", "status": "OPEN", "rewardAmount": 100},
        ]
        opps, hidden = parse_superteam_listings(
            {"data": listings}, self.cfg, now=NOW, details={"st1": detail}
        )
        self.assertEqual([o.id for o in opps], ["superteam:st1", "superteam:st5"])
        self.assertEqual(
            hidden, {"closed": 1, "expired": 1, "eligibility": 1, "junk": 1}
        )
        bounty = opps[0]
        self.assertEqual(bounty.pay_usd_est, 500.0)
        self.assertEqual(bounty.pay_currency, "USDC")
        self.assertEqual(bounty.pay_kind, "bounty")
        self.assertEqual(bounty.pay_kind_label, "Cash bounty")
        self.assertIn("500 USDC", bounty.pay_text)
        self.assertIn("≈ ₹44,000 INR est.", bounty.pay_text)
        self.assertEqual(bounty.source_category, "web3_tasks")
        self.assertEqual(bounty.competition, 3)
        self.assertFalse(bounty.competition_known)  # submissions received, not solvers
        self.assertEqual(bounty.deadline, "2027-01-15")
        self.assertEqual(bounty.org, "Acme")
        self.assertTrue(bounty.live)
        self.assertEqual(bounty.trust_level, "verified_platform")
        self.assertIn("Python", bounty.skills)
        self.assertTrue(any("India" in c for c in bounty.caveats))
        self.assertFalse(any("not verified" in c for c in bounty.caveats))
        self.assertEqual(bounty.source_meta["sponsor_verified"], True)

        grant = opps[1]
        self.assertEqual(grant.kind, "sponsored_project")
        self.assertEqual(grant.pay_kind, "select")
        self.assertEqual(grant.pay_kind_label, "Grant")
        self.assertEqual(grant.pay_usd_est, 2000.0)
        self.assertEqual(grant.pay_basis, "range")
        self.assertIn("range/max", grant.pay_text)
        self.assertTrue(any("not marked verified" in c for c in grant.caveats))

    def test_cantina_bounties_and_contests(self) -> None:
        payload = {
            "items": [
                {
                    "id": "c1",
                    "kind": "public_bounty",
                    "status": "live",
                    "name": "Acme Vault Bug Bounty",
                    "description": "Find vulnerabilities in Solidity smart contracts.",
                    "company": {"name": "Acme"},
                    "totalRewardPot": "10000",
                    "currencyCode": "USDC",
                    "timeframe": {
                        "start": "2026-11-01T00:00:00Z",
                        "end": "2027-01-20T00:00:00Z",
                    },
                    "createdAt": "2025-01-01T00:00:00Z",
                    "assetGroups": [{"name": "Vault", "description": "Solidity contracts"}],
                    "instructions": "In scope: Vault.sol",
                    "kycRequired": True,
                    "submissionFee": "50.00",
                    "joined": "restricted",
                    "allowedSeverities": ["critical", "high"],
                    "totalFindings": 4,
                },
                {
                    "id": "c2",
                    "kind": "public_contest",
                    "status": "live",
                    "name": "Acme Audit Contest",
                    "description": "Audit contest for an Ethereum protocol.",
                    "company": {"name": "Acme"},
                    "totalRewardPot": "25000",
                    "currencyCode": "USDC",
                    "timeframe": {
                        "start": "2026-12-15T00:00:00Z",
                        "end": "2027-01-05T00:00:00Z",
                    },
                    "assetGroups": [{"name": "Protocol", "description": "Solidity"}],
                },
                {
                    "id": "c3",
                    "kind": "public_bounty",
                    "status": "migrated",
                    "name": "Migrated",
                    "company": {"name": "Acme"},
                    "totalRewardPot": "500",
                },
                {
                    "id": "c4",
                    "kind": "public_bounty",
                    "status": "live",
                    "name": "Expired bounty",
                    "company": {"name": "Acme"},
                    "totalRewardPot": "500",
                    "timeframe": {"end": "2026-12-01T00:00:00Z"},
                },
                {
                    "id": "c5",
                    "kind": "public_bounty",
                    "status": "live",
                    "name": "Unfunded bounty",
                    "company": {"name": "Acme"},
                    "totalRewardPot": "0",
                },
                {
                    "id": "c6",
                    "kind": "public_bounty",
                    "status": "live",
                    "name": "",
                    "company": {"name": "Acme"},
                    "totalRewardPot": "100",
                },
            ]
        }
        opps, hidden = parse_cantina_opportunities(payload, self.cfg, now=NOW)
        self.assertEqual([o.id for o in opps], ["cantina:c1", "cantina:c2"])
        self.assertEqual(hidden, {"closed": 1, "expired": 1, "unfunded": 1, "junk": 1})

        bug = opps[0]
        self.assertEqual(bug.pay_usd_est, 10000.0)
        self.assertEqual(bug.pay_kind, "bounty")
        self.assertEqual(bug.pay_kind_label, "Security bug bounty")
        self.assertEqual(bug.source_category, "security_bounties")
        self.assertEqual(bug.competition, 4)
        self.assertFalse(bug.competition_known)  # findings submitted, not researchers
        self.assertIn("not unique competing researchers", " ".join(bug.caveats))
        self.assertEqual(bug.deadline, "2027-01-20")
        self.assertTrue(bug.live)
        self.assertIsNone(bug.updated_at)
        self.assertEqual(bug.published_at, "2025-01-01T00:00:00+00:00")
        self.assertEqual(bug.skill_level, "advanced")
        joined = " ".join(bug.caveats)
        self.assertIn("KYC required", joined)
        self.assertIn("Submission fee: 50 USDC", joined)
        self.assertIn("Participation access: restricted", joined)
        self.assertIn("India", joined)
        self.assertEqual(bug.source_meta["kyc_required"], True)
        self.assertEqual(bug.source_meta["total_findings"], 4)

        contest = opps[1]
        self.assertEqual(contest.kind, "sponsored_project")
        self.assertEqual(contest.pay_kind, "prize")
        self.assertEqual(contest.pay_kind_label, "Audit contest prize pool")
        self.assertEqual(contest.source_category, "audit_contests")
        self.assertIn("25,000 USDC prize pool", contest.pay_text)
        self.assertIn("≈ ₹2,200,000 INR est.", contest.pay_text)

    def test_code4rena_open_states_only_and_graceful_completed(self) -> None:
        audits = [
            {
                "uid": "a1",
                "slug": "acme",
                "title": "Acme Protocol",
                "status": "Active",
                "org": {"name": "Acme"},
                "formattedAmount": "50000 USDC",
                "startTime": "2026-12-20T00:00:00Z",
                "endTime": "2027-01-10T00:00:00Z",
                "details": "Solidity smart contract audit contest",
                "repo": "https://github.com/acme/protocol",
                "hasMandatoryProofOfConcept": True,
                "knownFindingsRepo": "https://github.com/acme/known",
                "codeAccess": "public",
            },
            {"uid": "a2", "slug": "done", "title": "Done", "status": "Completed", "formattedAmount": "1000 USD"},
            {
                "uid": "a3",
                "slug": "expired",
                "title": "Expired",
                "status": "Active",
                "formattedAmount": "1000 USD",
                "endTime": "2026-12-01T00:00:00Z",
            },
            {"uid": "a4", "slug": "zero", "title": "Zero", "status": "Active", "formattedAmount": "0 USDC"},
            {"uid": "a5", "slug": "junk", "title": "", "status": "Active", "formattedAmount": "100 USD"},
        ]
        opps, hidden = parse_code4rena_audits(audits, self.cfg, now=NOW)
        self.assertEqual([o.id for o in opps], ["code4rena:a1"])
        self.assertEqual(hidden, {"closed": 1, "expired": 1, "unfunded": 1, "junk": 1})
        row = opps[0]
        self.assertEqual(row.kind, "sponsored_project")
        self.assertEqual(row.pay_kind, "prize")
        self.assertEqual(row.pay_usd_est, 50000.0)
        self.assertEqual(row.pay_currency, "USDC")
        self.assertEqual(row.source_category, "audit_contests")
        self.assertEqual(row.deadline, "2027-01-10")
        self.assertEqual(row.availability, "open")
        self.assertEqual(row.effort, "multi_week")
        self.assertEqual(row.skill_level, "advanced")
        self.assertEqual(row.url, "https://code4rena.com/audits/acme")
        self.assertIn("50,000 USDC prize pool", row.pay_text)
        joined = " ".join(row.caveats)
        self.assertIn("Proof of concept", joined)
        self.assertIn("Known findings", joined)
        self.assertIn("India", joined)

        empty, hidden2 = parse_code4rena_audits(
            [{"uid": "x", "title": "Old", "status": "Completed", "formattedAmount": "100 USD"}],
            self.cfg,
            now=NOW,
        )
        self.assertEqual(empty, [])
        self.assertEqual(hidden2, {"closed": 1})

    def test_sherlock_running_contests(self) -> None:
        payload = {
            "items": [
                {
                    "id": 11,
                    "title": "Acme Audit",
                    "status": "RUNNING",
                    "prize_pool": 30000,
                    "token": "USDC",
                    "starts_at": "2026-12-20T00:00:00Z",
                    "ends_at": "2027-01-05T00:00:00Z",
                    "short_description": "Solidity protocol audit contest",
                    "private": False,
                    "is_best_efforts": True,
                },
                {"id": 12, "title": "Finished", "status": "FINISHED", "prize_pool": 5000},
                {
                    "id": 13,
                    "title": "Expired",
                    "status": "RUNNING",
                    "prize_pool": 5000,
                    "ends_at": "2026-12-01T00:00:00Z",
                },
                {"id": 14, "title": "Unfunded", "status": "RUNNING", "prize_pool": 0, "rewards": 0},
                {"id": 15, "title": "", "status": "RUNNING", "prize_pool": 5000},
            ]
        }
        opps, hidden = parse_sherlock_contests(payload, self.cfg, now=NOW)
        self.assertEqual([o.id for o in opps], ["sherlock:11"])
        self.assertEqual(hidden, {"closed": 1, "expired": 1, "unfunded": 1, "junk": 1})
        row = opps[0]
        self.assertEqual(row.kind, "sponsored_project")
        self.assertEqual(row.pay_kind, "prize")
        self.assertEqual(row.pay_usd_est, 30000.0)
        self.assertEqual(row.source_category, "audit_contests")
        self.assertEqual(row.url, "https://audits.sherlock.xyz/contests/11")
        self.assertEqual(row.deadline, "2027-01-05")
        self.assertEqual(row.availability, "open")
        joined = " ".join(row.caveats)
        self.assertIn("Best-efforts", joined)
        self.assertIn("KYC", joined)
        self.assertIn("India", joined)

    def test_bugcrowd_cash_and_points_programs(self) -> None:
        engagements = [
            {
                "name": "Acme Web",
                "tagline": "Web app bug bounty",
                "briefUrl": "https://bugcrowd.com/acme",
                "rewardSummary": {"summary": "$100 - $5,000", "minReward": "$100", "maxReward": "$5,000"},
                "endsAt": "2027-03-01T00:00:00Z",
                "accessStatus": "open",
                "isPrivate": False,
                "industryName": "Technology",
                "serviceLevel": "Standard",
            },
            {
                "name": "Acme Points",
                "tagline": "Swag only program",
                "briefUrl": "https://bugcrowd.com/points",
                "rewardSummary": {"summary": "Points only", "minReward": "", "maxReward": ""},
                "accessStatus": "private",
                "isPrivate": True,
            },
            {"name": "Demo", "briefUrl": "https://bugcrowd.com/demo", "isDemo": True},
            {"name": "Banned", "briefUrl": "https://bugcrowd.com/banned", "isBanned": True},
            {
                "name": "Expired",
                "briefUrl": "https://bugcrowd.com/expired",
                "endsAt": "2026-12-01T00:00:00Z",
                "rewardSummary": {"summary": "$100", "maxReward": "$100"},
            },
            {"name": "No Brief", "briefUrl": "", "rewardSummary": {"summary": "$100"}},
            {
                "name": "US Only Program",
                "tagline": "Open to United States residents only",
                "briefUrl": "https://bugcrowd.com/us",
                "rewardSummary": {"summary": "$100", "maxReward": "$100"},
            },
        ]
        opps, hidden = parse_bugcrowd_engagements({"engagements": engagements}, self.cfg, now=NOW)
        self.assertEqual([o.id.split(":")[1] for o in opps], ["acme-web", "acme-points"])
        self.assertEqual(hidden, {"junk": 3, "expired": 1, "eligibility": 1})

        cash = opps[0]
        self.assertEqual(cash.pay_usd_est, 5000.0)
        self.assertEqual(cash.pay_kind, "bounty")
        self.assertEqual(cash.pay_kind_label, "Bug bounty (range)")
        self.assertEqual(cash.deadline, "2027-03-01")
        self.assertEqual(cash.source_category, "security_bounties")
        self.assertEqual(cash.url, "https://bugcrowd.com/acme")
        self.assertIn("≈ ₹440,000 INR est.", cash.pay_text)

        points = opps[1]
        self.assertIsNone(points.pay_usd_est)
        self.assertEqual(points.pay_kind, "varies")
        self.assertEqual(points.pay_kind_label, "Points / kudos")
        joined = " ".join(points.caveats)
        self.assertIn("non-cash", joined)
        self.assertIn("Private program", joined)

    def test_bugcrowd_filters_internal_tests_cleans_titles_and_flags_points_ranges(self) -> None:
        engagements = [
            {
                "name": "Test-PE-5969-Engagement",
                "briefUrl": "https://bugcrowd.com/engagements/test-pe-5969",
                "rewardSummary": {"summary": "", "minReward": "", "maxReward": ""},
            },
            {
                "name": "Sky Italy Vulnerability Disclosure Program",
                "tagline": "Responsible disclosure",
                "briefUrl": "https://bugcrowd.com/sky-italy-vdp",
                "rewardSummary": {
                    "summary": "Points - $1,000",
                    "minReward": "Points",
                    "maxReward": "$1,000",
                },
            },
            {
                "name": "Acme Web Program",
                "tagline": "Web and API targets",
                "briefUrl": "https://bugcrowd.com/acme-program",
                "rewardSummary": {
                    "summary": "Points - $3,000",
                    "minReward": "Points",
                    "maxReward": "$3,000",
                },
            },
        ]
        opps, hidden = parse_bugcrowd_engagements({"engagements": engagements}, self.cfg, now=NOW)
        self.assertEqual([o.id.split(":")[1] for o in opps], ["sky-italy-vulnerability-disclosure-program", "acme-web-program"])
        self.assertEqual(hidden, {"junk": 1})

        vdp = opps[0]
        self.assertEqual(vdp.title, "Sky Italy Vulnerability Disclosure Program")
        self.assertIn("vulnerability disclosure program", vdp.description)
        self.assertEqual(vdp.pay_kind_label, "VDP reward (max cash)")
        self.assertEqual(vdp.pay_usd_est, 1000.0)
        self.assertFalse(vdp.competition_known)
        joined = " ".join(vdp.caveats)
        self.assertIn("Lower reward band is points/non-cash", joined)

        acme = opps[1]
        self.assertEqual(acme.title, "Acme Web Program")
        self.assertEqual(acme.pay_kind_label, "Bug bounty (max cash)")
        self.assertEqual(acme.pay_usd_est, 3000.0)
        self.assertEqual(acme.pay_original_text, "Points - $3,000")
        self.assertIn("maximum cash reward", " ".join(acme.caveats))

    def test_immunefi_next_flight_html(self) -> None:
        self.assertEqual(
            _decode_next_flight(
                '<script>self.__next_f.push([1,"abc"])</script>'
                '<script>self.__next_f.push([1,"def"])</script>'
            ),
            "abcdef",
        )
        programs = [
            {
                "contentfulId": "cf1",
                "slug": "acme",
                "project": "Acme",
                "maxBounty": 10000000,
                "updatedDate": "2026-12-20T00:00:00Z",
                "launchDate": "2025-06-01T00:00:00Z",
                "tags": {
                    "language": [{"name": "Solidity"}],
                    "ecosystem": [{"name": "Ethereum"}],
                    "productType": [{"name": "Smart Contract"}],
                    "programType": [{"name": "Bug Bounty"}],
                },
                "kyc": True,
                "inviteOnly": True,
                "isPayToSubmit": True,
                "payToSubmitFeeUsdc": 50,
                "proofOfConceptType": "Foundational",
                "performanceMetrics": {
                    "totalPaidAmount": 5000000,
                    "totalPaidMetricEnabled": True,
                    "medianResponseTimeInMinutes": 120,
                    "responseTimeMetricEnabled": True,
                },
                "vaultBalance": 2000000,
                "url": "/bug-bounty/acme/information/",
            },
            {
                "contentfulId": "cf2",
                "slug": "paused",
                "project": "Paused",
                "maxBounty": 1000000,
                "pausedAt": "2026-12-01T00:00:00Z",
                "updatedDate": "2026-12-20T00:00:00Z",
            },
            {
                "contentfulId": "cf3",
                "slug": "stale",
                "project": "Stale",
                "maxBounty": 1000000,
                "updatedDate": "2026-01-01T00:00:00Z",
            },
            {
                "contentfulId": "cf4",
                "slug": "unfunded",
                "project": "Unfunded",
                "maxBounty": 0,
                "updatedDate": "2026-12-20T00:00:00Z",
            },
            {
                "contentfulId": "cf5",
                "slug": "junk",
                "project": "",
                "maxBounty": 1000000,
                "updatedDate": "2026-12-20T00:00:00Z",
            },
        ]
        payload = json.dumps(programs)
        escaped = json.dumps(payload)[1:-1]
        html_text = f'<html><script>self.__next_f.push([1,"{escaped}"])</script></html>'
        opps, hidden = parse_immunefi_html(html_text, self.cfg, now=NOW)
        self.assertEqual([o.id for o in opps], ["immunefi:acme"])
        self.assertEqual(hidden, {"closed": 1, "stale": 1, "unfunded": 1, "junk": 1})
        row = opps[0]
        self.assertEqual(row.pay_usd_est, 100000.0)
        self.assertEqual(row.pay_basis, "max")
        self.assertEqual(row.pay_kind, "bounty")
        self.assertEqual(row.source_category, "security_bounties")
        self.assertEqual(row.url, "https://immunefi.com/bug-bounty/acme/information/")
        self.assertEqual(row.skill_level, "advanced")
        self.assertIn("Solidity", row.skills)
        self.assertEqual(row.updated_at, "2026-12-20T00:00:00+00:00")
        self.assertIn("≈ ₹8,800,000 INR est.", row.pay_text)
        joined = " ".join(row.caveats)
        self.assertIn("KYC required", joined)
        self.assertIn("Invite-only", joined)
        self.assertIn("Paid submission fee applies (50 USDC)", joined)
        self.assertIn("India", joined)
        self.assertIn("vault balance reported", row.funding_proof)
        self.assertIn("Total paid (platform-reported): $5,000,000", row.description)
        self.assertEqual(row.source_meta["invite_only"], True)
        self.assertEqual(parse_immunefi_html("<html>no data</html>", self.cfg, now=NOW), ([], {}))

    def test_algora_legacy_json_and_csv_import(self) -> None:
        import_dir = Path(self.cfg.algora_import_dir)
        import_dir.mkdir(parents=True, exist_ok=True)
        records = [
            {
                "id": "L1",
                "title": "Fix pandas groupby bug",
                "url": "https://github.com/acme/data/issues/10",
                "org": "acme",
                "amount": "150 USDC",
                "status": "open",
                "labels": ["Python", "good first issue"],
                "description": "Small fix in pandas group by code.",
                "updated_at": "2026-12-20T00:00:00Z",
                "funded": True,
                "tx_hash": "0xabc",
                "claims": [{"id": "u1"}, {"id": "u2"}],
                "linked_prs": 3,
                "competition": 5,
                "deadline": "2027-02-01",
            },
            {
                "id": "L2",
                "title": "Legacy contract build",
                "url": "https://github.com/acme/web/issues/11",
                "org": "acme",
                "amount": "2000 USD",
                "kind": "paid contract",
                "status": "open",
                "updated_at": "2025-01-01T00:00:00Z",
            },
            {
                "id": "L3",
                "title": "Swag task",
                "url": "https://github.com/acme/web/issues/12",
                "kind": "swag",
                "status": "open",
            },
            {
                "id": "L4",
                "title": "Escrowed fake mirror",
                "url": "https://example.com/fake",
                "amount": "500 USD",
                "description": "Escrowed bounty guaranteed",
                "status": "open",
            },
            {
                "id": "L5",
                "title": "Expired legacy task",
                "url": "https://github.com/acme/web/issues/13",
                "amount": "100 USD",
                "deadline": "2026-12-01",
                "status": "open",
            },
            {
                "id": "L6",
                "title": "Closed legacy task",
                "url": "https://github.com/acme/web/issues/14",
                "amount": "100 USD",
                "status": "closed",
            },
        ]
        (import_dir / "bounties.json").write_text(json.dumps({"items": records}), encoding="utf-8")
        (import_dir / "old.csv").write_text(
            "title,url,status,amount,currency,kind,deadline,updated_at,labels\n"
            '"CSV Python fix","https://github.com/acme/csv/issues/1","open","75 USD","USD","bounty","2027-01-15","2026-12-22","Python; SQL"\n'
            '"CSV closed","https://github.com/acme/csv/issues/2","closed","50 USD","USD","bounty","","",""\n',
            encoding="utf-8",
        )
        (import_dir / "bad.json").write_text("not json", encoding="utf-8")

        opps, info = load_algora_legacy_imports(self.cfg, now=NOW)
        self.assertEqual(info["files"], 3)
        self.assertEqual(info["records"], 8)
        self.assertEqual(info["errors"], 1)
        self.assertEqual(info["hidden"], {"scam": 1, "expired": 1, "closed": 2})
        self.assertEqual(len(opps), 4)
        by_id = {o.id: o for o in opps}
        l1 = by_id["algora_legacy:L1"]
        self.assertEqual(l1.source, "algora_legacy")
        self.assertEqual(l1.source_category, "legacy_algora")
        self.assertFalse(l1.live)
        self.assertTrue(l1.source_status == "open")
        self.assertEqual(l1.pay_usd_est, 150.0)
        self.assertEqual(l1.pay_currency, "USDC")
        self.assertIn("≈ ₹13,200 INR est.", l1.pay_text)
        self.assertEqual(l1.claim_count, 2)
        self.assertEqual(l1.linked_prs, 3)
        self.assertEqual(l1.competition, 5)
        self.assertEqual(l1.trust_level, "community")
        self.assertIn("0xabc", l1.funding_proof)
        self.assertTrue(any("Legacy Algora import" in c for c in l1.caveats))
        self.assertTrue(any("Legacy Algora import" in n for n in l1.trust_notes))
        self.assertEqual(l1.deadline, "2027-02-01")
        self.assertEqual(l1.effort, "microtask")

        l2 = by_id["algora_legacy:L2"]
        self.assertEqual(l2.pay_kind_label, "Paid contract")
        self.assertEqual(l2.kind, "bounty")
        self.assertTrue(any("may be stale" in c for c in l2.caveats))
        self.assertTrue(any("No funding proof" in c for c in l2.caveats))

        l3 = by_id["algora_legacy:L3"]
        self.assertEqual(l3.pay_kind_label, "Swag / kudos")
        self.assertIsNone(l3.pay_usd_est)
        self.assertEqual(l3.pay_kind, "varies")

        csv_rows = [o for o in opps if o.source_meta.get("source_file") == "old.csv"]
        self.assertEqual(len(csv_rows), 1)
        csv_row = csv_rows[0]
        self.assertEqual(csv_row.pay_usd_est, 75.0)
        self.assertIn("Python", csv_row.skills)
        self.assertIn("SQL", csv_row.skills)
        self.assertEqual(csv_row.title, "CSV Python fix")

    def test_algora_import_empty_directory(self) -> None:
        opps, info = load_algora_legacy_imports(self.cfg, now=NOW)
        self.assertEqual(opps, [])
        self.assertEqual(info["files"], 0)
        self.assertEqual(info["records"], 0)

    def test_parse_algora_records_accepts_aliases_and_max_basis(self) -> None:
        records = [
            {
                "uid": "u9",
                "issue_title": "Add SQL migration helper",
                "issue_url": "https://github.com/acme/db/issues/9",
                "reward": "250 USD",
                "amount_type": "up to",
                "status": "open",
                "escrow_url": "https://etherscan.io/tx/0x1",
                "labels": "Python,SQL",
                "applicants": "7",
                "pull_requests": [1, 2],
                "claimers": "4",
            }
        ]
        opps, hidden = parse_algora_records(records, self.cfg, now=NOW)
        self.assertEqual(hidden, {})
        row = opps[0]
        self.assertEqual(row.id, "algora_legacy:u9")
        self.assertEqual(row.pay_basis, "max")
        self.assertIn("Up to $250", row.pay_text)
        self.assertEqual(row.competition, 7)
        self.assertEqual(row.linked_prs, 2)
        self.assertEqual(row.claim_count, 4)
        self.assertIn("Escrow/funding link", row.funding_proof)


# --------------------------------------------------------------------------- #
# Cache fallback, merge/freshness, toggles in collection
# --------------------------------------------------------------------------- #
class CollectionTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.tmp_path = Path(self.tmp.name)

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def _live_cfg(self, extra: str = ""):
        return _cfg(
            self.tmp_path,
            "[paid_oss]\nmin_score = 0.0\ninclude_live_feeds = true\n"
            "opire = true\nsuperteam = true\ncantina = false\ncode4rena = false\n"
            "sherlock = false\nbugcrowd = false\nimmunefi = false\nalgora_legacy = false\n"
            + extra,
        )

    def test_source_toggles_disabled_statuses_and_offline_cache(self) -> None:
        cfg = _cfg(
            self.tmp_path,
            "[paid_oss]\nmin_score = 0.0\ninclude_live_feeds = true\n"
            "opire = false\nsuperteam = true\ncantina = false\ncode4rena = false\n"
            "sherlock = false\nbugcrowd = false\nimmunefi = false\nalgora_legacy = false\n",
        )
        cached = _opp(
            id="superteam:cached",
            source="superteam",
            source_category="web3_tasks",
            title="Cached Superteam task",
            url="https://superteam.fun/earn/listing/cached",
            apply_url="https://superteam.fun/earn/listing/cached",
        )
        save_source_cache(cfg, "superteam", [cached], now=NOW)
        self.assertEqual(len(load_source_cache(cfg, "superteam")), 1)

        opps, info = collect_opportunities(cfg, NOW, offline=True)
        self.assertEqual(info["opire"], {"status": "disabled", "count": 0})
        self.assertEqual(info["cantina"]["status"], "disabled")
        self.assertEqual(info["algora_legacy"]["status"], "disabled")
        self.assertEqual(info["superteam"], {"status": "cached", "count": 1})
        for name in ("code4rena", "sherlock", "bugcrowd", "immunefi"):
            self.assertEqual(info[name]["status"], "disabled")
        self.assertTrue(any(o.id == "superteam:cached" for o in opps))

        cfg2 = _cfg(
            self.tmp_path / "fresh",
            "[paid_oss]\nmin_score = 0.0\ninclude_live_feeds = true\n"
            "opire = false\nsuperteam = true\ncantina = false\ncode4rena = false\n"
            "sherlock = false\nbugcrowd = false\nimmunefi = false\nalgora_legacy = false\n",
        )
        _, info2 = collect_opportunities(cfg2, NOW, offline=True)
        self.assertEqual(info2["superteam"], {"status": "skipped_offline", "count": 0})

    def test_live_fetch_success_saves_cache_and_failure_falls_back(self) -> None:
        cfg = _cfg(
            self.tmp_path,
            "[paid_oss]\nmin_score = 0.0\ninclude_live_feeds = true\n"
            "opire = false\nsuperteam = true\ncantina = false\ncode4rena = false\n"
            "sherlock = false\nbugcrowd = false\nimmunefi = false\nalgora_legacy = false\n",
        )
        fetched = _opp(
            id="superteam:live",
            source="superteam",
            source_category="web3_tasks",
            title="Live Superteam task",
            url="https://superteam.fun/earn/listing/live",
            apply_url="https://superteam.fun/earn/listing/live",
        )

        def fake_ok(c, now=None):
            return [fetched], {"closed": 2}

        with patch.dict(
            "internship_agent.oss.rank.NEW_SOURCE_FETCHERS",
            {"superteam": fake_ok},
        ):
            _, info = collect_opportunities(cfg, NOW, offline=False)
        self.assertEqual(info["superteam"]["status"], "ok")
        self.assertEqual(info["superteam"]["count"], 1)
        self.assertEqual(info["superteam"]["hidden"], {"closed": 2})
        # Only patched "superteam" key exists in the fake mapping; other enabled
        # sources are disabled by cfg, so no lookup happens.
        self.assertEqual(len(load_source_cache(cfg, "superteam")), 1)

        def fake_fail(c, now=None):
            raise RuntimeError("network down")

        with patch.dict("internship_agent.oss.rank.NEW_SOURCE_FETCHERS", {"superteam": fake_fail}):
            opps, info = collect_opportunities(cfg, NOW, offline=False)
        self.assertEqual(info["superteam"]["status"], "cached")
        self.assertEqual(info["superteam"]["count"], 1)
        self.assertIn("network down", info["superteam"]["error"])
        self.assertTrue(any(o.id == "superteam:live" for o in opps))

        cfg_fail = _cfg(
            self.tmp_path / "fail",
            "[paid_oss]\nmin_score = 0.0\ninclude_live_feeds = true\n"
            "opire = false\nsuperteam = true\ncantina = false\ncode4rena = false\n"
            "sherlock = false\nbugcrowd = false\nimmunefi = false\nalgora_legacy = false\n",
        )
        with patch.dict("internship_agent.oss.rank.NEW_SOURCE_FETCHERS", {"superteam": fake_fail}):
            opps3, info3 = collect_opportunities(cfg_fail, NOW, offline=False)
        self.assertEqual(info3["superteam"]["status"], "error")
        self.assertEqual(info3["superteam"]["count"], 0)
        self.assertIn("network down", info3["superteam"]["error"])
        self.assertFalse(any(o.source == "superteam" for o in opps3))

    def test_opire_cache_and_algora_legacy_import_merge_by_issue_url(self) -> None:
        cfg = self._live_cfg()
        opire = _opp(
            id="opire:77",
            title="Fix pandas groupby bug",
            url="https://github.com/acme/data/issues/10",
            apply_url="https://github.com/acme/data/issues/10",
            pay_text="$100 USD bounty",
            pay_usd_est=100.0,
            pay_original=100.0,
            pay_original_text="$100",
            sources=["opire"],
            competition=2,
            claim_count=1,
        )
        save_live_cache(cfg, [opire], now=NOW)
        import_dir = Path(cfg.algora_import_dir)
        import_dir.mkdir(parents=True, exist_ok=True)
        (import_dir / "legacy.json").write_text(
            json.dumps(
                [
                    {
                        "id": "L1",
                        "title": "Fix pandas groupby bug",
                        "url": "https://github.com/Acme/Data/issues/10",
                        "org": "acme",
                        "amount": "150 USDC",
                        "status": "open",
                        "updated_at": "2026-12-20T00:00:00Z",
                        "funded": True,
                        "tx_hash": "0xabc",
                    }
                ]
            ),
            encoding="utf-8",
        )
        cfg = _cfg(
            self.tmp_path,
            "[paid_oss]\nmin_score = 0.0\ninclude_live_feeds = true\n"
            "opire = true\nsuperteam = false\ncantina = false\ncode4rena = false\n"
            "sherlock = false\nbugcrowd = false\nimmunefi = false\nalgora_legacy = true\n",
        )
        # Re-use the files written under the first cfg (same base dir).
        self.assertEqual(len(load_live_cache(cfg)), 1)
        opps, info = collect_opportunities(cfg, NOW, offline=True)
        self.assertEqual(info["opire"]["status"], "cached")
        self.assertEqual(info["algora_legacy"]["status"], "ok")
        self.assertEqual(info["algora_legacy"]["count"], 1)
        live_rows = [o for o in opps if o.id in {"opire:77", "algora_legacy:L1"}]
        self.assertEqual(len(live_rows), 1)
        row = live_rows[0]
        self.assertEqual(row.id, "opire:77")
        self.assertEqual(set(row.sources), {"opire", "algora_legacy"})
        self.assertEqual(row.pay_usd_est, 150.0)
        self.assertEqual(row.source_meta.get("merged_sources"), ["algora_legacy"])

    def test_freshness_hides_stale_updated_but_keeps_live_without_update_and_legacy(self) -> None:
        cfg = _cfg(
            self.tmp_path,
            "[paid_oss]\nmin_score = 0.0\ninclude_live_feeds = true\n"
            "opire = false\nsuperteam = true\ncantina = true\ncode4rena = false\n"
            "sherlock = false\nbugcrowd = false\nimmunefi = false\nalgora_legacy = false\n"
            "freshness_days = 30\n",
        )
        fresh = _opp(
            id="superteam:fresh",
            source="superteam",
            source_category="web3_tasks",
            title="Fresh Superteam task",
            url="https://superteam.fun/earn/listing/fresh",
            apply_url="https://superteam.fun/earn/listing/fresh",
            updated_at="2026-12-20T00:00:00+00:00",
        )
        stale = _opp(
            id="superteam:stale",
            source="superteam",
            source_category="web3_tasks",
            title="Stale Superteam task",
            url="https://superteam.fun/earn/listing/stale",
            apply_url="https://superteam.fun/earn/listing/stale",
            updated_at="2026-10-01T00:00:00+00:00",
        )
        cantina_old_created = _opp(
            id="cantina:old-created",
            source="cantina",
            source_category="security_bounties",
            title="Long-running bug bounty",
            url="https://cantina.xyz/bounties/old",
            apply_url="https://cantina.xyz/bounties/old",
            updated_at=None,
            published_at="2024-01-01T00:00:00+00:00",
        )
        save_source_cache(cfg, "superteam", [fresh, stale], now=NOW)
        save_source_cache(cfg, "cantina", [cantina_old_created], now=NOW)

        results = build_oss_results(cfg, _profile(), now=NOW, offline=True)
        ids = [r["id"] for r in results["inventory"]]
        self.assertIn("superteam:fresh", ids)
        self.assertIn("cantina:old-created", ids)
        self.assertNotIn("superteam:stale", ids)
        self.assertEqual(results["summary"]["stale_hidden"], 1)
        self.assertEqual(results["settings"]["freshness_days"], 30)
        by_id = {r["id"]: r for r in results["inventory"]}
        self.assertEqual(by_id["superteam:fresh"]["freshness_label"], "Updated 5 days ago")
        self.assertEqual(by_id["superteam:fresh"]["freshness_days_ago"], 5)
        self.assertEqual(by_id["cantina:old-created"]["freshness_label"], "Observed open in this refresh")
        self.assertEqual(by_id["cantina:old-created"]["freshness_days_ago"], 0)
        self.assertFalse(_is_stale_live({"source": "algora_legacy", "updated_at": "2020-01-01T00:00:00+00:00"}, cfg, NOW))
        self.assertFalse(_is_stale_live({"source": "curated", "updated_at": "2020-01-01T00:00:00+00:00"}, cfg, NOW))

        cfg_custom = _cfg(
            self.tmp_path / "window",
            "[paid_oss]\nmin_score = 0.0\ninclude_live_feeds = true\n"
            "opire = false\nsuperteam = true\ncantina = false\ncode4rena = false\n"
            "sherlock = false\nbugcrowd = false\nimmunefi = false\nalgora_legacy = false\n"
            "freshness_days = 7\n",
        )
        save_source_cache(cfg_custom, "superteam", [fresh, stale], now=NOW)
        res_custom = build_oss_results(cfg_custom, _profile(), now=NOW, offline=True)
        self.assertEqual(res_custom["summary"]["stale_hidden"], 1)
        custom_ids = [r["id"] for r in res_custom["inventory"]]
        self.assertIn("superteam:fresh", custom_ids)
        self.assertNotIn("superteam:stale", custom_ids)

    def test_full_inventory_keeps_low_fit_items_while_cards_respect_min_score(self) -> None:
        cfg = _cfg(
            self.tmp_path,
            "[paid_oss]\ninclude_live_feeds = false\nmin_score = 99.0\n"
            "max_inventory_items = 500\n",
        )
        results = build_oss_results(cfg, _profile(), now=NOW, offline=True)
        self.assertEqual(results["items"], [])
        self.assertGreater(results["inventory_total"], 0)
        self.assertEqual(len(results["inventory"]), results["inventory_total"])
        self.assertEqual(results["summary"]["inventory_total"], results["inventory_total"])
        self.assertEqual(results["summary"]["shown"], 0)

    def test_ranking_order_personal_fit_then_net_reward_then_freshness(self) -> None:
        from internship_agent.oss.rank import _rank_sort_key, rank_oss

        cfg = _cfg(self.tmp_path, "[paid_oss]\ninclude_live_feeds = false\nmin_score = 0.0\n")
        solo = _opp(id="solo", title="Python SQL bug", url="https://example.org/solo")
        crowded = _opp(id="crowded", title="Python SQL bug", url="https://example.org/crowded", competition=12)
        slow = _opp(
            id="slow", title="Python SQL bug", url="https://example.org/slow",
            pace="project", effort="multi_week",
        )
        rows = {r["id"]: r for r in rank_oss([solo, crowded, slow], _profile(), cfg, now=NOW)}
        self.assertGreater(rows["solo"]["net_expected_usd"], rows["crowded"]["net_expected_usd"])
        self.assertGreater(rows["solo"]["net_expected_usd"], rows["slow"]["net_expected_usd"])
        self.assertGreater(rows["solo"]["score"], rows["crowded"]["score"])

        synthetic = [
            {"score": 80.0, "net_expected_usd": 10.0, "freshness_days_ago": 0, "deadline": None, "title": "low"},
            {"score": 80.0, "net_expected_usd": 500.0, "freshness_days_ago": 9, "deadline": None, "title": "high-net"},
            {"score": 80.0, "net_expected_usd": 500.0, "freshness_days_ago": 2, "deadline": None, "title": "fresh"},
            {"score": 90.0, "net_expected_usd": 0.0, "freshness_days_ago": 30, "deadline": None, "title": "best-fit"},
        ]
        ordered = [r["title"] for r in sorted(synthetic, key=_rank_sort_key)]
        self.assertEqual(ordered, ["best-fit", "fresh", "high-net", "low"])

        ranked = rank_oss([solo, crowded, slow], _profile(), cfg, now=NOW)
        self.assertEqual([r["score"] for r in ranked], sorted([r["score"] for r in ranked], reverse=True))

    def test_unknown_competition_gets_conservative_floor_and_cache_compat(self) -> None:
        import json
        from internship_agent.oss.rank import UNKNOWN_COMPETITION_FLOOR, rank_oss

        cfg = _cfg(self.tmp_path, "[paid_oss]\ninclude_live_feeds = false\nmin_score = 0.0\n")
        known_empty = _opp(id="known-empty", url="https://example.org/known", competition=0, competition_known=True)
        unknown = _opp(
            id="unknown",
            url="https://example.org/unknown",
            competition=0,
            competition_known=False,
            competition_text="Researcher count not listed on the directory endpoint",
        )
        rows = {r["id"]: r for r in rank_oss([known_empty, unknown], _profile(), cfg, now=NOW)}
        self.assertFalse(rows["unknown"]["competition_known"])
        self.assertLess(rows["unknown"]["net_expected_usd"], rows["known-empty"]["net_expected_usd"])
        self.assertLess(rows["unknown"]["score"], rows["known-empty"]["score"])
        self.assertEqual(rows["unknown"]["competition"], 0)
        self.assertIn(f"estimated {UNKNOWN_COMPETITION_FLOOR} competitors", " ".join(rows["unknown"]["caveats"]))
        self.assertIn("Researcher count not listed", rows["unknown"]["competition_text"])

        cfg2 = _cfg(
            self.tmp_path / "cache",
            "[paid_oss]\nmin_score = 0.0\ninclude_live_feeds = true\n"
            "opire = false\nsuperteam = false\ncantina = false\ncode4rena = false\n"
            "sherlock = false\nbugcrowd = true\nimmunefi = false\nalgora_legacy = false\n",
        )
        old_cache = {
            "sources": {
                "bugcrowd": {
                    "fetched_at": NOW.isoformat(),
                    "source": "bugcrowd",
                    "items": [
                        {
                            "id": "bugcrowd:legacy",
                            "kind": "bounty",
                            "title": "Legacy program",
                            "org": "Bugcrowd",
                            "url": "https://bugcrowd.com/legacy",
                            "apply_url": "https://bugcrowd.com/legacy",
                            "pay_text": "$1,000",
                            "pay_usd_est": 1000.0,
                            "pay_kind": "bounty",
                            "source": "bugcrowd",
                            "source_category": "security_bounties",
                            "source_status": "open",
                            "competition": 0,
                            "competition_text": "Researcher count not listed on the directory endpoint",
                            "verified_on": "2026-12-20",
                            "live": True,
                        }
                    ],
                }
            }
        }
        Path(cfg2.paid_projects_cache_path).parent.mkdir(parents=True, exist_ok=True)
        Path(cfg2.paid_projects_cache_path).write_text(json.dumps(old_cache), encoding="utf-8")
        from internship_agent.oss.rank import collect_opportunities

        opps, info = collect_opportunities(cfg2, NOW, offline=True)
        self.assertEqual(info["bugcrowd"]["status"], "cached")
        cached = [o for o in opps if o.id == "bugcrowd:legacy"][0]
        self.assertFalse(cached.competition_known)


# --------------------------------------------------------------------------- #
# Local state, auto-close, status workflow, digest picks
# --------------------------------------------------------------------------- #
class StateTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.cfg = _cfg(
            self.tmp.name,
            "[paid_oss]\nmin_score = 0.0\ninclude_live_feeds = false\ndigest_items = 3\n",
        )

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_first_last_seen_and_auto_close_respects_authoritative_sources(self) -> None:
        t1 = datetime(2026, 12, 20, 10, 0, tzinfo=timezone.utc)
        t2 = datetime(2026, 12, 22, 10, 0, tzinfo=timezone.utc)
        t3 = datetime(2026, 12, 24, 10, 0, tzinfo=timezone.utc)
        state = empty_state()
        rows = [
            _state_row("k1", "opire", "opire:1"),
            _state_row("k2", "superteam", "superteam:2"),
            _state_row("k3", "opire", "opire:3"),
        ]
        update_state_with_items(state, rows, t1, authoritative_sources={"opire", "superteam"})
        self.assertEqual(state["items"]["k1"]["first_seen"], t1.isoformat())
        self.assertEqual(state["items"]["k1"]["last_seen"], t1.isoformat())
        self.assertEqual(state["items"]["k3"]["user_status"], "new")

        state["items"]["k1"]["user_status"] = "saved"
        state["items"]["k3"]["user_status"] = "ignored"
        # k2 and k3 disappear; only k1 is still listed.
        update_state_with_items(state, [rows[0]], t2, authoritative_sources={"opire", "superteam"})
        k1 = state["items"]["k1"]
        self.assertEqual(k1["first_seen"], t1.isoformat())
        self.assertEqual(k1["last_seen"], t2.isoformat())
        self.assertEqual(k1["user_status"], "saved")
        self.assertEqual(k1["source_status"], "open")

        k2 = state["items"]["k2"]
        self.assertEqual(k2["source_status"], "closed")
        self.assertEqual(k2["auto_status"], "closed_from_source")
        self.assertEqual(k2["user_status"], "lost_closed")
        self.assertTrue(k2["history"][-1]["auto"])
        self.assertIn("Auto-closed", k2["history"][-1]["note"])

        k3 = state["items"]["k3"]
        self.assertEqual(k3["source_status"], "closed")
        self.assertEqual(k3["auto_status"], "closed_from_source")
        self.assertEqual(k3["user_status"], "ignored")
        self.assertEqual(k3["history"][-1]["from"], "open")
        self.assertEqual(k3["history"][-1]["to"], "closed")

        # k2 reappears as open; k1 now only present when authoritative opire
        # has NOT answered yet -> stays open, never auto-closed.
        update_state_with_items(state, [rows[1]], t3, authoritative_sources={"opire"})
        self.assertEqual(state["items"]["k2"]["source_status"], "open")
        self.assertEqual(state["items"]["k2"]["auto_status"], "open")
        self.assertEqual(state["items"]["k2"]["last_seen"], t3.isoformat())
        self.assertTrue(any("Listed again" in h["note"] for h in state["items"]["k2"]["history"]))

        # Now opire answers and k1 is missing -> closes; superteam did not
        # answer this run, so k2 remains open.
        update_state_with_items(state, [], t3, authoritative_sources={"opire"})
        self.assertEqual(state["items"]["k1"]["source_status"], "closed")
        self.assertEqual(state["items"]["k2"]["source_status"], "open")

        from internship_agent.oss.state import apply_state_to_rows

        out_rows = [rows[1]]
        apply_state_to_rows(out_rows, state)
        self.assertEqual(out_rows[0]["first_seen"], t1.isoformat())
        self.assertEqual(out_rows[0]["last_seen"], t3.isoformat())
        self.assertEqual(out_rows[0]["source_status"], "open")

    def test_build_results_auto_closes_only_after_successful_fetch(self) -> None:
        t1 = datetime(2026, 12, 20, 10, 0, tzinfo=timezone.utc)
        t2 = datetime(2026, 12, 25, 10, 0, tzinfo=timezone.utc)
        cfg = _cfg(
            self.tmp.name,
            "[paid_oss]\nmin_score = 0.0\ninclude_live_feeds = true\nopire = true\n"
            "superteam = true\ncantina = false\ncode4rena = false\nsherlock = false\n"
            "bugcrowd = false\nimmunefi = false\nalgora_legacy = false\n",
        )
        state = empty_state()
        update_state_with_items(
            state,
            [_state_row("k-opire", "opire"), _state_row("k-st", "superteam")],
            t1,
            authoritative_sources={"opire", "superteam"},
        )
        save_state(cfg, state, t1)
        live_info = {
            "opire": {"status": "error", "count": 0, "error": "boom"},
            "superteam": {"status": "ok", "count": 0},
            "cantina": {"status": "disabled", "count": 0},
            "code4rena": {"status": "disabled", "count": 0},
            "sherlock": {"status": "disabled", "count": 0},
            "bugcrowd": {"status": "disabled", "count": 0},
            "immunefi": {"status": "disabled", "count": 0},
            "algora_legacy": {"status": "disabled", "count": 0},
        }
        with patch("internship_agent.oss.rank.collect_opportunities", return_value=([], live_info)):
            results = build_oss_results(cfg, _profile(), now=t2, offline=False)
        self.assertTrue(results["enabled"])
        saved = load_state(cfg)
        self.assertEqual(saved["items"]["k-opire"]["source_status"], "open")
        self.assertEqual(saved["items"]["k-opire"]["user_status"], "new")
        self.assertEqual(saved["items"]["k-st"]["source_status"], "closed")
        self.assertEqual(saved["items"]["k-st"]["auto_status"], "closed_from_source")
        self.assertEqual(saved["items"]["k-st"]["user_status"], "lost_closed")

    def test_set_user_status_workflow_and_tracking(self) -> None:
        t1 = datetime(2026, 12, 20, 10, 0, tzinfo=timezone.utc)
        t2 = datetime(2026, 12, 21, 10, 0, tzinfo=timezone.utc)
        entry = set_user_status(self.cfg, "opire:99", "apply", note="draft ready", now=t1)
        self.assertEqual(entry["user_status"], "applied")
        self.assertEqual(entry["status_label"], "Applied")
        self.assertEqual(entry["notes"], "draft ready")
        self.assertEqual(entry["history"][-1]["from"], "new")
        self.assertEqual(entry["history"][-1]["to"], "applied")
        self.assertEqual(entry["history"][-1]["note"], "draft ready")

        entry2 = set_user_status(self.cfg, "opire:99", "paid", now=t2)
        self.assertEqual(entry2["user_status"], "won_paid")
        self.assertEqual(entry2["status_label"], "Won / Paid")
        self.assertEqual(entry2["notes"], "draft ready")
        self.assertEqual(len(entry2["history"]), 2)
        self.assertEqual(entry2["history"][-1]["from"], "applied")
        self.assertEqual(entry2["history"][-1]["to"], "won_paid")

        set_user_status(self.cfg, "superteam:7", "saved", now=t2)
        tracked_all = list_tracked(self.cfg)
        self.assertEqual(len(tracked_all), 2)
        tracked_won = list_tracked(self.cfg, status="won")
        self.assertEqual([t["id"] for t in tracked_won], ["opire:99"])
        self.assertEqual(list_tracked(self.cfg, status="applied"), [])
        counts = state_counts(load_state(self.cfg))
        self.assertEqual(counts["won_paid"], 1)
        self.assertEqual(counts["saved"], 1)
        self.assertEqual(counts["total"], 2)
        with self.assertRaises(ValueError):
            set_user_status(self.cfg, "opire:99", "not-a-status")

        # Workflow allows the full documented progression.
        progression = [
            ("saved", "saved"),
            ("ignored", "ignored"),
            ("applied", "applied"),
            ("submitted", "submitted"),
            ("lost_closed", "lost_closed"),
            ("won-paid", "won_paid"),
            ("new", "new"),
        ]
        for raw, expected in progression:
            out = set_user_status(self.cfg, "flow:1", raw)
            self.assertEqual(out["user_status"], expected)

    def test_digest_picks_top_three_new_only_and_notify_once(self) -> None:
        t1 = datetime(2026, 12, 25, 10, 0, tzinfo=timezone.utc)
        t2 = datetime(2026, 12, 25, 14, 0, tzinfo=timezone.utc)

        def pick(i: int, score: float, **kw) -> dict:
            base = {
                "id": f"p{i}",
                "dedupe_key": f"dk{i}",
                "title": f"Pick {i}",
                "org": "Acme",
                "source": "opire",
                "source_category": "open_source_bounties",
                "score": score,
                "url": f"https://example.org/p{i}",
                "apply_url": f"https://example.org/p{i}",
            }
            base.update(kw)
            return base

        items = [pick(2, 90.0), pick(4, 80.0), pick(3, 70.0)]
        inventory = items + [pick(5, 60.0), pick(1, 50.0), pick(6, 99.0, expired=True)]
        oss_results = {"items": items, "inventory": inventory}
        state = empty_state()
        state["items"]["dk2"] = {
            "key": "dk2", "id": "p2", "dedupe_key": "dk2", "title": "Pick 2",
            "source": "opire", "user_status": "ignored", "source_status": "open",
        }
        picks = select_digest_picks(oss_results, state, self.cfg, now=t1)
        self.assertEqual([p["id"] for p in picks], ["p4", "p3", "p5"])

        mark_picks_notified(self.cfg, picks, t1, state=state)
        for i in (4, 3, 5):
            self.assertEqual(state["items"][f"dk{i}"]["notified_at"], t1.isoformat())
            self.assertTrue(
                any(h["to"] == "digest_notified" for h in state["items"][f"dk{i}"]["history"])
            )
        reloaded = load_state(self.cfg)
        self.assertEqual(reloaded["items"]["dk4"]["notified_at"], t1.isoformat())

        picks2 = select_digest_picks(oss_results, reloaded, self.cfg, now=t2)
        self.assertEqual([p["id"] for p in picks2], ["p1"])
        mark_picks_notified(self.cfg, picks2, t2)
        picks3 = select_digest_picks(oss_results, load_state(self.cfg), self.cfg, now=t2)
        self.assertEqual(picks3, [])

        cfg_no_digest = _cfg(Path(self.tmp.name) / "nod", "[paid_oss]\ninclude_in_digest = false\n")
        self.assertEqual(select_digest_picks(oss_results, empty_state(), cfg_no_digest, now=t1), [])
        cfg_off = _cfg(Path(self.tmp.name) / "off", "[paid_oss]\nenabled = false\n")
        self.assertEqual(select_digest_picks(oss_results, empty_state(), cfg_off, now=t1), [])

    def test_digest_sends_top_three_picks_and_notifies_only_after_send(self) -> None:
        cfg = _cfg(
            self.tmp.name,
            "[paid_oss]\nenabled = true\ninclude_in_digest = true\ninclude_live_feeds = false\n"
            "digest_items = 3\nmin_score = 0.0\n[notify]\nenabled = true\nsend_empty = true\n",
        )
        store = Store(cfg.db_path)
        try:
            def pick(i: int, score: float) -> dict:
                return {
                    "id": f"p{i}",
                    "dedupe_key": f"dk{i}",
                    "title": f"Paid Python Task {i}",
                    "org": "Acme",
                    "kind": "bounty",
                    "kind_label": "Bounty",
                    "pay_kind": "bounty",
                    "pay_kind_label": "Cash bounty",
                    "pay_text": f"${100 + i} USD bounty · ≈ ₹{(100 + i) * 88:,} INR est.",
                    "score": score,
                    "url": f"https://example.org/p{i}",
                    "apply_url": f"https://example.org/p{i}?a=1&x=1",
                    "live": True,
                    "competition": i,
                    "effort_label": "Microtask (<2h) (estimated)",
                    "skill_level_label": "Beginner-friendly",
                    "trust_level_label": "Verified platform",
                    "deadline_text": "Open now",
                    "reasons": ["Matches your skills: Python"],
                    "requirements": ["Check India payout"],
                    "caveats": ["Check payout availability to India before starting."],
                    "source": "opire",
                    "source_category": "open_source_bounties",
                }

            oss_results = {
                "items": [pick(2, 90.0), pick(4, 80.0), pick(3, 70.0)],
                "inventory": [pick(5, 60.0), pick(1, 50.0)],
            }
            dry = send_digest(cfg, store, _profile(), dry_run=True, now=NOW, oss_results=oss_results)
            self.assertEqual(dry["status"], "dry_run")
            self.assertEqual(len(dry["oss_picks"]), 3)
            self.assertEqual([p["title"] for p in dry["oss_picks"]], ["Paid Python Task 2", "Paid Python Task 4", "Paid Python Task 3"])
            self.assertIn("+ 3 paid OSS picks", dry["subject"])
            self.assertFalse(Path(cfg.paid_projects_state_path).exists())

            with patch("internship_agent.notify.digest.send_email", return_value=SendResult("sent_smtp", "ok")):
                sent = send_digest(cfg, store, _profile(), now=NOW, oss_results=oss_results)
            self.assertEqual(sent["status"], "sent_smtp")
            self.assertEqual(sent["oss_notified"], 3)
            self.assertIn("+ 3 paid OSS picks", sent["subject"])
            html = (cfg.outbox_dir / "digest_latest.html").read_text(encoding="utf-8")
            text = (cfg.outbox_dir / "digest_latest.txt").read_text(encoding="utf-8")
            self.assertIn("Paid open-source picks", html)
            self.assertIn("PAID OPEN-SOURCE PICKS", text)
            self.assertIn("Microtask (&lt;2h) (estimated)", html)
            self.assertIn("Beginner-friendly", html)
            self.assertIn("Check payout availability to India", html)
            self.assertIn("a=1&amp;x=1", html)
            state = load_state(cfg)
            notified = [e for e in state["items"].values() if e.get("notified_at")]
            self.assertEqual(len(notified), 3)

            next_now = NOW + timedelta(hours=4)
            with patch("internship_agent.notify.digest.send_email", return_value=SendResult("sent_resend", "ok")):
                sent2 = send_digest(cfg, store, _profile(), now=next_now, oss_results=oss_results)
            self.assertEqual(sent2["oss_notified"], 2)
            self.assertEqual([p["title"] for p in sent2["oss_picks"]], ["Paid Python Task 5", "Paid Python Task 1"])
            self.assertIn("+ 2 paid OSS picks", sent2["subject"])

            with patch("internship_agent.notify.digest.send_email", return_value=SendResult("sent_resend", "ok")):
                sent3 = send_digest(cfg, store, _profile(), now=next_now, oss_results=oss_results)
            self.assertEqual(sent3["oss_picks"], [])
            self.assertNotIn("paid OSS pick", sent3["subject"])
            html3 = (cfg.outbox_dir / "digest_latest.html").read_text(encoding="utf-8")
            self.assertNotIn("Paid open-source picks", html3)
        finally:
            store.close()


# --------------------------------------------------------------------------- #
# Dashboard data/UI + gitignore + CLI
# --------------------------------------------------------------------------- #
class DashboardInventoryTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.cfg = _cfg(
            self.tmp.name,
            "[paid_oss]\ninclude_live_feeds = false\nmin_score = 0.0\n"
            "max_inventory_items = 2\ninventory_page_size = 25\n"
            "usd_inr_rate = 90.0\nfx_rate_date = \"2027-01-01\"\n",
        )
        self.store = Store(self.cfg.db_path)
        self.profile = _profile()

    def tearDown(self) -> None:
        self.store.close()
        self.tmp.cleanup()

    def test_dashboard_embeds_capped_inventory_separately_from_full_snapshot(self) -> None:
        results = build_oss_results(self.cfg, self.profile, now=NOW, offline=True)
        self.assertEqual(len(results["inventory"]), 2)
        self.assertGreater(results["inventory_total"], 2)
        snapshot_path = Path(self.cfg.paid_projects_inventory_path)
        self.assertTrue(snapshot_path.exists())
        snapshot = json.loads(snapshot_path.read_text(encoding="utf-8"))
        self.assertEqual(snapshot["total"], results["inventory_total"])
        self.assertEqual(len(snapshot["items"]), results["inventory_total"])
        self.assertTrue(snapshot_path.name.startswith("paid_projects_"))
        self.assertIn("description", snapshot["items"][0])

        out = write_dashboard(
            self.cfg, self.store, self.profile, reports=[], run_summary=None, now=NOW, oss_results=results
        )
        self.assertEqual(out["paid_oss_inventory"], 2)
        data = json.loads((Path(self.cfg.docs_dir) / "matches.json").read_text(encoding="utf-8"))
        paid = data["paid_oss"]
        self.assertEqual(len(paid["inventory"]), 2)
        self.assertEqual(paid["inventory_total"], results["inventory_total"])
        self.assertEqual(paid["settings"]["inventory_page_size"], 25)
        self.assertEqual(paid["settings"]["usd_inr_rate"], 90.0)
        self.assertEqual(paid["settings"]["fx_rate_date"], "2027-01-01")
        self.assertEqual(paid["settings"]["max_inventory_items"], 2)
        self.assertEqual(data["stats"]["paid_oss_inventory"], 2)
        self.assertTrue(data["paid_oss"]["settings"]["sources_enabled"])
        matches_js = (Path(self.cfg.docs_dir) / "matches.js").read_text(encoding="utf-8")
        self.assertTrue(matches_js.startswith("window.AGENT_DATA = "))
        self.assertNotIn("user_status", matches_js)

    def test_template_has_inventory_ui_hooks_and_legacy_sections(self) -> None:
        results = build_oss_results(self.cfg, self.profile, now=NOW, offline=True)
        write_dashboard(
            self.cfg, self.store, self.profile, reports=[], run_summary=None, now=NOW, oss_results=results
        )
        html = (Path(self.cfg.docs_dir) / "index.html").read_text(encoding="utf-8")
        for hook in (
            "Paid open-source opportunities",
            'id="oss-matches"',
            "renderOssCard",
            "renderInventory",
            "proposalDraft",
            "ia-paid-status",
            'id="inv-search"',
            'id="inv-source"',
            'id="inv-category"',
            'id="inv-reward"',
            'id="inv-fresh"',
            'id="inv-comp"',
            'id="inv-status"',
            'id="inv-page-size"',
            'id="inv-prev"',
            'id="inv-next"',
            'id="inv-pages"',
            'id="inv-body"',
            'id="inv-export-json"',
            'id="inv-export-csv"',
            'id="inv-fx-note"',
            'id="draft-modal"',
            'id="draft-text"',
            'id="draft-close"',
            "Hackathons",
            "linked PR",
            "Auto-closed from source",
            "Original reward",
            "Stipend if accepted",
            "expected-reward heuristic",
            "Caveats:",
            "competition_known",
        ):
            self.assertIn(hook, html)
        self.assertNotIn("caveats.slice(0, 4)", html)

    def test_new_paid_files_are_gitignored(self) -> None:
        gi = (REPO_ROOT / ".gitignore").read_text(encoding="utf-8")
        for line in ("data/paid_projects_*.json", "data/algora/*"):
            self.assertIn(line, gi)
        self.assertIn("!data/algora/README.md", gi)


class CliPaidProjectTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.cfg_dir = Path(self.tmp.name) / "cli"
        self.cfg = _cfg(
            self.cfg_dir,
            "[paid_oss]\ninclude_live_feeds = false\nmin_score = 0.0\n"
            "max_inventory_items = 500\nusd_inr_rate = 88.0\n",
        )
        self.cfg.data_dir.mkdir(parents=True, exist_ok=True)
        (self.cfg.data_dir / "profile.json").write_text(
            json.dumps({"name": "Test Student", "skills": _profile().skills}, ensure_ascii=False),
            encoding="utf-8",
        )

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def _run(self, args: list[str], *, env_home: Path | None = None) -> tuple[int, str, str]:
        out, err = io.StringIO(), io.StringIO()
        with patch("internship_agent.cli._setup_logging"), patch.dict(
            os.environ, {"INTERN_AGENT_HOME": str(env_home or self.cfg_dir)}
        ), contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = cli_main(args)
        return code, out.getvalue(), err.getvalue()

    def test_oss_inventory_json_draft_status_and_refresh(self) -> None:
        code, out, _ = self._run(["oss", "--offline", "--json", "--limit", "2"])
        self.assertEqual(code, 0)
        data = json.loads(out)
        self.assertGreater(data["inventory_total"], 2)
        self.assertGreaterEqual(len(data["inventory"]), 2)
        self.assertEqual(data["settings"]["usd_inr_rate"], 88.0)
        self.assertIn("algora_legacy", data["live_feeds"])
        inventory_total = data["inventory_total"]
        item_id = data["inventory"][0]["id"]

        code, out, _ = self._run(["oss", "--offline", "--inventory", "--limit", "3"])
        self.assertEqual(code, 0)
        self.assertIn("Full open inventory:", out)
        self.assertIn("paid_projects_inventory.json", out)
        self.assertIn("USD→INR estimates use an offline rate of 88.0", out)
        self.assertIn("more in data/oss_matches.json", out)
        self.assertIn("Sources:", out)

        code, out, _ = self._run(["oss", "--draft", item_id])
        self.assertEqual(code, 0)
        for phrase in (
            "Problem understanding:",
            "Proposed approach:",
            "Test plan:",
            "Time estimate:",
            "Verification questions:",
        ):
            self.assertIn(phrase, out)

        code, out_json, _ = self._run(["oss", "--draft", item_id, "--json"])
        self.assertEqual(code, 0)
        draft_json = json.loads(out_json)
        self.assertEqual(draft_json["id"], item_id)
        self.assertIn("Problem understanding:", draft_json["draft"])

        code, _, err = self._run(["oss", "--draft", "does-not-exist"])
        self.assertEqual(code, 1)
        self.assertIn("No cached paid project matches", err)

        code, out, _ = self._run(["oss", "--set-status", item_id, "applied", "--note", "sent draft"])
        self.assertEqual(code, 0)
        self.assertIn("Applied", out)
        self.assertTrue(Path(self.cfg.paid_projects_state_path).exists())

        code, out, _ = self._run(["oss", "--set-status", item_id, "paid", "--json"])
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(out)["user_status"], "won_paid")

        code, out, _ = self._run(["oss", "--list-tracked", "--json"])
        self.assertEqual(code, 0)
        tracked = json.loads(out)
        self.assertEqual(tracked["count"], inventory_total)
        tracked_item = next(x for x in tracked["items"] if x["id"] == item_id)
        self.assertEqual(tracked_item["user_status"], "won_paid")
        self.assertEqual(tracked_item["notes"], "sent draft")

        code, out, _ = self._run(["oss", "--list-tracked", "--status-filter", "won", "--json"])
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(out)["count"], 1)
        code, out, _ = self._run(["oss", "--list-tracked", "--status-filter", "saved", "--json"])
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(out)["count"], 0)
        code, out, _ = self._run(["oss", "--list-tracked"])
        self.assertEqual(code, 0)
        self.assertIn("Won / Paid", out)

        code, _, err = self._run(["oss", "--set-status", item_id, "bogus"])
        self.assertEqual(code, 2)
        self.assertIn("Unknown status", err)

        # --refresh runs the online code path; include_live_feeds=false keeps
        # this test fully offline while exercising the flag.
        code, out, _ = self._run(["oss", "--refresh", "--json", "--limit", "1"])
        self.assertEqual(code, 0)
        refreshed = json.loads(out)
        self.assertTrue(refreshed["enabled"])
        self.assertEqual(refreshed["live_feeds"]["opire"]["status"], "disabled")

        # Missing profile returns 1 for ranking, but local tracking still works.
        empty_home = Path(self.tmp.name) / "empty"
        _cfg(empty_home, "[paid_oss]\ninclude_live_feeds = false\n")
        code, _, err = self._run(["oss", "--offline"], env_home=empty_home)
        self.assertEqual(code, 1)
        self.assertIn("No profile yet", err)
        code, out, _ = self._run(["oss", "--list-tracked", "--json"], env_home=empty_home)
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(out)["count"], 0)

    def test_cli_list_tracked_empty_text(self) -> None:
        code, out, _ = self._run(["oss", "--list-tracked"])
        self.assertEqual(code, 0)
        self.assertIn("No tracked paid projects yet", out)


if __name__ == "__main__":
    unittest.main()
