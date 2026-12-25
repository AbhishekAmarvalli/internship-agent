"""Dashboard data/rendering tests: eligibility labels, fonts and gate counts."""
from __future__ import annotations

import json
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

from internship_agent.dashboard import build_dashboard_data, write_dashboard
from internship_agent.models import Job, Match, Profile
from internship_agent.storage import Store

from tests.helpers import make_config

NOW = datetime(2026, 12, 25, 9, 30, tzinfo=timezone.utc)


class DashboardTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.cfg = make_config(
            self.tmp.name,
            """
[eligibility]
degree = "B.Tech CSE"
year_of_study = 2
graduation_year = 2029
year_gate = "reject_explicit"
degree_gate = "related"
flag_prior_experience = true
flag_cgpa_cutoff = true
[paid_oss]
include_live_feeds = false
min_score = 0.0
""",
        )
        self.store = Store(self.cfg.db_path)
        self.profile = Profile(
            name="Test Student", headline="B.Tech CSE 2nd year", skills=["Python", "SQL"]
        )

    def tearDown(self) -> None:
        self.store.close()
        self.tmp.cleanup()

    def _add_match(
        self,
        *,
        uid: str,
        title: str,
        eligible: bool = True,
        breakdown: dict | None = None,
        reject_reason: str = "",
    ) -> None:
        job = Job(
            uid=uid, source="greenhouse:stripe", source_tier="official", company="Stripe",
            title=title, location="Remote", remote=True,
            url="https://boards.greenhouse.io/stripe/jobs/1",
            apply_url="https://boards.greenhouse.io/stripe/jobs/1",
            description="Python SQL", first_seen="2026-12-24T08:00:00+00:00",
            last_seen="2026-12-25T08:00:00+00:00",
        )
        self.store.upsert_jobs([job], "2026-12-25T08:00:00+00:00")
        self.store.save_matches(
            [
                Match(
                    job_uid=uid, score=78.0 if eligible else 0.0, eligible=eligible,
                    reject_reason=reject_reason, breakdown=breakdown or {},
                    reasons=["2nd year eligible — posting accepts 2nd year students"],
                    gaps=[], pay_status="paid",
                )
            ],
            "2026-12-25T09:00:00+00:00",
        )

    def test_dashboard_data_exposes_year_labels_and_gate_counts(self) -> None:
        self._add_match(
            uid="ok-eligible", title="Software Engineer Intern",
            breakdown={
                "year_fit": "eligible", "year_label": "2nd year eligible",
                "year_reason": "Posting explicitly accepts 2nd year students",
                "year_evidence": "Open to 2nd year B.Tech students.",
                "reputation": 0.9, "reputation_label": "Major established company",
                "canonical_company": "Stripe",
            },
        )
        self._add_match(
            uid="ok-unstated", title="Data Science Intern",
            breakdown={"year_fit": "unstated", "year_label": "Year not stated — verify"},
        )
        self._add_match(
            uid="rejected", title="Backend Intern", eligible=False,
            breakdown={"gate": "year_of_study", "year_category": "final_year"},
            reject_reason="Year mismatch: Posting asks for final-year students",
        )

        data = build_dashboard_data(
            self.cfg, self.store, self.profile, reports=[], run_summary=None, now=NOW
        )
        self.assertEqual(data["eligibility"]["year_label"], "2nd year")
        self.assertEqual(data["eligibility"]["year_of_study"], 2)
        self.assertEqual(data["eligibility"]["graduation_year"], 2029)
        self.assertEqual(len(data["matches"]), 2)
        by_uid = {m["uid"]: m for m in data["matches"]}
        self.assertEqual(by_uid["ok-eligible"]["yearLabel"], "2nd year eligible")
        self.assertEqual(by_uid["ok-eligible"]["yearFit"], "eligible")
        self.assertEqual(by_uid["ok-unstated"]["yearFit"], "unstated")
        self.assertEqual(data["stats"]["year_eligible_matches"], 1)
        self.assertEqual(data["stats"]["year_unstated_matches"], 1)
        self.assertEqual(data["stats"]["year_filtered_out"], 1)
        self.assertEqual(data["stats"]["filtered_by_gate"]["year_of_study"], 1)

    def test_written_dashboard_is_offline_and_keeps_required_markup(self) -> None:
        self._add_match(
            uid="ok", title="Software Engineer Intern",
            breakdown={"year_fit": "eligible", "year_label": "2nd year eligible"},
        )
        out = write_dashboard(
            self.cfg, self.store, self.profile, reports=[], run_summary=None, now=NOW
        )
        self.assertEqual(out["matches"], 1)
        html = (Path(self.cfg.docs_dir) / "index.html").read_text(encoding="utf-8")
        js = (Path(self.cfg.docs_dir) / "matches.js").read_text(encoding="utf-8")
        self.assertTrue(js.startswith("window.AGENT_DATA = "))
        self.assertIn("Paid open-source opportunities", html)
        self.assertIn('id="oss-matches"', html)
        self.assertIn("renderOssCard", html)
        self.assertIn("2nd year eligible", html)
        self.assertIn("Year not stated — verify", html)
        self.assertIn("data:font/woff2;base64,", html)
        self.assertIn("Newsreader", html)
        self.assertIn("Inter", html)
        self.assertNotIn("fonts.googleapis", html)
        self.assertNotIn("fonts.gstatic", html)
        self.assertNotIn("__EMBEDDED_FONTS__", html)
        self.assertIn('data-theme="dark"', html)
        self.assertIn("--accent: #ee9f7c", html)
        self.assertIn("--accent: #b3441f", html)
        self.assertIn('class="sidebar"', html)
        self.assertIn('data-view-panel="overview"', html)
        self.assertIn('data-view-panel="internships"', html)
        self.assertIn('data-view-panel="oss"', html)
        self.assertIn('data-view-panel="hackathons"', html)
        self.assertIn('id="view-hackathons"', html)
        self.assertIn('id="hack-matches"', html)
        self.assertIn('data-view="hackathons"', html)
        self.assertIn("renderHackCard", html)
        self.assertIn("hack-filters", html)
        self.assertIn("Near you", html)
        data = json.loads((Path(self.cfg.docs_dir) / "matches.json").read_text(encoding="utf-8"))
        self.assertEqual(data["matches"][0]["yearLabel"], "2nd year eligible")
        self.assertIn("hackathons", data)
        self.assertTrue(data["hackathons"]["enabled"])

    def test_dashboard_exposes_hackathon_payload_and_stats(self) -> None:
        self._add_match(
            uid="ok", title="Software Engineer Intern",
            breakdown={"year_fit": "eligible", "year_label": "2nd year eligible"},
        )
        hackathon_results = {
            "generated_at": NOW.isoformat(),
            "enabled": True,
            "home": {"country": "India", "city": "", "region": "", "label": "India"},
            "settings": {"weights": {"skills": 0.34}},
            "sources": {"devfolio": {"status": "ok", "count": 1}},
            "summary": {"fetched": 1, "eligible": 1, "shown": 1, "near": 1},
            "items": [
                {
                    "id": "devfolio:ai-build",
                    "source": "devfolio",
                    "title": "AI Build Weekend",
                    "mode": "offline",
                    "mode_label": "In person",
                    "near_me": True,
                    "near_label": "Near you — Pune, India",
                    "cost": "free",
                    "cost_label": "Free",
                    "score": 88.0,
                }
            ],
        }
        data = build_dashboard_data(
            self.cfg, self.store, self.profile, reports=[], run_summary=None, now=NOW,
            hackathon_results=hackathon_results,
        )
        self.assertEqual(data["stats"]["hackathons_shown"], 1)
        self.assertEqual(data["stats"]["hackathons_near"], 1)
        self.assertEqual(data["hackathons"]["items"][0]["title"], "AI Build Weekend")
        self.assertEqual(data["hackathons"]["home"]["label"], "India")

        out = write_dashboard(
            self.cfg, self.store, self.profile, reports=[], run_summary=None, now=NOW,
            hackathon_results=hackathon_results,
        )
        self.assertEqual(out["hackathons"], 1)
        js = (Path(self.cfg.docs_dir) / "matches.js").read_text(encoding="utf-8")
        self.assertIn("AI Build Weekend", js)
        self.assertIn("Near you — Pune, India", js)
        # External assets are never loaded by the single-file dashboard.
        html = (Path(self.cfg.docs_dir) / "index.html").read_text(encoding="utf-8")
        self.assertNotRegex(html, r'<script[^>]+src="https?://')
        self.assertNotRegex(html, r'<link[^>]+href="https?://')


if __name__ == "__main__":
    unittest.main()
