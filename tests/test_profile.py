"""Tests for profile ingestion (LinkedIn export parsing + GitHub + builder)."""
from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from internship_agent.http import HttpError
from internship_agent.profile import linkedin
from internship_agent.profile.builder import build_profile, load_or_build_profile, load_profile
from internship_agent.profile.github import parse_github
from internship_agent.profile.linkedin import (
    find_inbox_file,
    load_linkedin_state,
    parse_linkedin_text,
)

from tests.helpers import make_config

FIXTURE = Path(__file__).parent / "fixtures" / "linkedin_profile.txt"


class LinkedInParsingTests(unittest.TestCase):
    def test_parse_fixture_text(self) -> None:
        fields = parse_linkedin_text(FIXTURE.read_text(encoding="utf-8"))
        self.assertEqual(fields["name"], "Abhishek Amarvalli")
        self.assertEqual(fields["headline"], "B.Tech CSE Student | ML & Backend Enthusiast")
        self.assertEqual(fields["location"], "Bengaluru, India")
        for sk in ("Python", "SQL", "MySQL", "Pandas", "Machine Learning", "Git", "Java"):
            self.assertIn(sk, fields["skills"])
        self.assertTrue(any("Software Engineering Intern" in e for e in fields["experience"]))
        self.assertTrue(any("B.Tech" in e for e in fields["education"]))
        self.assertTrue(any("Internship Agent" in p for p in fields["projects"]))
        self.assertIn("machine learning", fields["summary"].lower())
        self.assertIn("second-year", fields["raw_text"].lower())

    def test_parse_inline_headings_and_bullets(self) -> None:
        text = (
            "Jane Doe\nML Engineer\nRemote\n\n"
            "Skills: Python, C++, Machine Learning\n\n"
            "Experience\n• Intern — Acme (2026)\n• Built APIs\n"
        )
        fields = parse_linkedin_text(text)
        self.assertEqual(fields["name"], "Jane Doe")
        self.assertEqual(fields["location"], "Remote")
        self.assertEqual(fields["skills"], ["Python", "C++", "Machine Learning"])
        self.assertEqual(fields["experience"], ["Intern — Acme (2026)", "Built APIs"])

    def test_json_export_normalisation(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "linkedin_profile.json"
            p.write_text(
                '{"name":"Jane Doe","headline":"Data Intern","location":"India",'
                '"about":"Loves pandas","skills":"Python, SQL, Pandas",'
                '"experience":["Intern — Acme"],"education":["B.Tech CSE"],'
                '"projects":["Agent — screens jobs"]}',
                encoding="utf-8",
            )
            fields, method = linkedin.extract_file(p)
        self.assertEqual(method, "json")
        self.assertEqual(fields["name"], "Jane Doe")
        self.assertEqual(fields["skills"], ["Python", "SQL", "Pandas"])
        self.assertEqual(fields["summary"], "Loves pandas")
        self.assertEqual(fields["experience"], ["Intern — Acme"])
        self.assertEqual(fields["education"], ["B.Tech CSE"])
        self.assertEqual(fields["projects"], ["Agent — screens jobs"])

    def test_find_inbox_file_ignores_readme_and_picks_newest(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            inbox = Path(tmp)
            (inbox / "README.md").write_text("docs", encoding="utf-8")
            self.assertIsNone(find_inbox_file(inbox))
            old = inbox / "linkedin_profile.pdf"
            old.write_bytes(b"%PDF-1.4")
            new = inbox / "linkedin_export.txt"
            new.write_text("Jane Doe\nIndia\n", encoding="utf-8")
            notes = inbox / "notes.txt"
            notes.write_text("random", encoding="utf-8")
            os.utime(old, (1_700_000_000, 1_700_000_000))
            os.utime(new, (1_700_000_100, 1_700_000_100))
            os.utime(notes, (1_800_000_000, 1_800_000_000))
            self.assertEqual(find_inbox_file(inbox), new)
            new.unlink()
            resume = inbox / "resume_2026.md"
            resume.write_text("Resume", encoding="utf-8")
            self.assertEqual(find_inbox_file(inbox), resume)


class LinkedInFeedTests(unittest.TestCase):
    def test_inbox_state_and_cache(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            raw_dir = Path(tmp) / "raw"
            inbox = Path(tmp) / "inbox"
            inbox.mkdir()
            (inbox / "linkedin_profile.txt").write_text(FIXTURE.read_text(encoding="utf-8"), encoding="utf-8")
            state = load_linkedin_state(raw_dir, inbox, "https://www.linkedin.com/in/test/", allow_fetch=False)
            self.assertEqual(state["source"], "inbox")
            self.assertEqual(state["status"], "ok")
            self.assertEqual(state["method"], "text")
            self.assertEqual(state["fields"]["name"], "Abhishek Amarvalli")
            self.assertEqual(state.get("public", {}).get("status", "skipped"), "skipped")
            self.assertTrue((raw_dir / "linkedin.json").exists())
            again = load_linkedin_state(raw_dir, inbox, "", allow_fetch=False)
            self.assertEqual(again["source"], "inbox")
            self.assertEqual(again["fields"]["name"], "Abhishek Amarvalli")

    def test_missing_without_inbox_or_cache(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            state = load_linkedin_state(Path(tmp) / "raw", Path(tmp) / "empty", "", allow_fetch=False)
        self.assertEqual(state["status"], "missing")
        self.assertEqual(state["source"], "none")
        self.assertEqual(state["fields"], {})

    def test_public_profile_blocked_http_999(self) -> None:
        err = HttpError("HTTP 999 for url", status=999, url="https://www.linkedin.com/in/x/")
        with patch.object(linkedin, "fetch_bytes", side_effect=err):
            res = linkedin.fetch_public_profile("https://www.linkedin.com/in/x/", timeout=1)
        self.assertEqual(res["status"], "blocked")
        self.assertEqual(res["http_status"], 999)

    def test_public_profile_json_ld(self) -> None:
        page = (
            '<html><head><script type="application/ld+json">'
            '{"@type":"Person","name":"Jane Doe","jobTitle":"ML Intern",'
            '"description":"B.Tech student building Python ML projects","knowsAbout":["Python","SQL"]}'
            "</script></head><body></body></html>"
        ).encode("utf-8")
        with patch.object(linkedin, "fetch_bytes", return_value=page):
            res = linkedin.fetch_public_profile("https://www.linkedin.com/in/jane/", timeout=1)
        self.assertEqual(res["status"], "ok")
        self.assertEqual(res["fields"]["name"], "Jane Doe")
        self.assertEqual(res["fields"]["headline"], "ML Intern")
        self.assertEqual(res["fields"]["skills"], ["Python", "SQL"])
        self.assertIn("Python ML projects", res["fields"]["summary"])


class GitHubParsingTests(unittest.TestCase):
    RAW = {
        "user": {
            "login": "testuser",
            "name": "Test User",
            "bio": "CS student building ML tools",
            "location": "India",
            "blog": "https://example.dev",
            "html_url": "https://github.com/testuser",
        },
        "repos": [
            {
                "name": "ml-agent", "description": "Internship matcher in Python", "language": "Python",
                "topics": ["machine-learning", "sql"], "html_url": "https://github.com/testuser/ml-agent",
                "homepage": "", "stargazers_count": 5, "fork": False, "pushed_at": "2026-12-01T00:00:00Z",
            },
            {
                "name": "splitwise-clone", "description": "Android app", "language": "Kotlin",
                "topics": ["android"], "html_url": "https://github.com/testuser/splitwise-clone",
                "homepage": "", "stargazers_count": 2, "fork": False, "pushed_at": "2026-11-01T00:00:00Z",
            },
            {"name": "forked", "language": "Java", "fork": True, "stargazers_count": 99, "description": "fork"},
            {"name": "testuser", "language": "Markdown", "fork": False, "description": "profile repo"},
        ],
        "profile_readme": "# Hi, I build AI agents with Python and FastAPI",
    }

    def test_parse_github_builds_projects_languages_links(self) -> None:
        gh = parse_github(self.RAW, "testuser")
        self.assertEqual(gh["name"], "Test User")
        self.assertEqual(gh["headline"], "CS student building ML tools")
        self.assertEqual([p["name"] for p in gh["projects"]], ["ml-agent", "splitwise-clone"])
        self.assertEqual(gh["languages"], {"Python": 1, "Kotlin": 1})
        self.assertEqual(gh["links"]["github"], "https://github.com/testuser")
        self.assertEqual(gh["links"]["website"], "https://example.dev")
        self.assertIn("Internship matcher in Python", gh["blob"])
        self.assertIn("FastAPI", gh["blob"])

    def test_parse_github_handles_missing_data(self) -> None:
        gh = parse_github(None, "testuser")
        self.assertEqual(gh["projects"], [])
        self.assertEqual(gh["name"], "testuser")
        self.assertEqual(gh["links"]["github"], "https://github.com/testuser")


class BuilderTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.cfg = make_config(
            self.tmp.name,
            '[profile]\ngithub_username = "testuser"\nlinkedin_url = "https://www.linkedin.com/in/testuser/"\n'
            'inbox_dir = "data/inbox"\n',
        )
        self.cfg.inbox_dir.mkdir(parents=True, exist_ok=True)
        (self.cfg.inbox_dir / "linkedin_profile.txt").write_text(
            FIXTURE.read_text(encoding="utf-8"), encoding="utf-8"
        )

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_build_profile_merges_github_and_linkedin(self) -> None:
        with patch("internship_agent.profile.builder.fetch_github", return_value=GitHubParsingTests.RAW) as mocked:
            profile = build_profile(self.cfg, refresh_github=True, refresh_linkedin=True, allow_public_scrape=False)
        self.assertEqual(mocked.call_count, 1)
        # LinkedIn export takes precedence for identity fields.
        self.assertEqual(profile.name, "Abhishek Amarvalli")
        self.assertIn("B.Tech CSE Student", profile.headline)
        self.assertEqual(profile.location, "Bengaluru, India")
        # Skills merged from LinkedIn text, GitHub repo topics and README.
        for sk in ("Python", "SQL", "Pandas", "Machine Learning", "Kotlin"):
            self.assertIn(sk, profile.skills, sk)
        self.assertEqual(profile.languages.get("Python"), 1)
        self.assertEqual(profile.languages.get("Kotlin"), 1)
        self.assertEqual(len(profile.projects), 2)
        self.assertTrue(any("Software Engineering Intern" in e for e in profile.experience))
        self.assertEqual(profile.sources["github"]["status"], "fetched")
        self.assertEqual(profile.sources["linkedin"]["status"], "ok")
        self.assertEqual(profile.sources["linkedin"]["source"], "inbox")
        self.assertEqual(profile.sources["linkedin"]["source_file"], "linkedin_profile.txt")
        self.assertEqual(profile.links.get("linkedin"), "https://www.linkedin.com/in/testuser/")
        self.assertIn("Python", profile.text)
        # Saved to disk and reloadable.
        self.assertTrue(self.cfg.profile_path.exists())
        loaded = load_profile(self.cfg)
        self.assertIsNotNone(loaded)
        self.assertEqual(loaded.name, profile.name)
        self.assertEqual(loaded.skills, profile.skills)

    def test_build_profile_reuses_linkedin_cache_without_inbox(self) -> None:
        with patch("internship_agent.profile.builder.fetch_github", return_value=GitHubParsingTests.RAW):
            first = build_profile(self.cfg, refresh_github=True, refresh_linkedin=True, allow_public_scrape=False)
        self.assertEqual(first.sources["linkedin"]["status"], "ok")

        # Simulate a clean CI checkout: inbox export and raw caches are absent,
        # only the committed data/profile.json remains.
        for p in self.cfg.inbox_dir.glob("linkedin_profile.*"):
            p.unlink()
        raw_linkedin = self.cfg.raw_dir / "linkedin.json"
        if raw_linkedin.exists():
            raw_linkedin.unlink()
        with patch("internship_agent.profile.builder.fetch_github", return_value=GitHubParsingTests.RAW):
            second = build_profile(self.cfg, refresh_github=True, refresh_linkedin=True, allow_public_scrape=False)
        self.assertEqual(second.name, "Abhishek Amarvalli")
        self.assertEqual(second.headline, first.headline)
        self.assertEqual(second.location, first.location)
        self.assertEqual(second.experience, first.experience)
        self.assertEqual(second.education, first.education)
        self.assertEqual(second.skills, first.skills)
        self.assertEqual(second.sources["linkedin"]["status"], "cached")
        self.assertEqual(second.sources["linkedin"]["source"], "profile.json")
        self.assertEqual(second.sources["linkedin"]["source_file"], "linkedin_profile.txt")

        # A further refresh keeps reusing the cached LinkedIn data.
        with patch("internship_agent.profile.builder.fetch_github", return_value=GitHubParsingTests.RAW):
            third = build_profile(self.cfg, refresh_github=True, refresh_linkedin=True, allow_public_scrape=False)
        self.assertEqual(third.name, "Abhishek Amarvalli")
        self.assertEqual(third.skills, first.skills)
        self.assertEqual(third.sources["linkedin"]["status"], "cached")

    def test_build_profile_survives_github_failure(self) -> None:
        with patch("internship_agent.profile.builder.fetch_github", side_effect=RuntimeError("offline")):
            profile = build_profile(self.cfg, refresh_github=True, refresh_linkedin=True, allow_public_scrape=False)
        self.assertEqual(profile.sources["github"]["status"], "error")
        self.assertEqual(profile.sources["linkedin"]["source"], "inbox")
        self.assertIn("Python", profile.skills)  # still from LinkedIn text
        self.assertEqual(profile.projects, [])

    def test_load_or_build_uses_cache_without_network(self) -> None:
        with patch("internship_agent.profile.builder.fetch_github", return_value=GitHubParsingTests.RAW):
            first = build_profile(self.cfg, refresh_github=True, refresh_linkedin=True, allow_public_scrape=False)
        with patch("internship_agent.profile.builder.fetch_github", side_effect=AssertionError("should not fetch")):
            cached = load_or_build_profile(self.cfg, refresh=False)
        self.assertEqual(cached.name, first.name)
        self.assertEqual(cached.skills, first.skills)

    def test_load_profile_missing_returns_none(self) -> None:
        self.assertIsNone(load_profile(self.cfg))


if __name__ == "__main__":
    unittest.main()
