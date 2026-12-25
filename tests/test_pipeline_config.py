"""Tests for config loading and the offline-capable pipeline helpers."""
from __future__ import annotations

import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

from internship_agent.config import load_config
from internship_agent.models import Job, SourceReport
from internship_agent.pipeline import fetch_jobs
from internship_agent.storage import Store

from tests.helpers import make_config

T1 = datetime(2026, 12, 24, 8, 0, 0, tzinfo=timezone.utc)
T2 = datetime(2026, 12, 24, 9, 0, 0, tzinfo=timezone.utc)


def job(title: str, source: str = "greenhouse:stripe", tier: str = "official", **kw) -> Job:
    return Job(
        uid=f"uid-{title}", source=source, source_tier=tier, company="Stripe",
        title=title, description="Python SQL", **kw,
    )


class ConfigTests(unittest.TestCase):
    def test_defaults_and_overrides_from_toml(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            cfg = make_config(
                tmp,
                """
[profile]
github_username = "someone"
[preferences]
prefer_remote = false
allow_jobs_outside_india = true
allow_onsite_outside_india = false
remote_boost = 7.5
priority_companies = ["Zoho", "  Freshworks ", ""]
excluded_companies = ["BadCo"]
[scoring]
min_match_score = 33
notify_min_score = 66
freshness_grace_days = 21
[eligibility]
degree = "B.Tech CSE"
year_of_study = 2
graduation_year = 2029
year_gate = "warn"
degree_gate = "related"
flag_prior_experience = false
flag_cgpa_cutoff = true
[notify]
timezone = "UTC"
send_empty = true
[sources]
greenhouse = ["stripe", "figma"]
amazon = false
timeout_seconds = 5
max_jobs_per_feed = 50
""",
            )
        self.assertEqual(cfg.profile.github_username, "someone")
        self.assertFalse(cfg.preferences.prefer_remote)
        self.assertTrue(cfg.preferences.allow_jobs_outside_india)
        self.assertFalse(cfg.preferences.allow_onsite_outside_india)
        self.assertEqual(cfg.preferences.remote_boost, 7.5)
        self.assertEqual(cfg.preferences.priority_companies, ["Zoho", "Freshworks"])
        self.assertEqual(cfg.preferences.excluded_companies, ["BadCo"])
        self.assertEqual(cfg.scoring.min_match_score, 33.0)
        self.assertEqual(cfg.scoring.notify_min_score, 66.0)
        self.assertEqual(cfg.scoring.freshness_grace_days, 21)
        self.assertEqual(cfg.notify.timezone, "UTC")
        self.assertTrue(cfg.notify.send_empty)
        self.assertEqual(cfg.sources.greenhouse, ["stripe", "figma"])
        self.assertFalse(cfg.sources.amazon)
        self.assertEqual(cfg.sources.timeout_seconds, 5)
        self.assertEqual(cfg.scoring.max_dashboard_items, 150)
        self.assertEqual(cfg.llm.enabled, False)
        self.assertEqual(cfg.eligibility.degree, "B.Tech CSE")
        self.assertEqual(cfg.eligibility.year_of_study, 2)
        self.assertEqual(cfg.eligibility.graduation_year, 2029)
        self.assertEqual(cfg.eligibility.year_gate, "warn")
        self.assertEqual(cfg.eligibility.degree_gate, "related")
        self.assertFalse(cfg.eligibility.flag_prior_experience)
        self.assertTrue(cfg.eligibility.flag_cgpa_cutoff)
        self.assertTrue(cfg.eligibility.year_gate_active)
        self.assertTrue(cfg.eligibility.degree_gate_active)

    def test_repo_config_loads_with_expected_defaults(self) -> None:
        repo = Path(__file__).resolve().parent.parent
        cfg = load_config(base_dir=repo)
        self.assertEqual(cfg.profile.github_username, "AbhishekAmarvalli")
        self.assertTrue(cfg.preferences.allow_jobs_outside_india)
        self.assertFalse(cfg.preferences.allow_onsite_outside_india)
        self.assertEqual(cfg.scoring.skill_weight + cfg.scoring.semantic_weight + cfg.scoring.role_weight, 1.0)
        self.assertGreaterEqual(len(cfg.sources.greenhouse), 30)
        self.assertEqual(cfg.embeddings.mode, "auto")
        self.assertFalse(cfg.llm.enabled)
        self.assertTrue(cfg.notify.enabled)
        self.assertEqual(cfg.eligibility.degree, "B.Tech CSE")
        self.assertEqual(cfg.eligibility.year_of_study, 2)
        self.assertEqual(cfg.eligibility.graduation_year, 2029)
        self.assertEqual(cfg.eligibility.year_gate, "reject_explicit")
        self.assertEqual(cfg.eligibility.degree_gate, "related")
        self.assertTrue(cfg.eligibility.flag_prior_experience)
        self.assertTrue(cfg.eligibility.flag_cgpa_cutoff)

    def test_paths_are_under_base_and_env_overrides_work(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            with patch.dict(
                "os.environ",
                {"INTERN_AGENT_DATA_DIR": str(base / "custom-data"), "INTERN_AGENT_DOCS_DIR": str(base / "custom-docs")},
            ):
                cfg = load_config(base_dir=base)
            self.assertEqual(cfg.data_dir, (base / "custom-data").resolve())
            self.assertEqual(cfg.docs_dir, (base / "custom-docs").resolve())
            self.assertEqual(cfg.db_path, cfg.data_dir / "agent.db")
            cfg.ensure_dirs()
            self.assertTrue(cfg.inbox_dir.exists())
            self.assertTrue(cfg.outbox_dir.exists())
            self.assertTrue(cfg.raw_dir.exists())


class PipelineFetchTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.cfg = make_config(self.tmp.name)
        self.store = Store(self.cfg.db_path)

    def tearDown(self) -> None:
        self.store.close()
        self.tmp.cleanup()

    def test_fetch_jobs_closes_missing_items_only_for_ok_sources(self) -> None:
        jobs_round1 = [
            job("A", source="greenhouse:stripe"),
            job("B", source="greenhouse:stripe"),
            job("C", source="amazon"),
        ]
        reports_round1 = [
            SourceReport(source="greenhouse:stripe", tier="official", ok=True),
            SourceReport(source="amazon", tier="official", ok=True),
        ]
        with patch("internship_agent.pipeline.fetch_all_sources", return_value=(jobs_round1, reports_round1)):
            _, info1 = fetch_jobs(self.cfg, self.store, now=T1)
        self.assertEqual(info1["inserted"], 3)
        self.assertEqual(info1["sources_ok"], 2)
        self.assertEqual(info1["deactivated"], 0)

        # greenhouse:stripe now lists only A; amazon failed this run and must keep C.
        jobs_round2 = [job("A", source="greenhouse:stripe")]
        reports_round2 = [
            SourceReport(source="greenhouse:stripe", tier="official", ok=True),
            SourceReport(source="amazon", tier="official", ok=False, error="timeout"),
        ]
        with patch("internship_agent.pipeline.fetch_all_sources", return_value=(jobs_round2, reports_round2)):
            _, info2 = fetch_jobs(self.cfg, self.store, now=T2)
        self.assertEqual(info2["inserted"], 0)
        self.assertEqual(info2["deactivated"], 1)
        self.assertEqual({j.title for j in self.store.get_jobs(active_only=True)}, {"A", "C"})

    def test_all_sources_failed_keeps_cache(self) -> None:
        reports_ok = [SourceReport(source="greenhouse:stripe", tier="official", ok=True)]
        with patch("internship_agent.pipeline.fetch_all_sources", return_value=([job("A")], reports_ok)):
            fetch_jobs(self.cfg, self.store, now=T1)
        failed = [SourceReport(source="greenhouse:stripe", tier="official", ok=False, error="offline")]
        with patch("internship_agent.pipeline.fetch_all_sources", return_value=([], failed)):
            _, info = fetch_jobs(self.cfg, self.store, now=T2)
        self.assertEqual(info["deactivated"], 0)
        self.assertEqual(len(self.store.get_jobs(active_only=True)), 1)


if __name__ == "__main__":
    unittest.main()
