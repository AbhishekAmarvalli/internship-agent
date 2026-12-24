"""Unit tests for text helpers (stdlib unittest, no network)."""
from __future__ import annotations

import unittest
from datetime import datetime, timezone

from internship_agent.textutil import (
    alias_regex,
    clean_text,
    days_since,
    detect_remote,
    extract_salary,
    html_to_text,
    job_uid,
    norm_company,
    norm_title,
    one_line,
    parse_datetime_any,
)


class TextTests(unittest.TestCase):
    def test_html_to_text_escaped_and_breaks(self) -> None:
        raw = "&lt;p&gt;Hello &lt;b&gt;world&lt;/b&gt;&lt;/p&gt;&lt;ul&gt;&lt;li&gt;One&lt;/li&gt;&lt;li&gt;Two&lt;/li&gt;&lt;/ul&gt;"
        text = html_to_text(raw)
        self.assertIn("Hello world", text)
        self.assertIn("One", text)
        self.assertIn("Two", text)

    def test_html_to_text_strips_scripts(self) -> None:
        text = html_to_text("<p>Visible</p><script>alert('x')</script><style>p{}</style>")
        self.assertEqual(text, "Visible")

    def test_clean_and_one_line(self) -> None:
        self.assertEqual(one_line(" a \n\t b  "), "a b")
        self.assertEqual(clean_text("a\r\n\r\n\r\nb"), "a\n\nb")

    def test_normalisation(self) -> None:
        self.assertEqual(norm_company("Acme Technologies, Inc."), "acme")
        self.assertEqual(norm_company("Scale AI"), "scale ai")
        self.assertEqual(norm_title("Software Engineer Intern (Summer 2027)"), "software engineer intern summer 2027")

    def test_job_uid_stable(self) -> None:
        a = job_uid("Stripe", "Software Engineer Intern", "Remote")
        b = job_uid("Stripe Inc.", "software engineer intern!", "remote")
        c = job_uid("Stripe", "Software Engineer Intern", "London")
        self.assertEqual(a, b)
        self.assertNotEqual(a, c)

    def test_parse_dates(self) -> None:
        for value in (
            "2026-12-24T07:00:00Z",
            "2026-12-24T07:00:00+00:00",
            "Thu, 24 Dec 2026 07:00:00 GMT",
            "December 24, 2026",
            "24 Dec 2026",
            "2026/12/24",
        ):
            dt = parse_datetime_any(value)
            self.assertIsNotNone(dt, value)
            self.assertEqual((dt.year, dt.month, dt.day), (2026, 12, 24), value)
        # epoch seconds and milliseconds
        self.assertEqual(parse_datetime_any(1700000000).year, 2023)
        self.assertEqual(parse_datetime_any(1700000000000).year, 2023)
        self.assertIsNone(parse_datetime_any("not a date"))

    def test_days_since(self) -> None:
        now = datetime(2026, 12, 24, tzinfo=timezone.utc)
        self.assertAlmostEqual(days_since(datetime(2026, 12, 14, tzinfo=timezone.utc), now), 10.0, places=3)
        self.assertEqual(days_since(None, now), None)

    def test_alias_regex_c_does_not_match_cpp(self) -> None:
        c_pat = alias_regex("c")
        self.assertTrue(c_pat.search("experience with C and Linux"))
        self.assertTrue(c_pat.search("C/C++"))
        self.assertFalse(c_pat.search("C++ and C#"))
        self.assertFalse(c_pat.search("candidate"))
        self.assertTrue(alias_regex("c++").search("C++17"))
        self.assertTrue(alias_regex("node.js").search("Node.js"))
        self.assertFalse(alias_regex("rag").search("storage"))

    def test_extract_salary(self) -> None:
        self.assertEqual(extract_salary("$50/hr"), "$50/hr")
        self.assertIn("50,000", extract_salary("", "Stipend: Rs 50,000 per month"))
        self.assertEqual(extract_salary("", "No pay information here"), "")


class RemoteDetectionTests(unittest.TestCase):
    def test_remote_location_wins(self) -> None:
        self.assertTrue(detect_remote("Software Intern", "Remote - India", "", None))
        self.assertTrue(detect_remote("Software Intern", "Anywhere in the World", "", None))
        self.assertTrue(detect_remote("Remote Software Intern", "Bengaluru", "", None))

    def test_hybrid_location_is_not_remote(self) -> None:
        self.assertFalse(detect_remote("Software Intern", "Hybrid - New York, NY", "", True))
        self.assertFalse(detect_remote("Software Intern", "In-Office", "Remote-first company!", None))

    def test_explicit_description_only(self) -> None:
        self.assertTrue(detect_remote("SWE Intern", "San Francisco, CA", "This position is remote and not eligible for relocation.", None))
        self.assertTrue(detect_remote("SWE Intern", "Austin, TX", "The role will be fully remote within the US.", None))
        self.assertFalse(detect_remote("SWE Intern", "San Francisco, CA", "Coinbase is a remote-first, but not remote-only company.", None))
        self.assertFalse(detect_remote("SWE Intern", "San Francisco, CA", "You can go remote after one year.", None))
        self.assertFalse(detect_remote("SWE Intern", "London, UK", "This is not a remote internship opportunity.", None))

    def test_flag_and_negative_description(self) -> None:
        self.assertTrue(detect_remote("SWE Intern", "Bengaluru, IND", "", True))
        self.assertFalse(detect_remote("SWE Intern", "Bengaluru, IND", "We are a remote-first company.", None))


if __name__ == "__main__":
    unittest.main()
