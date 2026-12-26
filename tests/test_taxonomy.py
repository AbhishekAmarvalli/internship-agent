"""Tests for taxonomy: skills, role gates, scam/pay detection."""
from __future__ import annotations

import unittest

from internship_agent.taxonomy import (
    assess_degree_fit,
    assess_year_eligibility,
    detect_cgpa_cutoff,
    detect_pay,
    detect_prior_experience,
    find_scam_flags,
    find_skills,
    is_graduate_only_title,
    is_internship_title,
    is_tech_role,
    lookup_reputation,
    year_gate_label,
    year_label,
)


def skill_names(text: str) -> list[str]:
    return [s.name for s, _ in find_skills(text)]


class SkillTests(unittest.TestCase):
    def test_core_skills_detected(self) -> None:
        names = skill_names("Built ML pipelines in Python with pandas, NumPy and MySQL. Used Git and Java.")
        for expected in ("Python", "Pandas", "NumPy", "SQL", "Git", "Java", "Machine Learning"):
            self.assertIn(expected, names, expected)

    def test_c_does_not_false_positive(self) -> None:
        names = skill_names("We are looking for candidates with excellent communication skills.")
        self.assertNotIn("C", names)
        self.assertIn("C", skill_names("Strong C and C++ skills"))

    def test_llm_and_agents(self) -> None:
        self.assertIn("LLM & Agents", skill_names("Experience with RAG, LangChain and LLM agents"))
        self.assertNotIn("LLM & Agents", skill_names("Manage storage and average metrics"))

    def test_reputation_lookup(self) -> None:
        self.assertEqual(lookup_reputation("Google LLC")[0], "Google")
        self.assertEqual(lookup_reputation("Stripe")[1], 0.9)
        self.assertEqual(lookup_reputation("Google")[1], 1.0)
        self.assertEqual(lookup_reputation("Scale AI")[0], "Scale AI")
        self.assertGreaterEqual(lookup_reputation("OpenAI")[1], 0.8)
        self.assertIsNone(lookup_reputation("Totally Unknown Startup XYZ"))
        self.assertEqual(lookup_reputation("Zoho Corporation")[0], "Zoho")


class RoleGateTests(unittest.TestCase):
    def test_internship_titles(self) -> None:
        for title in (
            "Software Engineer Intern",
            "Data Science Internship",
            "Working Student - Query Engine",
            "Werkstudent:in KI-Entwicklung",
            "Praktikant Transformation Consulting",
            "Co-op Software Developer",
            "Summer Analyst",
            "Apprentice Software Engineer",
        ):
            self.assertTrue(is_internship_title(title), title)
        for title in ("Software Engineer", "Senior Data Scientist", "Internal Audit Manager"):
            self.assertFalse(is_internship_title(title), title)

    def test_graduate_only_titles(self) -> None:
        for title in ("Machine Learning Engineer, PhD Intern", "Data Science Intern (PhD)", "MBA Intern", "Master's Intern", "AI Research Intern (Ph.D.)"):
            self.assertTrue(is_graduate_only_title(title), title)
        for title in ("Software Engineer Intern", "Master Data Intern", "Data Science Intern"):
            self.assertFalse(is_graduate_only_title(title), title)

    def test_tech_role_gate(self) -> None:
        self.assertEqual(is_tech_role("Software Engineer Intern"), (True, True))
        self.assertEqual(is_tech_role("Data Science Intern"), (True, True))
        self.assertEqual(is_tech_role("Machine Learning Intern"), (True, True))
        self.assertEqual(is_tech_role("Marketing Intern", "Python SQL"), (False, False))
        self.assertEqual(is_tech_role("Legal Intern"), (False, False))
        tech, strong = is_tech_role("Research Intern", "Build machine learning models in Python and SQL")
        self.assertTrue(tech)
        self.assertFalse(strong)
        self.assertEqual(is_tech_role("Research Intern", "Organize files and schedule meetings"), (False, False))


class YearEligibilityTests(unittest.TestCase):
    def _fit(self, title: str = "Software Engineer Intern", desc: str = ""):
        return assess_year_eligibility(
            title, desc, year_of_study=2, graduation_year=2029
        )

    def test_labels(self) -> None:
        self.assertEqual(year_label(2), "2nd year")
        self.assertEqual(year_gate_label(2), "2nd year eligible")
        self.assertEqual(year_label(0), "")

    def test_explicit_second_year_and_all_years_are_eligible(self) -> None:
        self.assertEqual(self._fit(desc="Open to 2nd year B.Tech students.").status, "eligible")
        self.assertEqual(self._fit(desc="Open to 2nd year B.Tech students.").category, "explicit")
        fit = self._fit(desc="This internship is open to students of all years.")
        self.assertEqual(fit.status, "eligible")
        self.assertEqual(fit.category, "all_years")
        self.assertEqual(self._fit(desc="Graduating class of 2029 are encouraged to apply.").status, "eligible")

    def test_unstated_year_stays_visible(self) -> None:
        fit = self._fit(desc="Build Python APIs and data pipelines with our platform team.")
        self.assertEqual(fit.status, "unstated")
        self.assertEqual(fit.reason, "")

    def test_rejects_other_graduation_batch(self) -> None:
        for desc in (
            "Currently pursuing a bachelor's degree with graduation between December 2027 - December 2028.",
            "Expected to graduate in 2027 with a degree in computer science.",
            "Class of 2028 graduates are preferred.",
        ):
            fit = self._fit(desc=desc)
            self.assertEqual(fit.status, "mismatch", desc)
            self.assertEqual(fit.category, "graduation_year", desc)
            self.assertIn("2029", fit.reason, desc)

    def test_rejects_final_prefinal_and_other_year_only(self) -> None:
        final = self._fit(desc="Open to final-year and pre-final-year students.")
        self.assertEqual(final.status, "mismatch")
        self.assertEqual(final.category, "final_year")
        third = self._fit(desc="Eligible candidates: 3rd year B.Tech students.")
        self.assertEqual(third.status, "mismatch")
        self.assertEqual(third.category, "other_year")

    def test_preferences_and_projects_do_not_trigger_rejection(self) -> None:
        self.assertEqual(self._fit(desc="Final-year project experience is a plus.").status, "unstated")
        self.assertEqual(self._fit(desc="Final-year students preferred.").status, "unstated")

    def test_mixed_year_list_including_second_year_is_eligible(self) -> None:
        fit = self._fit(desc="We welcome 2nd and 3rd year B.Tech students.")
        self.assertEqual(fit.status, "eligible")
        fit = self._fit(desc="Open to 2nd year students and final year students.")
        self.assertEqual(fit.status, "eligible")
        self.assertEqual(fit.category, "explicit")

    def test_open_ended_graduation_windows_are_eligible(self) -> None:
        for desc in (
            "Expected graduation date after July 2027.",
            "Currently pursuing a BS in CS, graduating December 2027 or later.",
            "Open to students graduating from 2028 onwards.",
            "Open to students graduating between 2028 and 2030.",
        ):
            fit = self._fit(desc=desc)
            self.assertEqual(fit.status, "eligible", desc)
            self.assertEqual(fit.category, "graduation_year", desc)

    def test_open_ended_window_that_excludes_2029_is_rejected(self) -> None:
        for desc in (
            "Must be graduating after 2029.",
            "Open to students graduating from 2030 onward.",
        ):
            fit = self._fit(desc=desc)
            self.assertEqual(fit.status, "mismatch", desc)
            self.assertEqual(fit.category, "graduation_year", desc)

    def test_preferred_graduation_year_is_not_a_hard_mismatch(self) -> None:
        fit = self._fit(desc="Preferred graduation year: 2028. Strong Python skills.")
        self.assertEqual(fit.status, "unstated")
        fit = self._fit(desc="Graduating in 2028 is preferred, but all graduation years are welcome.")
        self.assertEqual(fit.status, "eligible")

    def test_final_year_restriction_beats_graduation_year(self) -> None:
        fit = self._fit(desc="Open to final-year students graduating in 2029.")
        self.assertEqual(fit.status, "mismatch")
        self.assertEqual(fit.category, "final_year")

    def test_recent_grad_and_2025_2026_batch_only_are_caveat_category(self) -> None:
        for desc in (
            "We are hiring recent graduates for our engineering program.",
            "Open to 2025 or 2026 graduates only. Build Python services.",
            "Recent grads (class of 2025/2026) are welcome to apply.",
        ):
            fit = self._fit(desc=desc)
            self.assertEqual(fit.status, "mismatch", desc)
            self.assertEqual(fit.category, "recent_grad", desc)
            self.assertIn("recent", fit.reason.casefold())

    def test_2027_batch_only_is_still_a_hard_graduation_mismatch(self) -> None:
        fit = self._fit(desc="Open to 2027 graduates only. Build Python services.")
        self.assertEqual(fit.status, "mismatch")
        self.assertEqual(fit.category, "graduation_year")

    def test_graduate_only_description_rejected(self) -> None:
        fit = self._fit(desc="Currently pursuing a Master's degree in Computer Science.")
        self.assertEqual(fit.status, "mismatch")
        self.assertEqual(fit.category, "graduate_only")

    def test_high_school_only_roles_are_rejected(self) -> None:
        fit = self._fit(desc="This role is intended for current high school students graduating in 2027 or later.")
        self.assertEqual(fit.status, "mismatch")
        self.assertEqual(fit.category, "high_school")
        fit = self._fit(title="High School Internship, Software Engineering", desc="Build Python tools.")
        self.assertEqual(fit.status, "mismatch")
        self.assertEqual(fit.category, "high_school")


class DegreeAndCaveatTests(unittest.TestCase):
    def test_degree_gate_allows_cs_it_and_open_fields(self) -> None:
        for desc in (
            "Pursuing a bachelor's degree in Computer Science or a related field.",
            "B.Tech in Electronics and Communication Engineering.",
            "Currently enrolled in a degree in any discipline.",
            "Bachelor's degree in business preferred.",
        ):
            self.assertTrue(assess_degree_fit("Software Engineer Intern", desc).ok, desc)

    def test_degree_gate_rejects_unrelated_required_degrees(self) -> None:
        for desc in (
            "Currently pursuing a degree in law (LLB) with strong research skills.",
            "Pursuing a bachelor's degree in marketing, communications, or a related field.",
            "Currently pursuing a bachelor's degree in accounting.",
            "Must be pursuing a degree in mechanical engineering.",
        ):
            fit = assess_degree_fit("Intern", desc)
            self.assertFalse(fit.ok, desc)
            self.assertTrue(fit.reason, desc)
            self.assertTrue(fit.evidence, desc)

    def test_prior_experience_detection(self) -> None:
        self.assertEqual(detect_prior_experience("No prior experience required."), "")
        self.assertEqual(detect_prior_experience("Freshers welcome; no experience needed."), "")
        self.assertTrue(detect_prior_experience("Prior internship experience is required."))
        self.assertTrue(detect_prior_experience("Must have 2+ years of professional experience."))
        self.assertTrue(detect_prior_experience("Prior professional experience is not required.") == "")

    def test_cgpa_cutoff_detection_is_label_only(self) -> None:
        self.assertIn("7.5", detect_cgpa_cutoff("Minimum CGPA of 7.5 required."))
        self.assertIn("3.5+", detect_cgpa_cutoff("3.5+ GPA preferred."))
        self.assertEqual(detect_cgpa_cutoff("Strong Python and SQL skills."), "")


class ScamAndPayTests(unittest.TestCase):
    def test_real_scam_flags(self) -> None:
        text = (
            "Pay a registration fee of Rs 500 via UPI. Contact us on WhatsApp. "
            "100% guaranteed placement, earn Rs 5000 per day!"
        )
        flags = find_scam_flags(text)
        labels = [label for label, hard in flags if hard]
        self.assertGreaterEqual(len(labels), 4)

    def test_anti_scam_boilerplate_is_not_flagged(self) -> None:
        text = (
            "Our recruiters will never ask for your Social Security number, bank account details, "
            "passport, or payment app information while you are interviewing. "
            "We’ll also never ask you to pay a fee, send money, deposit or cash a check, or "
            "purchase work-related equipment."
        )
        self.assertEqual(find_scam_flags(text), [])

    def test_negated_clause_then_real_request(self) -> None:
        text = "We never ask for a registration fee, but a refundable security deposit is required. Pay via UPI."
        labels = [label for label, hard in find_scam_flags(text) if hard]
        self.assertTrue(any("fee" in label.lower() for label in labels), labels)
        self.assertTrue(any("UPI" in label for label in labels), labels)

    def test_soft_flags(self) -> None:
        flags = find_scam_flags("Send your Aadhaar card and PAN card to hr.intern@gmail.com")
        soft = [label for label, hard in flags if not hard]
        self.assertTrue(any("Aadhaar" in s for s in soft))
        self.assertTrue(any("free email" in s for s in soft))
        self.assertFalse(any(hard for _, hard in flags))

    def test_detect_pay(self) -> None:
        self.assertEqual(detect_pay("", "This is an unpaid internship; college credit only.")[0], "unpaid")
        self.assertEqual(detect_pay("$45/hour", "Great role")[0], "paid")
        self.assertEqual(detect_pay("", "Stipend: Rs 40,000 per month")[0], "paid")
        self.assertEqual(detect_pay("", "Join our team and learn new things.")[0], "unknown")
        # An explicit unpaid line is not overridden by a generic salary word.
        self.assertEqual(detect_pay("", "Unpaid volunteer intern. No stipend.")[0], "unpaid")


if __name__ == "__main__":
    unittest.main()
