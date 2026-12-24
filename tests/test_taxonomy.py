"""Tests for taxonomy: skills, role gates, scam/pay detection."""
from __future__ import annotations

import unittest

from internship_agent.taxonomy import (
    detect_pay,
    find_scam_flags,
    find_skills,
    is_graduate_only_title,
    is_internship_title,
    is_tech_role,
    lookup_reputation,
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
