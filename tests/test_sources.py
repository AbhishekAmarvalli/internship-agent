"""Tests for source adapters (all HTTP mocked — no network)."""
from __future__ import annotations

import json
import tempfile
import unittest
from unittest.mock import patch

from internship_agent.http import HttpError
from internship_agent.sources import amazon as amazon_mod
from internship_agent.sources import ats, feeds
from internship_agent.sources import useastra as useastra_mod

from tests.helpers import make_config


class SourceTestBase(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.cfg = make_config(self.tmp.name, "[sources]\nmax_jobs_per_feed = 10\nmax_details_per_board = 10\n")

    def tearDown(self) -> None:
        self.tmp.cleanup()


class AshbyTests(SourceTestBase):
    def test_workplace_type_beats_is_remote(self) -> None:
        payload = {
            "jobs": [
                {
                    "title": "Software Engineering Intern, Full Stack",
                    "location": "New York, New York",
                    "workplaceType": "Hybrid",
                    "isRemote": True,
                    "jobUrl": "https://jobs.ashbyhq.com/notion/1",
                    "descriptionPlain": "Build product features with Python and SQL.",
                    "department": "Engineering",
                    "employmentType": "Intern",
                    "compensation": {"compensationTierSummary": "$60/hr"},
                },
                {
                    "title": "Data Science Intern",
                    "location": "Remote - India",
                    "workplaceType": "Remote",
                    "isRemote": True,
                    "jobUrl": "https://jobs.ashbyhq.com/notion/2",
                    "descriptionPlain": "Machine learning projects.",
                },
                {
                    "title": "ML Engineer Intern",
                    "location": "Remote (US)",
                    "isRemote": True,
                    "jobUrl": "https://jobs.ashbyhq.com/notion/3",
                    "descriptionPlain": "Train models.",
                },
                {
                    "title": "Onsite Intern",
                    "location": "San Francisco, CA",
                    "workplaceType": "OnSite",
                    "isRemote": True,
                    "jobUrl": "https://jobs.ashbyhq.com/notion/4",
                    "descriptionPlain": "Work from the office.",
                },
                {
                    "title": "Marketing Intern",
                    "location": "Remote",
                    "workplaceType": "Remote",
                    "jobUrl": "https://jobs.ashbyhq.com/notion/5",
                },
            ]
        }
        with patch.object(ats, "fetch_json", return_value=payload):
            jobs = ats._ashby_board("notion", self.cfg)
        by_title = {j.title: j for j in jobs}
        self.assertEqual(len(jobs), 5)  # internship-title filter only; tech gate happens in scoring
        self.assertFalse(by_title["Software Engineering Intern, Full Stack"].remote)
        self.assertEqual(by_title["Software Engineering Intern, Full Stack"].salary, "$60/hr")
        self.assertEqual(by_title["Software Engineering Intern, Full Stack"].source, "ashby:notion")
        self.assertEqual(by_title["Software Engineering Intern, Full Stack"].source_tier, "official")
        self.assertTrue(by_title["Data Science Intern"].remote)
        self.assertTrue(by_title["ML Engineer Intern"].remote)  # falls back to isRemote
        self.assertFalse(by_title["Onsite Intern"].remote)
        self.assertEqual(by_title["Software Engineering Intern, Full Stack"].company, "Notion")
        self.assertIn("Engineering", by_title["Software Engineering Intern, Full Stack"].tags)

    def test_string_booleans_and_escaped_html(self) -> None:
        payload = {
            "jobs": [
                {
                    "title": "Software Intern",
                    "location": "Austin, TX",
                    "workplaceType": "",
                    "isRemote": "false",
                    "descriptionHtml": "&lt;p&gt;Python and &lt;b&gt;SQL&lt;/b&gt; role&lt;/p&gt;",
                }
            ]
        }
        with patch.object(ats, "fetch_json", return_value=payload):
            jobs = ats._ashby_board("ramp", self.cfg)
        self.assertEqual(len(jobs), 1)
        self.assertFalse(jobs[0].remote)
        self.assertIn("Python and SQL role", jobs[0].description)


class GreenhouseLeverTests(SourceTestBase):
    def test_greenhouse_board_and_detail(self) -> None:
        calls: list[str] = []

        def fake_fetch(url: str, **kwargs):
            calls.append(url)
            if "/jobs/101" in url:
                return {"content": "&lt;p&gt;Build APIs in Python and SQL.&lt;/p&gt;"}
            return {
                "jobs": [
                    {
                        "id": 101,
                        "title": "Software Engineer Intern",
                        "absolute_url": "https://boards.greenhouse.io/stripe/jobs/101",
                        "location": {"name": "Bengaluru, India"},
                        "first_published": "2026-12-20T10:00:00Z",
                    },
                    {
                        "id": 102,
                        "title": "Account Executive",
                        "absolute_url": "https://boards.greenhouse.io/stripe/jobs/102",
                        "location": {"name": "New York, NY"},
                    },
                ]
            }

        with patch.object(ats, "fetch_json", side_effect=fake_fetch):
            jobs = ats._greenhouse_board("stripe", self.cfg)
        self.assertEqual(len(jobs), 1)
        job = jobs[0]
        self.assertEqual(job.source, "greenhouse:stripe")
        self.assertEqual(job.tier if hasattr(job, "tier") else job.source_tier, "official")
        self.assertEqual(job.company, "Stripe")
        self.assertEqual(job.title, "Software Engineer Intern")
        self.assertEqual(job.location, "Bengaluru, India")
        self.assertIn("Python and SQL", job.description)
        self.assertFalse(job.remote)
        self.assertIsNotNone(job.posted_at)
        self.assertTrue(any(u.endswith("/jobs/101") for u in calls))

    def test_greenhouse_tolerates_detail_failure(self) -> None:
        def fake_fetch(url: str, **kwargs):
            if "/jobs/" in url:
                raise HttpError("HTTP 500", status=500, url=url)
            return {
                "jobs": [
                    {
                        "id": 7,
                        "title": "Data Science Intern",
                        "absolute_url": "https://boards.greenhouse.io/airbnb/jobs/7",
                        "location": {"name": "Remote"},
                        "first_published": "2026-12-20T10:00:00Z",
                    }
                ]
            }

        with patch.object(ats, "fetch_json", side_effect=fake_fetch):
            jobs = ats._greenhouse_board("airbnb", self.cfg)
        self.assertEqual(len(jobs), 1)
        self.assertEqual(jobs[0].description, "")
        self.assertTrue(jobs[0].remote)  # from location "Remote"

    def test_lever_board(self) -> None:
        payload = [
            {
                "text": "Software Engineering Intern",
                "hostedUrl": "https://jobs.lever.co/palantir/abc",
                "applyUrl": "https://jobs.lever.co/palantir/abc/apply",
                "createdAt": 1766484000000,
                "workplaceType": "hybrid",
                "categories": {"location": "London, UK", "team": "Engineering", "commitment": "Intern"},
                "descriptionPlain": "Work on Python services.",
                "lists": [{"text": "Requirements", "content": "<ul><li>SQL</li></ul>"}],
            },
            {
                "text": "Data Science Intern",
                "hostedUrl": "https://jobs.lever.co/palantir/def",
                "workplaceType": "remote",
                "categories": {"location": "Remote"},
                "description": "<p>Machine learning</p>",
            },
            {"text": "Office Manager", "hostedUrl": "https://jobs.lever.co/palantir/ghi", "categories": {"location": "NY"}},
        ]
        with patch.object(ats, "fetch_json", return_value=payload):
            jobs = ats._lever_board("palantir", self.cfg)
        self.assertEqual(len(jobs), 2)
        first = next(j for j in jobs if j.title == "Software Engineering Intern")
        self.assertEqual(first.source, "lever:palantir")
        self.assertEqual(first.company, "Palantir")
        self.assertEqual(first.location, "London, UK")
        self.assertFalse(first.remote)  # hybrid
        self.assertIn("Requirements", first.description)
        self.assertIn("SQL", first.description)
        self.assertIn("Engineering", first.tags)
        self.assertIsNotNone(first.posted_at)
        second = next(j for j in jobs if j.title == "Data Science Intern")
        self.assertTrue(second.remote)
        self.assertEqual(second.apply_url, "https://jobs.lever.co/palantir/def")


class FeedTests(SourceTestBase):
    def test_remotive(self) -> None:
        payload = {
            "jobs": [
                {
                    "title": "Data Science Intern",
                    "company_name": "Acme AI",
                    "url": "https://remotive.com/jobs/1",
                    "candidate_required_location": "Worldwide",
                    "description": "<p>Python ML projects</p>",
                    "tags": ["Python", "ML"],
                    "category": "Data",
                    "job_type": "full_time",
                    "salary": "$1,000/month",
                    "publication_date": "2026-12-20T08:00:00Z",
                },
                {"title": "Sales Manager", "company_name": "Acme", "url": "https://remotive.com/jobs/2"},
            ]
        }
        with patch.object(feeds, "fetch_json", return_value=payload):
            jobs = feeds.fetch_remotive(self.cfg)
        self.assertEqual(len(jobs), 1)
        job = jobs[0]
        self.assertEqual(job.source, "remotive")
        self.assertEqual(job.source_tier, "curated")
        self.assertEqual(job.company, "Acme AI")
        self.assertEqual(job.location, "Worldwide")
        self.assertTrue(job.remote)
        self.assertEqual(job.salary, "$1,000/month")
        self.assertIn("Python", job.tags)
        self.assertIsNotNone(job.posted_at)

    def test_remoteok(self) -> None:
        payload = [
            {"legal": "info"},
            {
                "position": "Machine Learning Intern",
                "company": "Acme AI",
                "location": "Remote",
                "url": "https://remoteok.com/remote-jobs/1",
                "description": "<p>Train models with Python</p>",
                "tags": ["ml", "python"],
                "date": "2026-12-20T08:00:00Z",
                "salary_min": 1000,
                "salary_max": 2000,
            },
            {"position": "Customer Support", "company": "Acme", "url": "https://remoteok.com/remote-jobs/2"},
        ]
        with patch.object(feeds, "fetch_json", return_value=payload):
            jobs = feeds.fetch_remoteok(self.cfg)
        self.assertEqual(len(jobs), 1)
        self.assertEqual(jobs[0].salary, "$1,000–$2,000")
        self.assertTrue(jobs[0].remote)
        self.assertEqual(jobs[0].source, "remoteok")

    def test_arbeitnow(self) -> None:
        payload = {
            "data": [
                {
                    "title": "Software Developer Intern",
                    "company_name": "Berlin Startup",
                    "url": "https://www.arbeitnow.com/jobs/1",
                    "location": "Berlin",
                    "remote": True,
                    "description": "<p>Python and SQL</p>",
                    "tags": ["Engineering"],
                    "job_types": ["internship"],
                    "created_at": 1766484000,
                },
                {"title": "Warehouse Operative", "company_name": "X", "url": "https://example.com/2"},
            ]
        }
        with patch.object(feeds, "fetch_json", return_value=payload):
            jobs = feeds.fetch_arbeitnow(self.cfg)
        self.assertEqual(len(jobs), 1)
        self.assertEqual(jobs[0].source, "arbeitnow")
        self.assertEqual(jobs[0].source_tier, "aggregator")
        # Location "Berlin" is not an on-site marker; explicit remote flag wins.
        self.assertTrue(jobs[0].remote)
        self.assertIsNotNone(jobs[0].posted_at)

    def test_weworkremotely_rss(self) -> None:
        rss = b"""<?xml version="1.0" encoding="UTF-8"?>
        <rss version="2.0"><channel>
          <item>
            <title>Acme AI: Software Engineer Intern</title>
            <region>Anywhere in the World</region>
            <link>https://weworkremotely.com/remote-jobs/1</link>
            <description><![CDATA[<p>Build AI tools in Python.</p>]]></description>
            <category>Programming</category>
            <pubDate>Sun, 20 Dec 2026 08:00:00 +0000</pubDate>
          </item>
          <item>
            <title>Acme: Account Executive</title>
            <region>Remote</region>
            <link>https://weworkremotely.com/remote-jobs/2</link>
            <description>Sales role</description>
          </item>
        </channel></rss>"""
        with patch.object(feeds, "fetch_bytes", return_value=rss):
            jobs = feeds.fetch_weworkremotely(self.cfg)
        self.assertEqual(len(jobs), 1)
        job = jobs[0]
        self.assertEqual(job.company, "Acme AI")
        self.assertEqual(job.title, "Software Engineer Intern")
        self.assertEqual(job.location, "Anywhere in the World")
        self.assertTrue(job.remote)
        self.assertIn("Build AI tools", job.description)

    def test_weworkremotely_raises_when_all_feeds_fail(self) -> None:
        with patch.object(feeds, "fetch_bytes", side_effect=RuntimeError("boom")):
            with self.assertRaises(RuntimeError):
                feeds.fetch_weworkremotely(self.cfg)

    def test_jobicy(self) -> None:
        payload = {
            "jobs": [
                {
                    "jobTitle": "Data Engineering Intern",
                    "companyName": "ANGI",
                    "url": "https://jobicy.com/jobs/1",
                    "jobGeo": "USA",
                    "jobDescription": "<p>Python, SQL, data pipelines</p>",
                    "jobIndustry": ["Engineering"],
                    "jobType": ["full-time"],
                    "salaryMin": 25,
                    "salaryMax": 30,
                    "salaryCurrency": "USD",
                    "salaryPeriod": "hourly",
                    "pubDate": "2026-12-20 08:00:00",
                }
            ]
        }
        with patch.object(feeds, "fetch_json", return_value=payload):
            jobs = feeds.fetch_jobicy(self.cfg)
        self.assertEqual(len(jobs), 1)
        self.assertEqual(jobs[0].location, "USA")
        self.assertTrue(jobs[0].remote)
        self.assertEqual(jobs[0].salary, "25–30 USD hourly")

    def test_himalayas_pagination_and_working_nomads(self) -> None:
        him = {
            "jobs": [
                {
                    "title": "Software Intern",
                    "companyName": "Global Co",
                    "applicationLink": "https://himalayas.app/jobs/1",
                    "locationRestrictions": ["India", "Worldwide"],
                    "description": "<p>Python role</p>",
                    "categories": ["Engineering"],
                    "pubDate": 1766484000,
                    "minSalary": 1000,
                    "maxSalary": 2000,
                    "currency": "USD",
                }
            ]
        }
        with patch.object(feeds, "fetch_json", return_value=him) as mocked:
            jobs = feeds.fetch_himalayas(self.cfg)
        self.assertEqual(mocked.call_count, 1)  # fewer rows than page limit -> stop
        self.assertEqual(len(jobs), 1)
        self.assertEqual(jobs[0].location, "India, Worldwide")
        self.assertTrue(jobs[0].remote)

        nomads = [
            {
                "title": "Backend Intern",
                "company_name": "Nomad Co",
                "url": "https://www.workingnomads.com/jobs/1",
                "location": "Remote",
                "description": "<p>Python SQL</p>",
                "tags": "python,sql",
                "category_name": "Development",
                "pub_date": "2026-12-20T08:00:00Z",
            }
        ]
        with patch.object(feeds, "fetch_json", return_value=nomads):
            n_jobs = feeds.fetch_workingnomads(self.cfg)
        self.assertEqual(len(n_jobs), 1)
        self.assertEqual(n_jobs[0].tags, ["python", "sql", "Development"])
        self.assertTrue(n_jobs[0].remote)


class AmazonTests(SourceTestBase):
    def test_amazon_jobs_mapping_and_family_names(self) -> None:
        jobs_payload = {
            "jobs": [
                {
                    "title": "Software Dev Engineer Intern",
                    "company_name": "ADCI - Karnataka",
                    "normalized_location": "Bengaluru, Karnataka, IND",
                    "description": "<p>Build distributed systems with Python and SQL.</p>",
                    "basic_qualifications": "<p>CS fundamentals</p>",
                    "preferred_qualifications": "",
                    "job_path": "/en/jobs/123",
                    "job_category": "Software Development",
                    "job_family": "Software Engineering",
                    "job_schedule_type": "Full-time",
                    "posted_date": "December 20, 2026",
                },
                {
                    "title": "Business Analyst Intern",
                    "company_name": "RIVR Technologies",
                    "normalized_location": "Luxembourg, LUX",
                    "description": "<p>This is not a remote internship opportunity.</p>",
                    "job_path": "/en/jobs/124",
                    "posted_date": "December 20, 2026",
                },
                {
                    "title": "Applied Scientist Intern",
                    "company_name": "Some Other Company",
                    "normalized_location": "Remote",
                    "description": "<p>Research</p>",
                    "job_path": "/en/jobs/125",
                    "posted_date": "December 20, 2026",
                },
                {"title": "Account Executive", "company_name": "Amazon", "job_path": "/en/jobs/126"},
            ]
        }
        with patch.object(amazon_mod, "fetch_json", side_effect=[jobs_payload, {"jobs": []}]) as mocked:
            jobs = amazon_mod.fetch_amazon(self.cfg)
        self.assertEqual(mocked.call_count, 1)  # page had < 100 rows -> stop after first page
        self.assertEqual(len(jobs), 3)
        by_title = {j.title: j for j in jobs}
        sw = by_title["Software Dev Engineer Intern"]
        self.assertEqual(sw.company, "Amazon")
        self.assertEqual(sw.source, "amazon")
        self.assertEqual(sw.source_tier, "official")
        self.assertEqual(sw.location, "Bengaluru, Karnataka, IND")
        self.assertEqual(sw.url, "https://www.amazon.jobs/en/jobs/123")
        self.assertIn("Python and SQL", sw.description)
        self.assertIn("Software Development", sw.tags)
        self.assertFalse(sw.remote)
        self.assertIsNotNone(sw.posted_at)
        ba = by_title["Business Analyst Intern"]
        self.assertEqual(ba.company, "Amazon")  # RIVR Technologies is an Amazon entity
        self.assertFalse(ba.remote)  # "not a remote internship opportunity" must not count
        other = by_title["Applied Scientist Intern"]
        self.assertEqual(other.company, "Some Other Company")
        self.assertTrue(other.remote)


def _astra_html(*objs: dict) -> str:
    """Synthetic Astra listing page with a Next.js flight payload."""
    payload = "1f:[" + ",".join(json.dumps(o) for o in objs) + "]\n"
    return (
        '<html><script>self.__next_f.push([1,"'
        + json.dumps(payload)[1:-1]
        + '"])</script></html>'
    )


class UseAstraTests(SourceTestBase):
    def _obj(self, oid: int, **extra) -> dict:
        base = {
            "id": oid,
            "company_name": "Acme AI",
            "role_name": "Software Engineer Intern",
            "category": "AI/ML",
            "location": "Bengaluru, India",
            "work_mode": "Hybrid",
            "job_description": "Build ML services with Python and SQL.",
            "skills": ["Python", "SQL"],
            "stipend": None,
            "stipend_estimate_min": 40000,
            "stipend_estimate_max": 75000,
            "posted_at": "2026-12-25T04:00:00+00:00",
            "publicSlug": f"acme-ai-software-engineer-intern-{oid}",
            "is_expired": False,
            "isPublic": True,
        }
        base.update(extra)
        return base

    def test_maps_fields_and_filters(self) -> None:
        page = _astra_html(
            self._obj(101),
            self._obj(
                102,
                company_name="Remote Co",
                role_name="Data Science Intern",
                location="Remote",
                work_mode="Remote",
                skills=None,
                stipend=25000,
                publicSlug="remote-co-data-science-intern-102",
            ),
            self._obj(103, is_expired=True),
            self._obj(104, role_name="Account Executive"),
            self._obj(105, company_name="MLCo", role_name="ML Intern", publicSlug=None, skills="$39:0:1:skills"),
        )
        with patch.object(useastra_mod, "fetch_text", return_value=page):
            jobs = useastra_mod.fetch_useastra(self.cfg)
        self.assertEqual(len(jobs), 3)
        first = next(j for j in jobs if "101" in j.url)
        self.assertEqual(first.source, "useastra")
        self.assertEqual(first.source_tier, "curated")
        self.assertEqual(first.company, "Acme AI")
        self.assertEqual(first.title, "Software Engineer Intern")
        self.assertEqual(first.location, "Bengaluru, India")
        self.assertFalse(first.remote)  # hybrid
        self.assertEqual(first.salary, "₹40,000–₹75,000/month (estimated)")
        self.assertIn("Python", first.tags)
        self.assertIn("AI/ML", first.tags)
        self.assertIn("Python and SQL", first.description)
        self.assertEqual(first.url, "https://useastra.in/internships/acme-ai-software-engineer-intern-101")
        self.assertEqual(first.apply_url, first.url)
        self.assertIsNotNone(first.posted_at)
        second = next(j for j in jobs if "102" in j.url)
        self.assertTrue(second.remote)
        self.assertEqual(second.salary, "₹25,000/month")
        third = next(j for j in jobs if j.title == "ML Intern")
        self.assertEqual(third.url, "https://useastra.in/internships/mlco-ml-intern-105")
        self.assertNotIn("skills", " ".join(third.tags))

    def test_multiple_pages_dedupe_and_page_flag(self) -> None:
        cfg = make_config(
            self.tmp.name,
            '[sources]\nuseastra_pages = ["/data/internships", "/internships/region/india"]\n',
        )
        a = self._obj(201, publicSlug="acme-201")
        b = self._obj(202, publicSlug="acme-202")
        c = self._obj(203, publicSlug="acme-203")
        pages = [_astra_html(a, b), _astra_html(b, c)]
        with patch.object(useastra_mod, "fetch_text", side_effect=pages) as mocked:
            jobs = useastra_mod.fetch_useastra(cfg)
        self.assertEqual(mocked.call_count, 2)
        self.assertEqual(
            [call.args[0] for call in mocked.call_args_list],
            ["https://useastra.in/data/internships", "https://useastra.in/internships/region/india"],
        )
        self.assertEqual(len(jobs), 3)

    def test_one_page_failing_keeps_other_jobs(self) -> None:
        cfg = make_config(
            self.tmp.name,
            '[sources]\nuseastra_pages = ["/bad", "/good"]\n',
        )
        with patch.object(
            useastra_mod,
            "fetch_text",
            side_effect=[HttpError("HTTP 500", status=500, url="bad"), _astra_html(self._obj(301))],
        ):
            jobs = useastra_mod.fetch_useastra(cfg)
        self.assertEqual(len(jobs), 1)
        self.assertIn("301", jobs[0].url)

    def test_all_pages_failing_raises(self) -> None:
        with patch.object(useastra_mod, "fetch_text", side_effect=HttpError("HTTP 503", status=503)):
            with self.assertRaises(RuntimeError):
                useastra_mod.fetch_useastra(self.cfg)

    def test_source_can_be_disabled(self) -> None:
        cfg = make_config(self.tmp.name, "[sources]\nuseastra = false\n")
        self.assertFalse(cfg.sources.useastra)
        self.assertTrue(self.cfg.sources.useastra)


class DedupeTests(unittest.TestCase):
    def test_dedupe_keeps_more_trustworthy_or_longer(self) -> None:
        from internship_agent.sources import _dedupe

        def mk(tier: str, desc: str, source: str = "s") -> object:
            from internship_agent.models import Job

            return Job(uid="same", source=source, source_tier=tier, company="C", title="T", description=desc)

        agg = mk("aggregator", "x" * 100)
        off = mk("official", "short")
        out = _dedupe([agg, off])
        self.assertEqual(len(out), 1)
        self.assertEqual(out[0].source_tier, "official")
        out = _dedupe([mk("curated", "short"), mk("curated", "much longer text")])
        self.assertEqual(out[0].description, "much longer text")


if __name__ == "__main__":
    unittest.main()
