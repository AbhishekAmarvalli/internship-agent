"""Tests for SQLite storage and digest delivery bookkeeping."""
from __future__ import annotations

import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

from internship_agent.models import Job, Match, Profile
from internship_agent.notify.digest import dedupe_matches, render_digest, send_digest
from internship_agent.notify.email import SendResult
from internship_agent.storage import Store
from internship_agent.textutil import job_uid

from tests.helpers import make_config

NOW = datetime(2026, 12, 24, 9, 30, tzinfo=timezone.utc)


def make_job(
    *,
    source: str = "greenhouse:stripe",
    tier: str = "official",
    company: str = "Stripe",
    title: str = "Software Engineer Intern",
    location: str = "Remote",
    description: str = "Build things with Python and SQL.",
    url: str = "https://boards.greenhouse.io/stripe/jobs/1",
    remote: bool = True,
) -> Job:
    uid = job_uid(company, title, location)
    return Job(
        uid=uid, source=source, source_tier=tier, company=company, title=title,
        location=location, remote=remote, url=url, apply_url=url,
        description=description,
    )


def make_match(uid: str, score: float = 80.0, eligible: bool = True, pay: str = "paid") -> Match:
    return Match(
        job_uid=uid, score=score, eligible=eligible, reject_reason="",
        breakdown={"skill": 0.8, "semantic": 0.2, "trust": 1.0},
        reasons=["Matches your skills"], gaps=["Docker"], pay_status=pay,
    )


class StorageTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.cfg = make_config(self.tmp.name)
        self.store = Store(self.cfg.db_path)

    def tearDown(self) -> None:
        self.store.close()
        self.tmp.cleanup()

    def test_roundtrip_job_and_match(self) -> None:
        job = make_job(title="Data Science Intern")
        self.store.upsert_jobs([job], "2026-12-24T08:00:00+00:00")
        jobs = self.store.get_jobs()
        self.assertEqual(len(jobs), 1)
        self.assertEqual(jobs[0].title, "Data Science Intern")
        self.assertTrue(jobs[0].active)
        self.assertTrue(jobs[0].remote)

        self.store.save_matches([make_match(job.uid, 77.7)], "2026-12-24T08:05:00+00:00")
        got = self.store.get_matches(min_score=70.0)
        self.assertEqual(len(got), 1)
        self.assertEqual(got[0]["score"], 77.7)
        self.assertEqual(got[0]["breakdown"]["skill"], 0.8)
        self.assertEqual(got[0]["reasons"], ["Matches your skills"])
        self.assertTrue(got[0]["eligible"])
        self.assertTrue(got[0]["remote"])
        self.assertEqual(self.store.get_matches(min_score=80.0), [])
        self.assertEqual(self.store.get_matches(min_score=70.0, eligible_only=False)[0]["job_uid"], job.uid)

    def test_upsert_prefers_more_trustworthy_source(self) -> None:
        agg = make_job(source="remoteok", tier="aggregator", description="Long aggregator text " * 5)
        off = make_job(source="greenhouse:stripe", tier="official", description="Official description")
        self.store.upsert_jobs([agg], "2026-12-24T08:00:00+00:00")
        self.store.upsert_jobs([off], "2026-12-24T09:00:00+00:00")
        job = self.store.get_jobs()[0]
        self.assertEqual(job.source, "greenhouse:stripe")
        self.assertEqual(job.source_tier, "official")
        self.assertEqual(job.description, "Official description")
        self.assertEqual(job.first_seen, "2026-12-24T08:00:00+00:00")
        self.assertEqual(job.last_seen, "2026-12-24T09:00:00+00:00")

        # A later, less trustworthy listing must not downgrade source or overwrite description.
        agg2 = make_job(source="remoteok", tier="aggregator", description="Aggregator overwrite")
        self.store.upsert_jobs([agg2], "2026-12-24T10:00:00+00:00")
        job = self.store.get_jobs()[0]
        self.assertEqual(job.source, "greenhouse:stripe")
        self.assertEqual(job.description, "Official description")
        self.assertEqual(job.last_seen, "2026-12-24T10:00:00+00:00")
        self.assertEqual(self.store.upsert_jobs([agg2], "2026-12-24T11:00:00+00:00"), {"inserted": 0, "updated": 1})

    def test_deactivate_missing_per_source_and_stale(self) -> None:
        a = make_job(title="Software Engineer Intern A", source="greenhouse:stripe", tier="official")
        b = make_job(title="Software Engineer Intern B", source="greenhouse:stripe", tier="official")
        c = make_job(title="Data Intern C", source="amazon", tier="official")
        self.store.upsert_jobs([a, b, c], "2026-12-24T08:00:00+00:00")

        # Next run: greenhouse:stripe answered but only lists A; amazon failed (no row touched).
        self.store.upsert_jobs([a], "2026-12-24T09:00:00+00:00")
        closed = self.store.deactivate_missing_for_sources("2026-12-24T09:00:00+00:00", ["greenhouse:stripe"])
        self.assertEqual(closed, 1)
        active = {j.title for j in self.store.get_jobs(active_only=True)}
        self.assertEqual(active, {"Software Engineer Intern A", "Data Intern C"})
        self.assertEqual(self.store.deactivate_missing("2026-12-24T09:00:00+00:00"), 1)
        self.assertEqual({j.title for j in self.store.get_jobs(active_only=True)}, {"Software Engineer Intern A"})

    def test_mark_notified_and_stats(self) -> None:
        a = make_job(title="Software Engineer Intern A")
        b = make_job(title="Data Science Intern B")
        self.store.upsert_jobs([a, b], "2026-12-24T08:00:00+00:00")
        self.store.save_matches([make_match(a.uid, 80.0), make_match(b.uid, 50.0)], "2026-12-24T08:05:00+00:00")
        self.store.mark_notified([a.uid], "2026-12-24T08:10:00+00:00")
        unnotified = self.store.get_matches(min_score=0.0, unnotified_only=True)
        self.assertEqual([m["job_uid"] for m in unnotified], [b.uid])
        stats = self.store.stats(notify_min_score=55.0)
        self.assertEqual(stats["jobs_active"], 2)
        self.assertEqual(stats["eligible_matches"], 2)
        self.assertEqual(stats["notify_ready"], 0)
        self.assertEqual(stats["notified"], 1)
        # A deactivated listing must not inflate eligible / notify-ready counts.
        c = make_job(title="Data Intern C")
        self.store.upsert_jobs([c], "2026-12-24T08:00:00+00:00")  # last_seen 08:00
        self.store.save_matches([make_match(c.uid, 95.0)], "2026-12-24T08:05:00+00:00")
        self.assertEqual(self.store.stats(notify_min_score=55.0)["notify_ready"], 1)
        self.store.deactivate_missing("2026-12-24T09:00:00+00:00")  # all three have last_seen 08:00
        self.assertEqual(self.store.stats(notify_min_score=55.0)["notify_ready"], 0)
        self.assertEqual(self.store.stats()["eligible_matches"], 0)
        self.assertEqual(self.store.get_matches(min_score=0.0), [])

    def test_runs_history(self) -> None:
        run_id = self.store.start_run("2026-12-24T08:00:00+00:00")
        self.store.finish_run(run_id, "ok", {"x": 1}, "2026-12-24T08:01:00+00:00")
        recent = self.store.recent_runs(3)
        self.assertEqual(recent[0]["status"], "ok")
        self.assertEqual(recent[0]["summary"], {"x": 1})


class DigestTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.cfg = make_config(self.tmp.name, "[notify]\nenabled = true\n")
        self.store = Store(self.cfg.db_path)
        self.profile = Profile(name="Abhishek Amarvalli", headline="B.Tech CSE")

    def tearDown(self) -> None:
        self.store.close()
        self.tmp.cleanup()

    def _add(self, job: Job, score: float) -> str:
        self.store.upsert_jobs([job], "2026-12-24T08:00:00+00:00")
        self.store.save_matches([make_match(job.uid, score)], "2026-12-24T08:05:00+00:00")
        return job.uid

    def test_dedupe_matches_keeps_first_and_honours_limit(self) -> None:
        items = [
            {"company": "Stripe", "title": "Software Engineer Intern", "job_uid": "1"},
            {"company": "Stripe Inc.", "title": "Software Engineer Intern!", "job_uid": "2"},
            {"company": "Databricks", "title": "Data Science Intern", "job_uid": "3"},
            {"company": "Figma", "title": "Design Intern", "job_uid": "4"},
        ]
        out = dedupe_matches(items)
        self.assertEqual([m["job_uid"] for m in out], ["1", "3", "4"])
        self.assertEqual([m["job_uid"] for m in dedupe_matches(items, limit=2)], ["1", "3"])

    def test_send_marks_only_the_selected_items(self) -> None:
        # U1 and U2 are the same role from two sources (dedupe key equal).
        u1 = self._add(make_job(company="Stripe", title="Software Engineer Intern - AI", location="Remote"), 90.0)
        u2 = self._add(
            make_job(company="Stripe Inc.", title="Software Engineer Intern - AI", location="Remote - India",
                     source="remoteok", tier="curated"),
            70.0,
        )
        u3 = self._add(make_job(company="Databricks", title="Data Science Intern", location="Remote"), 85.0)
        u4 = self._add(make_job(company="Figma", title="Backend Engineering Intern", location="Remote"), 80.0)

        sent = SendResult("sent_smtp", "ok")
        with patch("internship_agent.notify.digest.send_email", return_value=sent) as mocked:
            result = send_digest(self.cfg, self.store, self.profile, limit=2, now=NOW)
        self.assertEqual(mocked.call_count, 1)
        self.assertEqual(result["status"], "sent_smtp")
        self.assertEqual(result["count"], 2)
        self.assertEqual(result["notified"], 3)  # u1, its duplicate u2, and u3
        self.assertEqual([m["job_uid"] for m in self.store.get_matches(unnotified_only=True)], [u4])
        self.assertEqual(
            {m["job_uid"] for m in self.store.get_matches(unnotified_only=False, min_score=0) if m["notified_at"]},
            {u1, u2, u3},
        )
        # Preview files were written.
        self.assertTrue((self.cfg.outbox_dir / "digest_latest.html").exists())
        self.assertTrue((self.cfg.outbox_dir / "digest_latest.txt").exists())

        # Second run sends only the remaining item.
        with patch("internship_agent.notify.digest.send_email", return_value=sent):
            result2 = send_digest(self.cfg, self.store, self.profile, now=NOW)
        self.assertEqual(result2["count"], 1)
        self.assertEqual(result2["notified"], 1)
        self.assertEqual(result2["top"][0]["company"], "Figma")  # u4 was the only one left
        # Third run has nothing to send and does not call send_email.
        with patch("internship_agent.notify.digest.send_email", return_value=sent) as mocked3:
            result3 = send_digest(self.cfg, self.store, self.profile, now=NOW)
        self.assertEqual(result3["status"], "no_new_matches")
        self.assertEqual(mocked3.call_count, 0)

    def test_dry_run_writes_preview_without_marking(self) -> None:
        uid = self._add(make_job(company="Stripe", title="Software Engineer Intern - AI"), 88.0)
        with patch("internship_agent.notify.digest.send_email") as mocked:
            result = send_digest(self.cfg, self.store, self.profile, dry_run=True, now=NOW)
        self.assertEqual(mocked.call_count, 0)
        self.assertEqual(result["status"], "dry_run")
        self.assertEqual(result["count"], 1)
        self.assertEqual(result["top"][0]["score"], 88.0)
        self.assertEqual([m["job_uid"] for m in self.store.get_matches(unnotified_only=True)], [uid])

    def test_unconfigured_email_falls_back_to_outbox(self) -> None:
        self._add(make_job(company="Stripe", title="Software Engineer Intern - AI"), 88.0)
        with patch("internship_agent.notify.digest.send_email", return_value=SendResult("not_configured", "no creds")):
            result = send_digest(self.cfg, self.store, self.profile, now=NOW)
        self.assertEqual(result["status"], "outbox_only")
        self.assertEqual(len(self.store.get_matches(unnotified_only=True)), 1)

    def test_render_digest_escapes_html_and_includes_disclaimer(self) -> None:
        matches = [
            {
                "score": 91.5, "title": "<script>alert(1)</script> Intern", "company": "Acme & Co",
                "location": "Remote", "remote": True, "pay": "paid", "tier": "official",
                "url": "https://example.com/apply?a=1&b=2", "breakdown": {"skill": 0.9},
                "reasons": ["Matches <b>skills</b>"], "gaps": ["Docker"],
            }
        ]
        subject, html, text = render_digest(self.profile, matches, NOW)
        self.assertIn("1 new match", subject)
        self.assertNotIn("<script>alert(1)</script>", html)
        self.assertIn("&lt;script&gt;alert(1)&lt;/script&gt;", html)
        self.assertIn("Acme &amp; Co", html)
        self.assertIn("a=1&amp;b=2", html)
        self.assertIn("Never pay any registration", html)
        self.assertIn("Intern", text)
        self.assertIn("Apply: https://example.com/apply?a=1&b=2", text)
        self.assertIn("Verify every posting", text)

    def test_render_digest_shows_year_label_and_verification_caveats(self) -> None:
        matches = [
            {
                "score": 72.0, "title": "Software Engineer Intern", "company": "Acme",
                "location": "Remote", "remote": True, "pay": "paid", "tier": "official",
                "url": "https://example.com/apply",
                "breakdown": {
                    "skill": 0.8,
                    "year_fit": "eligible",
                    "year_label": "2nd year eligible",
                    "eligibility_caveats": ["CGPA cut-off mentioned (CGPA 7.5) — verify you meet it"],
                },
                "reasons": [
                    "2nd year eligible — Posting explicitly accepts 2nd year students",
                    "Matches your skills",
                    "⚠ CGPA cut-off mentioned (CGPA 7.5) — verify you meet it",
                ],
                "gaps": [],
            },
            {
                "score": 60.0, "title": "Data Intern", "company": "Beta",
                "location": "Remote", "remote": True, "pay": "unknown", "tier": "curated",
                "url": "https://example.com/beta",
                "breakdown": {
                    "skill": 0.6,
                    "year_fit": "unstated",
                    "year_label": "Year not stated — verify",
                    "eligibility_caveats": ["Prior internship/experience requested — verify you meet it"],
                },
                "reasons": ["Year not stated — verify the posting accepts 2nd year students", "Matches your skills"],
                "gaps": [],
            },
        ]
        _subject, html, text = render_digest(self.profile, matches, NOW)
        self.assertIn("2nd year eligible", html)
        self.assertIn("Year not stated — verify", html)
        self.assertIn("CGPA cut-off mentioned", html)
        self.assertEqual(html.count("CGPA cut-off mentioned"), 1)
        self.assertIn("Prior internship/experience requested", html)
        self.assertIn("2nd year eligible", text)
        self.assertIn("Year not stated — verify", text)
        self.assertIn("! CGPA cut-off mentioned", text)
        self.assertEqual(text.count("CGPA cut-off mentioned"), 1)
        self.assertIn("! Prior internship/experience requested", text)


if __name__ == "__main__":
    unittest.main()
