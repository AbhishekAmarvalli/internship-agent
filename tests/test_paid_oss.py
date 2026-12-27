"""Tests for paid open-source catalog, live bounty feed, ranking, dashboard and digest."""
from __future__ import annotations

import contextlib
import io
import json
import os
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

from internship_agent.cli import main as cli_main
from internship_agent.dashboard import write_dashboard
from internship_agent.models import Job, Match, OssOpportunity, Profile
from internship_agent.notify.digest import render_digest, send_digest
from internship_agent.notify.email import SendResult
from internship_agent.oss import (
    build_oss_results,
    curated_catalog,
    fetch_opire_bounties,
    load_live_cache,
    rank_oss,
    save_live_cache,
    write_oss_results,
)
from internship_agent.oss.feeds import parse_opire_rewards
from internship_agent.storage import Store
from internship_agent.textutil import job_uid

from tests.helpers import make_config

NOW = datetime(2026, 12, 25, 12, 0, tzinfo=timezone.utc)


def _opp(**kw) -> OssOpportunity:
    base = dict(
        id="x",
        kind="bounty",
        title="Python ML API microtask",
        org="ExampleOrg",
        url="https://example.org/task",
        description="Fix a Python machine learning API endpoint. pandas data pipeline.",
        pay_text="$100 USD bounty",
        pay_kind="bounty",
        pay_usd_est=100.0,
        pace="microtask",
        intensity="flexible",
        weekly_hours="Flexible; microtask",
        remote=True,
        india_eligible="check",
        student_ok=True,
        experience_required=False,
        availability="open",
        deadline=None,
        deadline_text="Open now",
        timeline="microtask",
        skills=["Python", "SQL", "Machine Learning"],
        learning=["ML/AI research", "backend/APIs"],
        domains=["AI/ML tools", "developer tools"],
        verified_on="2026-12-25",
    )
    base.update(kw)
    return OssOpportunity(**base)


def _profile() -> Profile:
    return Profile(
        name="Abhishek Amarvalli",
        skills=["Python", "SQL", "Java", "C++", "Machine Learning", "Pandas"],
        skill_weights={"Python": 1.2, "SQL": 1.0, "Java": 1.0, "C++": 1.0, "Machine Learning": 1.3, "Pandas": 1.1},
    )


class CatalogTests(unittest.TestCase):
    def test_catalog_has_all_five_kinds_and_unique_ids(self) -> None:
        items = curated_catalog()
        self.assertGreaterEqual(len(items), 10)
        self.assertEqual(
            {i.kind for i in items},
            {"mentorship", "bounty", "fellowship", "sponsored_project", "hackathon"},
        )
        ids = [i.id for i in items]
        self.assertEqual(len(ids), len(set(ids)))
        for i in items:
            self.assertTrue(i.url.startswith("https://"), i.id)
            self.assertTrue(i.apply_url.startswith("https://"), i.id)
            self.assertIn(i.pay_kind, {"guaranteed", "bounty", "varies", "select", "prize"})
            self.assertEqual(i.verified_on, "2026-12-25")
            self.assertTrue(i.requirements, i.id)
            self.assertTrue(i.remote)
            self.assertIn(i.india_eligible, {"yes", "conditional", "check"})

    def test_catalog_contains_verified_spring_2027_dates_and_pay(self) -> None:
        by_id = {i.id: i for i in curated_catalog()}
        gsoc = by_id["gsoc-2027"]
        self.assertEqual(gsoc.deadline, "2027-03-30")
        self.assertIn("$1,500", gsoc.pay_text)
        self.assertEqual(gsoc.pay_kind, "guaranteed")
        self.assertEqual(gsoc.pay_basis, "range")
        self.assertTrue(any("medium-tier" in c for c in gsoc.caveats))
        self.assertEqual(by_id["lfx-rv-sparse-pytorch-2027"].deadline, "2027-02-07")
        self.assertEqual(by_id["foss-hack-2027"].pay_kind, "prize")
        self.assertEqual(by_id["foss-hack-2027"].deadline, "2027-02-28")
        self.assertEqual(by_id["foss-hack-2027"].pay_usd_est, 5681.82)
        self.assertEqual(by_id["foss-hack-2027"].pay_currency, "INR")
        self.assertEqual(by_id["c4gt-dmp-2027"].pay_usd_est, 1136.36)
        self.assertEqual(by_id["outreachy-may-2027"].intensity, "full_time")
        self.assertEqual(by_id["outreachy-may-2027"].india_eligible, "conditional")


class OpireFeedTests(unittest.TestCase):
    def _payload(self):
        return [
            {
                "id": "a1",
                "title": "Example: add Python SDK helper",
                "url": "https://github.com/org/repo/issues/1",
                "organization": {"name": "org"},
                "project": {"name": "repo"},
                "programmingLanguages": ["TypeScript", "Python"],
                "pendingPrice": {"value": 10000, "unit": "USD_CENT"},
                "tryingUsers": [{"id": "u1"}, {"id": "u2"}],
                "claimerUsers": [{"id": "u1"}],
            },
            {
                "id": "a2",
                "title": "Small $0 price task",
                "url": "https://github.com/org/repo/issues/2",
                "pendingPrice": {"value": 0, "unit": "USD_CENT"},
            },
            {
                "id": "b1",
                "title": "Not a GitHub issue",
                "url": "https://example.com/x",
                "pendingPrice": {"value": 5000, "unit": "USD_CENT"},
            },
            {
                "id": "c1",
                "title": "Auto solve hcapcha forms",
                "url": "https://github.com/spam/repo/issues/7",
                "programmingLanguages": ["Python"],
                "pendingPrice": {"value": 2000, "unit": "USD_CENT"},
            },
            {
                "id": "d1",
                "title": "Fix pandas groupby bug",
                "url": "https://github.com/org/repo/issues/3",
                "organization": {"name": "org"},
                "project": {"name": "repo"},
                "programmingLanguages": ["python"],
                "pendingPrice": {"value": 4250, "unit": "USD_CENT"},
            },
            # Duplicate id must be ignored.
            {
                "id": "d1",
                "title": "Duplicate",
                "url": "https://github.com/org/repo/issues/4",
                "pendingPrice": {"value": 1000, "unit": "USD_CENT"},
            },
        ]

    def test_parse_opire_rewards_converts_money_filters_spam_and_tracks_competition(self) -> None:
        items = parse_opire_rewards(self._payload(), now=NOW)
        self.assertEqual([i.id for i in items], ["opire:a1", "opire:d1"])
        first, second = items
        self.assertEqual(first.pay_usd_est, 100.0)
        self.assertEqual(first.pay_kind, "bounty")
        self.assertTrue(first.live)
        self.assertEqual(first.competition, 2)
        self.assertIn("TypeScript", first.skills)
        self.assertIn("Python", first.skills)
        self.assertEqual(first.domains, [])
        self.assertTrue(any("real funded task" in r for r in first.requirements))
        self.assertTrue(any("2 solver(s)" in r for r in first.requirements))
        self.assertEqual(second.pay_usd_est, 42.5)
        self.assertEqual(second.competition, 0)
        self.assertEqual(second.source, "opire")
        self.assertIn("$42.50", second.pay_text)

    def test_fetch_opire_bounties_uses_configured_timeout(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            cfg = make_config(tmp)
            with patch("internship_agent.oss.feeds.fetch_json", return_value=self._payload()) as mocked:
                items = fetch_opire_bounties(cfg, now=NOW)
            self.assertEqual(len(items), 2)
            self.assertEqual(mocked.call_args.kwargs["timeout"], cfg.paid_oss.timeout_seconds)


class RankingTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.cfg = make_config(self.tmp.name, "[paid_oss]\ninclude_live_feeds = false\nmin_score = 0.0\n")
        self.profile = _profile()

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_microtask_beats_fulltime_conditional_despite_lower_sticker_pay(self) -> None:
        micro = _opp(id="micro")
        outreach = _opp(
            id="outreach",
            title="Full-time fellowship",
            kind="fellowship",
            pay_text="$7,000 stipend",
            pay_kind="guaranteed",
            pay_usd_est=7000.0,
            pace="cohort",
            intensity="full_time",
            weekly_hours="30 h/week for 12 weeks",
            availability="tba",
            india_eligible="conditional",
            deadline=None,
        )
        rows = {r["id"]: r for r in rank_oss([micro, outreach], self.profile, self.cfg, now=NOW)}
        self.assertGreater(rows["micro"]["score"], rows["outreach"]["score"])
        gates = rows["outreach"]["breakdown"]["gates"]
        self.assertTrue(any(g.startswith("Time gate") for g in gates))
        self.assertTrue(any(g.startswith("Eligibility gate") for g in gates))
        self.assertLess(rows["outreach"]["breakdown"]["multiplier"], 1.0)

    def test_competition_lowers_expected_money(self) -> None:
        solo = _opp(id="solo", competition=0)
        crowded = _opp(id="crowded", competition=40)
        rows = {r["id"]: r for r in rank_oss([solo, crowded], self.profile, self.cfg, now=NOW)}
        self.assertGreater(rows["solo"]["breakdown"]["money"], rows["crowded"]["breakdown"]["money"])
        self.assertGreater(rows["solo"]["score"], rows["crowded"]["score"])
        self.assertEqual(rows["solo"]["breakdown"]["gates"], [])

    def test_bitcoin_and_freedom_tech_entries_kept_but_lower_weighted(self) -> None:
        plain = _opp(id="plain", title="Open-source tools grant", description="Grants for open-source developer tooling.")
        bitcoin = _opp(
            id="btc", title="Bitcoin developer grant",
            description="Grants for Bitcoin, nostr and freedom tech contributors.",
        )
        rows = {r["id"]: r for r in rank_oss([plain, bitcoin], self.profile, self.cfg, now=NOW)}
        self.assertIn("btc", rows)
        self.assertTrue(rows["btc"]["breakdown"]["freedom_tech"])
        self.assertFalse(rows["plain"]["breakdown"]["freedom_tech"])
        self.assertLess(rows["btc"]["score"], rows["plain"]["score"])
        self.assertAlmostEqual(
            rows["btc"]["breakdown"]["multiplier"],
            rows["plain"]["breakdown"]["multiplier"] * 0.75,
            places=3,
        )
        self.assertTrue(any("Lower weight" in g for g in rows["btc"]["breakdown"]["gates"]))

    def test_outreachy_kept_with_prominent_eligibility_criteria(self) -> None:
        items = {i["id"]: i for i in rank_oss(curated_catalog(), self.profile, self.cfg, now=NOW)}
        row = items["outreachy-may-2027"]
        self.assertIn("outreachy", row["id"])
        joined_reqs = " ".join(row["requirements"]).casefold()
        self.assertIn("under-representation", joined_reqs)
        self.assertIn("42 consecutive days", joined_reqs)
        joined_gates = " ".join(row["breakdown"]["gates"]).casefold()
        self.assertIn("42 consecutive days", joined_gates)
        self.assertIn("no full-time job", joined_gates)
        self.assertIn("18+", joined_gates)

    def test_gate_experience_penalty_for_project_grants(self) -> None:
        grant = _opp(id="grant", kind="sponsored_project", pace="project", experience_required=True)
        row = rank_oss([grant], self.profile, self.cfg, now=NOW)[0]
        self.assertAlmostEqual(row["breakdown"]["multiplier"], 0.85)
        self.assertLess(row["score"], row["breakdown"]["raw_score"])

    def test_expired_deadline_is_flagged_and_excluded_from_results(self) -> None:
        expired = _opp(id="old", title="Old bounty", deadline="2026-12-01")
        active = _opp(id="new", title="Fresh bounty", deadline="2027-02-01")
        rows = {r["id"]: r for r in rank_oss([expired, active], self.profile, self.cfg, now=NOW)}
        self.assertTrue(rows["old"]["expired"])
        self.assertIn("Deadline has passed", rows["old"]["breakdown"]["gates"])
        self.assertFalse(rows["new"]["expired"])
        self.assertEqual(rows["new"]["status"], "upcoming")

        with patch("internship_agent.oss.rank.curated_catalog", return_value=[expired, active]):
            results = build_oss_results(self.cfg, self.profile, now=NOW, offline=True)
        ids = [i["id"] for i in results["items"]]
        self.assertEqual(ids, ["new"])
        self.assertEqual(results["summary"]["expired"], 1)

    def test_live_feed_offline_cache_and_failure_fallback(self) -> None:
        cfg = make_config(self.tmp.name, "[paid_oss]\nmin_score = 0.0\n")
        live = _opp(id="opire:1", live=True, source="opire", title="Cached live bounty")
        save_live_cache(cfg, [live], now=NOW)
        self.assertEqual(len(load_live_cache(cfg)), 1)

        opps, info = self._collect(cfg, offline=True)
        self.assertEqual(info["opire"]["status"], "cached")
        self.assertEqual(info["opire"]["count"], 1)
        self.assertTrue(any(o.id == "opire:1" for o in opps))

        with patch("internship_agent.oss.rank.fetch_opire_bounties", side_effect=RuntimeError("network down")):
            opps, info = self._collect(cfg, offline=False)
        self.assertEqual(info["opire"]["status"], "cached")
        self.assertIn("network down", info["opire"]["error"])
        self.assertTrue(any(o.id == "opire:1" for o in opps))

        cfg2 = make_config(Path(self.tmp.name) / "fresh", "[paid_oss]\nmin_score = 0.0\n")
        with patch("internship_agent.oss.rank.fetch_opire_bounties", side_effect=RuntimeError("offline")):
            opps, info = self._collect(cfg2, offline=False)
        self.assertEqual(info["opire"]["status"], "error")
        self.assertTrue(all(not o.live for o in opps))
        opps, info = self._collect(cfg2, offline=True)
        self.assertEqual(info["opire"]["status"], "skipped_offline")
        self.assertTrue(all(not o.live for o in opps))

    def _collect(self, cfg, *, offline: bool):
        from internship_agent.oss.rank import collect_opportunities

        return collect_opportunities(cfg, NOW, offline=offline)

    def test_build_results_disabled_and_limits(self) -> None:
        cfg = make_config(
            self.tmp.name,
            "[paid_oss]\ninclude_live_feeds = false\nmin_score = 0.0\n"
            "max_dashboard_items = 3\ndigest_items = 2\ncli_items = 4\n",
        )
        results = build_oss_results(cfg, self.profile, now=NOW, offline=True)
        self.assertTrue(results["enabled"])
        self.assertEqual(len(results["items"]), 4)  # enough for the largest consumer (cli)
        self.assertEqual(results["summary"]["shown"], 4)
        self.assertEqual(results["live_feeds"]["opire"]["status"], "disabled")
        self.assertEqual(results["catalog_verified_on"], "2026-12-25")
        self.assertIn("weights", results["settings"])
        for item in results["items"]:
            self.assertNotIn("description", item)
            self.assertIn("breakdown", item)
            self.assertIn("requirements", item)

        cfg_off = make_config(self.tmp.name, "[paid_oss]\nenabled = false\n")
        off = build_oss_results(cfg_off, self.profile, now=NOW, offline=True)
        self.assertFalse(off["enabled"])
        self.assertEqual(off["items"], [])
        self.assertEqual(off["summary"]["active"], 0)

    def test_include_live_feeds_false_skips_fetch(self) -> None:
        with patch("internship_agent.oss.rank.fetch_opire_bounties") as mocked:
            results = build_oss_results(self.cfg, self.profile, now=NOW, offline=False)
        self.assertEqual(mocked.call_count, 0)
        self.assertTrue(results["items"])
        self.assertTrue(all(not i["live"] for i in results["items"]))


class DashboardAndDigestTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.cfg = make_config(
            self.tmp.name,
            "[paid_oss]\ninclude_live_feeds = false\nmin_score = 0.0\n"
            "max_dashboard_items = 2\ndigest_items = 1\n",
        )
        self.profile = _profile()
        self.store = Store(self.cfg.db_path)

    def tearDown(self) -> None:
        self.store.close()
        self.tmp.cleanup()

    def test_dashboard_embeds_sliced_paid_oss_data_and_section(self) -> None:
        results = build_oss_results(self.cfg, self.profile, now=NOW, offline=True)
        self.assertGreater(len(results["items"]), 2)
        out = write_dashboard(
            self.cfg, self.store, self.profile, reports=[], run_summary=None, now=NOW, oss_results=results
        )
        self.assertEqual(out["paid_oss"], 2)
        data = json.loads((Path(self.cfg.docs_dir) / "matches.json").read_text(encoding="utf-8"))
        self.assertEqual(len(data["paid_oss"]["items"]), 2)
        self.assertEqual(data["stats"]["paid_oss_shown"], 2)
        self.assertTrue(data["paid_oss"]["catalog_verified_on"])
        html = (Path(self.cfg.docs_dir) / "index.html").read_text(encoding="utf-8")
        self.assertIn("Paid open-source opportunities", html)
        self.assertIn('id="oss-matches"', html)
        self.assertIn("renderOssCard", html)
        js = (Path(self.cfg.docs_dir) / "matches.js").read_text(encoding="utf-8")
        self.assertTrue(js.startswith("window.AGENT_DATA = "))

    def test_digest_renders_oss_picks_with_escaping_and_pay_labels(self) -> None:
        matches = [
            {
                "score": 91.5, "title": "Software Engineer Intern", "company": "Acme & Co",
                "location": "Remote", "remote": True, "pay": "paid", "tier": "official",
                "url": "https://example.com/apply", "breakdown": {"skill": 0.9},
                "reasons": ["Matches skills"], "gaps": [],
            }
        ]
        picks = [
            {
                "score": 88.0, "title": "<script>alert(1)</script> Python bounty", "org": "Org <b>X</b>",
                "kind": "bounty", "kind_label": "Bounty / microtask", "pay_kind": "bounty",
                "pay_text": "Pay $100 <now>", "deadline_text": "Open now",
                "apply_url": "https://example.com/task?a=1&b=2", "live": True, "competition": 7,
                "reasons": ["Matches Python", "Cash bounty"], "requirements": ["Check payout", "Never pay fees"],
            }
        ]
        subject, html, text = render_digest(self.profile, matches, NOW, oss_picks=picks)
        self.assertIn("+ 1 paid OSS pick", subject)
        self.assertNotIn("<script>alert(1)</script>", html)
        self.assertIn("&lt;script&gt;alert(1)&lt;/script&gt;", html)
        self.assertIn("Paid open-source picks", html)
        self.assertIn("Cash bounty", html)
        self.assertIn("7 solvers competing", html)
        self.assertIn("a=1&amp;b=2", html)
        self.assertIn("Never pay any registration", html)
        self.assertIn("PAID OPEN-SOURCE PICKS", text)
        self.assertIn("Caveats: Check payout; Never pay fees", text)
        self.assertIn("https://example.com/task?a=1&b=2", text)

        subject_no, html_no, text_no = render_digest(self.profile, matches, NOW)
        self.assertNotIn("paid OSS", subject_no)
        self.assertNotIn("Paid open-source picks", html_no)
        self.assertNotIn("PAID OPEN-SOURCE PICKS", text_no)

    def test_send_digest_includes_oss_picks_and_keeps_notified_tracking(self) -> None:
        job = Job(
            uid=job_uid("Stripe", "Software Engineer Intern", "Remote"),
            source="greenhouse:stripe", source_tier="official", company="Stripe",
            title="Software Engineer Intern", location="Remote", remote=True,
            url="https://boards.greenhouse.io/stripe/jobs/1",
            apply_url="https://boards.greenhouse.io/stripe/jobs/1",
            description="Python SQL",
        )
        self.store.upsert_jobs([job], "2026-12-25T08:00:00+00:00")
        self.store.save_matches(
            [Match(job_uid=job.uid, score=88.0, eligible=True, reject_reason="",
                   breakdown={"skill": 0.8}, reasons=["Matches skills"], gaps=[], pay_status="paid")],
            "2026-12-25T08:05:00+00:00",
        )
        results = build_oss_results(self.cfg, self.profile, now=NOW, offline=True)
        with patch("internship_agent.notify.digest.send_email", return_value=SendResult("sent_resend", "ok")) as mocked:
            result = send_digest(self.cfg, self.store, self.profile, now=NOW, oss_results=results)
        self.assertEqual(result["status"], "sent_resend")
        self.assertEqual(result["count"], 1)
        self.assertEqual(result["notified"], 1)
        self.assertEqual(len(result["oss_picks"]), 1)
        self.assertEqual(len(self.store.get_matches(unnotified_only=True)), 0)
        preview = (self.cfg.outbox_dir / "digest_latest.html").read_text(encoding="utf-8")
        self.assertIn("Paid open-source picks", preview)
        self.assertEqual(mocked.call_count, 1)

    def test_send_digest_reads_cached_oss_results_when_not_passed(self) -> None:
        self.cfg = make_config(
            self.tmp.name,
            "[paid_oss]\ninclude_live_feeds = false\nmin_score = 0.0\ndigest_items = 1\n",
        )
        results = build_oss_results(self.cfg, self.profile, now=NOW, offline=True)
        write_oss_results(self.cfg, results)
        job = Job(
            uid="u-cache", source="greenhouse:stripe", source_tier="official", company="Stripe",
            title="Data Intern", location="Remote", remote=True,
            url="https://example.com/job", apply_url="https://example.com/job", description="Python",
        )
        self.store.upsert_jobs([job], "2026-12-25T08:00:00+00:00")
        self.store.save_matches(
            [Match(job_uid=job.uid, score=80.0, eligible=True, reject_reason="",
                   breakdown={}, reasons=["Matches skills"], gaps=[], pay_status="unknown")],
            "2026-12-25T08:05:00+00:00",
        )
        result = send_digest(self.cfg, self.store, self.profile, dry_run=True, now=NOW)
        self.assertEqual(result["status"], "dry_run")
        self.assertEqual(len(result["oss_picks"]), 1)

    def test_cli_oss_offline_prints_and_respects_kind_and_limit(self) -> None:
        cfg_dir = Path(self.tmp.name) / "cli"
        cfg = make_config(
            cfg_dir,
            "[paid_oss]\ninclude_live_feeds = false\nmin_score = 0.0\n",
        )
        cfg.data_dir.mkdir(parents=True, exist_ok=True)
        (cfg.data_dir / "profile.json").write_text(
            json.dumps({"name": "Abhishek Amarvalli", "skills": self.profile.skills}, ensure_ascii=False),
            encoding="utf-8",
        )
        out = io.StringIO()
        with patch("internship_agent.cli._setup_logging"), patch.dict(
            os.environ, {"INTERN_AGENT_HOME": str(cfg_dir)}
        ), contextlib.redirect_stdout(out):
            code = cli_main(["oss", "--offline", "--kind", "mentorship", "--limit", "2"])
        self.assertEqual(code, 0)
        text = out.getvalue()
        self.assertIn("Mentorship program", text)
        self.assertIn("more in data/oss_matches.json", text)
        self.assertEqual(sum(1 for line in text.splitlines() if line.strip().startswith(("1.", "2.", "3."))), 2)

        out_json = io.StringIO()
        with patch("internship_agent.cli._setup_logging"), patch.dict(
            os.environ, {"INTERN_AGENT_HOME": str(cfg_dir)}
        ), contextlib.redirect_stdout(out_json):
            code = cli_main(["oss", "--offline", "--json", "--limit", "2"])
        self.assertEqual(code, 0)
        data = json.loads(out_json.getvalue())
        self.assertTrue(data["enabled"])
        self.assertEqual(len(data["items"]), 2)
        self.assertEqual(data["catalog_verified_on"], "2026-12-25")
        self.assertTrue((cfg.data_dir / "oss_matches.json").exists())


if __name__ == "__main__":
    unittest.main()
