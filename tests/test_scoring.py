"""Tests for scoring: TF-IDF similarity, location fit, verification and gates."""
from __future__ import annotations

import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from unittest.mock import patch

from internship_agent.models import Job, Profile
from internship_agent.scoring.location_fit import classify_location
from internship_agent.scoring.rank import _freshness, score_jobs
from internship_agent.scoring.similarity import SimilarityEngine
from internship_agent.scoring.verify import verify_job
from internship_agent.config import Preferences
from internship_agent.taxonomy import find_scam_flags

from tests.helpers import make_config

NOW = datetime(2026, 12, 24, 12, 0, tzinfo=timezone.utc)


def make_job(
    *,
    uid: str,
    title: str = "Software Engineer Intern",
    company: str = "Stripe",
    location: str = "Bengaluru, Karnataka, IND",
    remote: bool = False,
    description: str = "Build backend services with Python, SQL, Pandas and machine learning.",
    source: str = "greenhouse:stripe",
    tier: str = "official",
    posted_at: str | None = None,
    salary: str = "",
    url: str = "https://boards.greenhouse.io/stripe/jobs/1",
) -> Job:
    return Job(
        uid=uid, source=source, source_tier=tier, company=company, title=title,
        location=location, remote=remote, url=url, apply_url=url,
        description=description, salary=salary, posted_at=posted_at,
    )


PROFILE = Profile(
    name="Test Student",
    headline="B.Tech CSE student",
    skills=["Python", "SQL", "Pandas", "Machine Learning", "Git"],
    skill_weights={"Python": 1.0, "SQL": 0.9, "Pandas": 0.7, "Machine Learning": 0.9, "Git": 0.5},
    text="B.Tech CSE student. Python SQL Pandas machine learning Git projects. Data pipelines and APIs.",
)


class SimilarityTests(unittest.TestCase):
    def test_tfidf_prefers_relevant_document_and_stays_in_bounds(self) -> None:
        engine = SimilarityEngine(PROFILE.text, mode="off")
        self.assertEqual(engine.backend, "tfidf")
        docs = [
            "Software Engineer Intern: build Python SQL data pipelines and machine learning models with Pandas and Git.",
            "Marketing Intern: plan social media campaigns, brand events and copywriting for seasonal launches.",
        ]
        engine.prepare(docs)
        relevant = engine.score(docs[0], index=0)
        irrelevant = engine.score(docs[1], index=1)
        self.assertGreaterEqual(relevant, 0.0)
        self.assertLessEqual(relevant, 1.0)
        self.assertGreater(relevant, 0.5)
        self.assertGreater(relevant, irrelevant * 2)
        self.assertLess(irrelevant, 0.5)

    def test_score_without_prepare(self) -> None:
        engine = SimilarityEngine(PROFILE.text, mode="off")
        good = engine.score("Python SQL Pandas machine learning Git data pipelines")
        bad = engine.score("Retail store assistant helping customers with fashion merchandising")
        self.assertGreater(good, bad)
        self.assertGreater(good, 0.5)

    def test_idf_downweights_terms_in_every_document(self) -> None:
        # "alpha" appears in one doc, "beta" in two -> alpha has the higher IDF.
        with patch("internship_agent.scoring.similarity._TFIDF_GAIN", 1.0):
            engine = SimilarityEngine("python alpha beta", mode="off")
            docs = ["python alpha", "python beta", "python beta"]
            engine.prepare(docs)
            self.assertGreater(engine.score(docs[0], index=0), engine.score(docs[1], index=1))


class LocationFitTests(unittest.TestCase):
    def _fit(self, **kw):
        job = make_job(uid="x", **kw)
        return classify_location(job, Preferences())

    def test_india_onsite(self) -> None:
        fit = self._fit(location="Bengaluru, Karnataka, IND", remote=False)
        self.assertEqual(fit.kind, "onsite_india")
        self.assertEqual(fit.adjustment, 0.0)
        self.assertFalse(fit.restricted)

    def test_india_remote(self) -> None:
        fit = self._fit(location="Bengaluru, India", remote=True)
        self.assertEqual(fit.kind, "remote_india")
        self.assertEqual(fit.adjustment, 5.0)
        self.assertFalse(fit.restricted)

    def test_global_remote(self) -> None:
        fit = self._fit(location="Anywhere in the World", remote=True)
        self.assertEqual(fit.kind, "remote_global")
        self.assertEqual(fit.adjustment, 5.0)
        self.assertFalse(fit.restricted)

    def test_remote_without_location_is_global(self) -> None:
        fit = self._fit(location="", remote=True)
        self.assertEqual(fit.kind, "remote_global")
        self.assertFalse(fit.restricted)

    def test_remote_restricted_to_another_region(self) -> None:
        for loc in ("USA", "Remote - US", "Remote - Ireland", "Canada", "EMEA"):
            fit = self._fit(location=loc, remote=True)
            self.assertEqual(fit.kind, "remote_restricted", loc)
            self.assertTrue(fit.restricted, loc)
            self.assertEqual(fit.adjustment, -20.0, loc)

    def test_onsite_abroad(self) -> None:
        for loc in ("San Francisco, CA", "London, United Kingdom", "Dublin", "Hybrid - New York, NY"):
            fit = self._fit(location=loc, remote=False)
            self.assertEqual(fit.kind, "onsite_abroad", loc)
            self.assertTrue(fit.restricted, loc)
            self.assertEqual(fit.adjustment, -25.0, loc)

    def test_unknown_location_is_neutral(self) -> None:
        fit = self._fit(location="", remote=False)
        self.assertEqual(fit.kind, "onsite_unknown")
        self.assertEqual(fit.adjustment, 0.0)
        self.assertFalse(fit.restricted)


class FreshnessTests(unittest.TestCase):
    def test_grace_then_decay_with_floor(self) -> None:
        self.assertEqual(_freshness(NOW.isoformat(), NOW, grace_days=14), 1.0)
        fourteen = (datetime(2026, 12, 10, 12, 0, tzinfo=timezone.utc)).isoformat()
        self.assertEqual(_freshness(fourteen, NOW, grace_days=14), 1.0)
        old = (datetime(2026, 11, 10, 12, 0, tzinfo=timezone.utc)).isoformat()  # 44 days
        self.assertAlmostEqual(_freshness(old, NOW, grace_days=14), 1.0 - 30 * 0.004, places=3)
        ancient = (datetime(2024, 1, 1, tzinfo=timezone.utc)).isoformat()
        self.assertEqual(_freshness(ancient, NOW, grace_days=14), 0.65)
        self.assertEqual(_freshness(None, NOW), 1.0)
        self.assertEqual(_freshness("garbage", NOW), 1.0)


class VerifyTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.cfg = make_config(self.tmp.name)

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_official_board_trusted(self) -> None:
        res = verify_job(make_job(uid="a"), self.cfg)
        self.assertTrue(res.eligible)
        self.assertEqual(res.trust, 1.0)
        self.assertEqual(res.reputation, 0.9)  # Stripe is a "major established company"
        self.assertEqual(res.canonical_company, "Stripe")

    def test_unpaid_allowed_only_for_reputable(self) -> None:
        bad = verify_job(
            make_job(uid="b", company="Totally Unknown Startup XYZ", description="Unpaid internship. College credit only."),
            self.cfg,
        )
        self.assertFalse(bad.eligible)
        self.assertEqual(bad.pay_status, "unpaid")
        self.assertIn("Unpaid internship", bad.reject_reason)

        good = verify_job(
            make_job(uid="c", company="Google", description="Unpaid internship. College credit only."),
            self.cfg,
        )
        self.assertTrue(good.eligible)
        self.assertEqual(good.pay_status, "unpaid")

    def test_paid_unknown_company_is_allowed(self) -> None:
        res = verify_job(
            make_job(uid="d", company="Totally Unknown Startup XYZ", description="Paid internship, stipend Rs 25,000 per month."),
            self.cfg,
        )
        self.assertTrue(res.eligible)
        self.assertEqual(res.pay_status, "paid")
        self.assertLess(res.reputation, 0.8)

    def test_scam_fee_is_hard_reject(self) -> None:
        res = verify_job(
            make_job(uid="e", description="Pay a registration fee of Rs 500 to confirm your seat. Apply via UPI."),
            self.cfg,
        )
        self.assertFalse(res.eligible)
        self.assertTrue(res.flags_hard)
        self.assertIn("Scam / fee red flag", res.reject_reason)

    def test_anti_scam_boilerplate_does_not_reject(self) -> None:
        desc = (
            "We’ll also never ask you to pay a fee, send money, deposit or cash a check, or purchase "
            "work-related equipment (such as a computer). Our recruiters will never ask for your Social "
            "Security number, bank account details, passport, or payment app information while you are interviewing. "
            "You will build Python and SQL services."
        )
        job = make_job(uid="f", company="Airbnb", source="greenhouse:airbnb", description=desc)
        res = verify_job(job, self.cfg)
        self.assertTrue(res.eligible, res.flags_hard)
        self.assertEqual(res.flags_hard, [])
        self.assertEqual(res.flags_soft, [])

    def test_url_issues_reject_shorteners_and_bad_schemes(self) -> None:
        short = verify_job(make_job(uid="g", url="https://bit.ly/abc123"), self.cfg)
        self.assertFalse(short.eligible)
        self.assertTrue(any("shortener" in f for f in short.flags_hard))
        bad = verify_job(make_job(uid="h", url="ftp://example.com/job"), self.cfg)
        self.assertFalse(bad.eligible)
        raw_ip = verify_job(make_job(uid="i", url="http://192.168.1.5/apply"), self.cfg)
        self.assertFalse(raw_ip.eligible)
        self.assertTrue(any("IP address" in f for f in raw_ip.flags_hard))

    def test_excluded_company(self) -> None:
        self.cfg.preferences.excluded_companies = ["Robinhood"]
        res = verify_job(make_job(uid="j", company="Robinhood"), self.cfg)
        self.assertFalse(res.eligible)
        self.assertIn("Excluded company", res.reject_reason)

    def test_priority_company_boost(self) -> None:
        self.cfg.preferences.priority_companies = ["Unknown Startup XYZ"]
        res = verify_job(make_job(uid="k", company="Totally Unknown Startup XYZ"), self.cfg)
        self.assertGreaterEqual(res.reputation, 0.95)
        self.assertIn("Priority company", res.reputation_label)


class ScoreJobsTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.cfg = make_config(self.tmp.name)

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def _score(self, jobs: list[Job], cfg=None):
        cfg = cfg or self.cfg
        engine = SimilarityEngine(PROFILE.text, mode="off")
        return {m.job_uid: m for m in score_jobs(PROFILE, jobs, cfg, now=NOW, engine=engine)}

    def test_gates_and_location_eligibility(self) -> None:
        jobs = [
            make_job(uid="india"),
            make_job(uid="us_onsite", location="San Francisco, CA"),
            make_job(uid="us_remote", location="Remote - US", remote=True),
            make_job(uid="global_remote", location="Anywhere in the World", remote=True, source="weworkremotely", tier="curated"),
            make_job(uid="phd", title="Machine Learning Engineer, PhD Intern"),
            make_job(uid="marketing", title="Marketing Intern", description="Plan social media campaigns and event partnerships."),
            make_job(uid="scam", description="Build Python APIs. Pay a registration fee of Rs 500 via UPI to confirm your seat."),
            make_job(uid="unpaid_unknown", company="Totally Unknown Startup XYZ", description="Unpaid internship, college credit only. Python SQL."),
            make_job(uid="unpaid_google", company="Google", description="Unpaid internship; college credit only. Python SQL."),
        ]
        res = self._score(jobs)

        self.assertTrue(res["india"].eligible, res["india"].reject_reason)
        self.assertGreaterEqual(res["india"].score, 70)
        self.assertEqual(res["india"].breakdown["location_fit"], "onsite_india")

        self.assertFalse(res["us_onsite"].eligible)
        self.assertIn("outside India", res["us_onsite"].reject_reason)
        self.assertEqual(res["us_onsite"].breakdown["location_adjust"], -25.0)
        self.assertTrue(res["us_onsite"].breakdown["location_blocked"])

        self.assertFalse(res["us_remote"].eligible)
        self.assertEqual(res["us_remote"].breakdown["location_fit"], "remote_restricted")
        self.assertEqual(res["us_remote"].breakdown["location_adjust"], -20.0)

        self.assertTrue(res["global_remote"].eligible, res["global_remote"].reject_reason)
        self.assertEqual(res["global_remote"].breakdown["location_adjust"], 5.0)
        self.assertEqual(res["global_remote"].breakdown["location_fit"], "remote_global")

        self.assertFalse(res["phd"].eligible)
        self.assertIn("Graduate-only role", res["phd"].reject_reason)
        self.assertEqual(res["phd"].score, 0.0)

        self.assertFalse(res["marketing"].eligible)
        self.assertEqual(res["marketing"].reject_reason, "Not a tech internship")

        self.assertFalse(res["scam"].eligible)
        self.assertIn("Scam / fee red flag", res["scam"].reject_reason)

        self.assertFalse(res["unpaid_unknown"].eligible)
        self.assertIn("Unpaid internship", res["unpaid_unknown"].reject_reason)
        self.assertEqual(res["unpaid_unknown"].pay_status, "unpaid")

        self.assertTrue(res["unpaid_google"].eligible, res["unpaid_google"].reject_reason)
        self.assertEqual(res["unpaid_google"].pay_status, "unpaid")

    def test_allow_jobs_outside_india_keeps_roles_but_penalises(self) -> None:
        cfg = make_config(
            self.tmp.name,
            "[preferences]\nallow_jobs_outside_india = true\n[scoring]\nmin_match_score = 30.0\n",
        )
        jobs = [
            make_job(uid="us_onsite", location="San Francisco, CA"),
            make_job(uid="us_remote", location="Remote - US", remote=True),
        ]
        res = self._score(jobs, cfg)
        self.assertTrue(res["us_onsite"].eligible, res["us_onsite"].reject_reason)
        self.assertEqual(res["us_onsite"].breakdown["location_adjust"], -25.0)
        self.assertTrue(res["us_remote"].eligible, res["us_remote"].reject_reason)
        self.assertEqual(res["us_remote"].breakdown["location_adjust"], -20.0)
        # Same relevance, so the remote role's penalty (-20 vs -25, +5 boost) ranks it higher.
        self.assertGreater(res["us_remote"].score, res["us_onsite"].score)

    def test_remote_only_outside_india_policy(self) -> None:
        cfg = make_config(
            self.tmp.name,
            "[preferences]\nallow_jobs_outside_india = true\nallow_onsite_outside_india = false\n"
            "[scoring]\nmin_match_score = 30.0\n",
        )
        jobs = [
            make_job(uid="us_onsite", location="San Francisco, CA"),
            make_job(uid="us_remote", location="Remote - US", remote=True),
            make_job(uid="global_remote", location="Anywhere in the World", remote=True),
            make_job(uid="india", location="Bengaluru, India"),
        ]
        res = self._score(jobs, cfg)
        self.assertFalse(res["us_onsite"].eligible)
        self.assertTrue(res["us_onsite"].breakdown["location_blocked"])
        self.assertIn("On-site / hybrid outside India", res["us_onsite"].reject_reason)
        self.assertIn("allow_onsite_outside_india", res["us_onsite"].reject_reason)
        self.assertTrue(res["us_remote"].eligible, res["us_remote"].reject_reason)
        self.assertEqual(res["us_remote"].breakdown["location_adjust"], -20.0)
        self.assertTrue(res["global_remote"].eligible, res["global_remote"].reject_reason)
        self.assertTrue(res["india"].eligible, res["india"].reject_reason)

    def test_remote_boost_and_freshness_affect_score(self) -> None:
        fresh = (NOW - timedelta(days=2)).isoformat()
        jobs = [
            make_job(uid="india_onsite", posted_at=fresh),
            make_job(uid="global_remote", location="Anywhere in the World", remote=True, posted_at=fresh),
            make_job(uid="india_old", posted_at=(NOW - timedelta(days=90)).isoformat()),
        ]
        res = self._score(jobs)
        self.assertAlmostEqual(res["global_remote"].score - res["india_onsite"].score, 5.0, delta=0.2)
        self.assertLess(res["india_old"].score, res["india_onsite"].score)

    def test_min_score_gate_and_reasons_breakdown(self) -> None:
        cfg = make_config(self.tmp.name, "[scoring]\nmin_match_score = 99.0\n")
        res = self._score([make_job(uid="india")], cfg)
        m = res["india"]
        # eligible means "passed verification + location gates"; the score threshold
        # is applied separately when showing matches / sending alerts.
        self.assertTrue(m.eligible)
        self.assertLess(m.score, 99.0)
        self.assertIn("Below minimum match score", m.reject_reason)
        self.assertIn("skill", m.breakdown)
        self.assertIn("semantic", m.breakdown)
        self.assertEqual(m.breakdown["semantic_backend"], "tfidf")
        self.assertTrue(any("Official career board" in r for r in m.reasons))
        self.assertIn("matched_skills", m.breakdown)

    def test_graduate_only_variants(self) -> None:
        titles = ["Data Science Intern (PhD)", "AI Research Intern (Ph.D.)", "MBA Intern", "Master's Intern - Software"]
        jobs = [make_job(uid=f"g{i}", title=t) for i, t in enumerate(titles)]
        res = self._score(jobs)
        for i, t in enumerate(titles):
            self.assertFalse(res[f"g{i}"].eligible, t)
            self.assertIn("Graduate-only", res[f"g{i}"].reject_reason, t)


class EligibilityGateTests(unittest.TestCase):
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
degree_gate = "off"
flag_prior_experience = true
flag_cgpa_cutoff = true
""",
        )

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def _score(self, jobs: list[Job], cfg=None):
        cfg = cfg or self.cfg
        engine = SimilarityEngine(PROFILE.text, mode="off")
        return {m.job_uid: m for m in score_jobs(PROFILE, jobs, cfg, now=NOW, engine=engine)}

    def test_year_gate_rejects_explicit_mismatches_and_labels_fits(self) -> None:
        jobs = [
            make_job(uid="eligible", description="Open to 2nd year B.Tech students. Build Python APIs and SQL pipelines."),
            make_job(uid="unstated", description="Build backend services with Python, SQL and machine learning."),
            make_job(uid="final", description="Open to final-year students. Build Python APIs and SQL pipelines."),
            make_job(uid="batch", description="Graduating in 2028. Build Python APIs and SQL pipelines."),
            make_job(uid="third", description="Only 3rd year engineering students may apply. Python SQL."),
        ]
        res = self._score(jobs)

        self.assertTrue(res["eligible"].eligible, res["eligible"].reject_reason)
        self.assertEqual(res["eligible"].breakdown["year_fit"], "eligible")
        self.assertEqual(res["eligible"].breakdown["year_label"], "2nd year eligible")
        self.assertTrue(res["eligible"].reasons[0].startswith("2nd year eligible"))

        self.assertTrue(res["unstated"].eligible, res["unstated"].reject_reason)
        self.assertEqual(res["unstated"].breakdown["year_fit"], "unstated")
        self.assertEqual(res["unstated"].breakdown["year_label"], "Year not stated — verify")
        self.assertIn("Year not stated", res["unstated"].reasons[0])

        for uid, category in (("final", "final_year"), ("batch", "graduation_year"), ("third", "other_year")):
            m = res[uid]
            self.assertFalse(m.eligible, uid)
            self.assertIn("Year mismatch", m.reject_reason, uid)
            self.assertEqual(m.score, 0.0, uid)
            self.assertEqual(m.breakdown["gate"], "year_of_study", uid)
            self.assertEqual(m.breakdown["year_category"], category, uid)
            self.assertTrue(m.breakdown["year_evidence"], uid)

    def test_recent_grad_roles_are_kept_with_caveat_not_rejected(self) -> None:
        jobs = [
            make_job(uid="recent", description="Open to recent graduates (2025 or 2026 batch). Build Python APIs."),
            make_job(uid="batch2526", description="2025 or 2026 graduates only. Build Python APIs and SQL."),
            make_job(uid="batch2027", description="2027 graduates only. Build Python APIs and SQL."),
        ]
        res = self._score(jobs)
        for uid in ("recent", "batch2526"):
            m = res[uid]
            self.assertTrue(m.eligible, uid)
            self.assertEqual(m.breakdown["year_fit"], "mismatch", uid)
            self.assertEqual(m.breakdown["year_category"], "recent_grad", uid)
            self.assertEqual(m.breakdown["year_label"], "Recent-grad role — verify", uid)
            self.assertTrue(any("Recent-grad role" in c for c in m.breakdown["eligibility_caveats"]), uid)
        self.assertFalse(res["batch2027"].eligible)
        self.assertEqual(res["batch2027"].breakdown["gate"], "year_of_study")

    def test_warn_mode_keeps_mismatch_with_caveat(self) -> None:
        cfg = make_config(
            self.tmp.name,
            "[eligibility]\nyear_of_study = 2\ngraduation_year = 2029\nyear_gate = \"warn\"\n",
        )
        res = self._score(
            [make_job(uid="final", description="Open to final-year students. Build Python APIs.")],
            cfg,
        )
        m = res["final"]
        self.assertTrue(m.eligible)
        self.assertEqual(m.breakdown["year_fit"], "mismatch")
        self.assertEqual(m.breakdown["year_label"], "Year mismatch — verify")
        self.assertTrue(any("Year mismatch" in c for c in m.breakdown["eligibility_caveats"]))

    def test_degree_gate_rejects_unrelated_required_degree(self) -> None:
        cfg = make_config(
            self.tmp.name,
            "[eligibility]\nyear_of_study = 2\ngraduation_year = 2029\ndegree_gate = \"related\"\n",
        )
        jobs = [
            make_job(uid="cs", description="Pursuing a bachelor's degree in Computer Science. Build Python services."),
            make_job(uid="law", title="Legal Intern", description="Currently pursuing a degree in law. Draft contracts."),
            make_job(uid="ops", title="Operations Intern", description="Pursuing a degree in business administration. Build Python SQL dashboards."),
        ]
        res = self._score(jobs, cfg)
        self.assertTrue(res["cs"].eligible, res["cs"].reject_reason)
        self.assertFalse(res["law"].eligible)
        self.assertEqual(res["law"].breakdown["gate"], "degree")
        self.assertFalse(res["ops"].eligible)
        self.assertIn("Degree mismatch", res["ops"].reject_reason)

    def test_prior_experience_and_cgpa_are_label_only(self) -> None:
        jobs = [
            make_job(uid="caveats", description="Build Python SQL pipelines. Prior internship experience is required. Minimum CGPA of 7.5."),
            make_job(uid="clean", description="Build Python SQL pipelines. No prior experience required."),
        ]
        res = self._score(jobs)
        m = res["caveats"]
        self.assertTrue(m.eligible, m.reject_reason)
        self.assertTrue(m.breakdown["prior_experience_flag"])
        self.assertTrue(m.breakdown["cgpa_cutoff_flag"])
        self.assertTrue(m.breakdown["prior_experience_evidence"])
        self.assertIn("7.5", m.breakdown["cgpa_cutoff_evidence"])
        caveats = " ".join(m.breakdown["eligibility_caveats"])
        self.assertIn("Prior internship/experience requested", caveats)
        self.assertIn("CGPA cut-off mentioned", caveats)
        self.assertEqual(len(m.breakdown["eligibility_caveats"]), 2)
        self.assertFalse(res["clean"].breakdown["prior_experience_flag"])
        self.assertFalse(res["clean"].breakdown["cgpa_cutoff_flag"])


class ScamClauseTests(unittest.TestCase):
    def test_dismantled_boilerplate_but_real_request_kept(self) -> None:
        text = (
            "We never ask candidates to pay a fee or share bank details. "
            "However, a refundable security deposit of Rs 2,000 is required before onboarding. "
            "Contact HR on WhatsApp for the UPI ID."
        )
        labels = [label for label, hard in find_scam_flags(text) if hard]
        self.assertTrue(any("fee" in label.lower() or "deposit" in label.lower() for label in labels), labels)
        self.assertTrue(any("UPI" in label for label in labels), labels)
        self.assertTrue(any("WhatsApp" in label for label in labels), labels)


if __name__ == "__main__":
    unittest.main()
