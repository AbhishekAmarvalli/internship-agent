"""Free remote-job feeds (no API keys): Remotive, Arbeitnow, RemoteOK,
We Work Remotely, Himalayas, Jobicy, Working Nomads."""
from __future__ import annotations

import logging
import xml.etree.ElementTree as ET
from typing import Any

from ..config import Config
from ..http import fetch_bytes, fetch_json
from ..models import Job
from ..textutil import one_line
from .base import is_candidate_title, make_job

log = logging.getLogger(__name__)


def _as_tags(value: Any) -> list[str]:
    if not value:
        return []
    if isinstance(value, list):
        return [str(v) for v in value if str(v).strip()]
    if isinstance(value, str):
        return [p.strip() for p in value.replace("|", ",").split(",") if p.strip()]
    return []


def _boolish(value: Any) -> bool | None:
    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        low = value.strip().lower()
        if low in {"true", "yes", "1"}:
            return True
        if low in {"false", "no", "0"}:
            return False
    return None


# --------------------------------------------------------------------------- #
def fetch_remotive(cfg: Config) -> list[Job]:
    limit = min(cfg.sources.max_jobs_per_feed, 200)
    data = fetch_json(
        f"https://remotive.com/api/remote-jobs?search=intern&limit={limit}",
        timeout=cfg.sources.timeout_seconds,
    )
    if not isinstance(data, dict):
        return []
    out: list[Job] = []
    for j in data.get("jobs", []) or []:
        if not isinstance(j, dict):
            continue
        title = j.get("title") or ""
        if not is_candidate_title(title):
            continue
        out.append(
            make_job(
                source="remotive",
                tier="curated",
                company=j.get("company_name") or "Unknown",
                title=title,
                url=j.get("url") or "",
                location=j.get("candidate_required_location") or "Remote",
                remote_flag=True,
                description_html=j.get("description") or "",
                tags=_as_tags(j.get("tags")) + _as_tags(j.get("category")) + _as_tags(j.get("job_type")),
                salary=str(j.get("salary") or ""),
                posted_at=j.get("publication_date"),
            )
        )
    return out


# --------------------------------------------------------------------------- #
def fetch_arbeitnow(cfg: Config) -> list[Job]:
    url = "https://www.arbeitnow.com/api/job-board-api"
    out: list[Job] = []
    seen: set[str] = set()
    for _page in range(max(1, cfg.sources.arbeitnow_pages)):
        data = fetch_json(url, timeout=cfg.sources.timeout_seconds)
        if not isinstance(data, dict):
            break
        rows = data.get("data") or []
        for j in rows:
            if not isinstance(j, dict):
                continue
            title = j.get("title") or ""
            if not is_candidate_title(title):
                continue
            job = make_job(
                source="arbeitnow",
                tier="aggregator",
                company=j.get("company_name") or "Unknown",
                title=title,
                url=j.get("url") or "",
                location=j.get("location") or "",
                remote_flag=_boolish(j.get("remote")),
                description_html=j.get("description") or "",
                tags=_as_tags(j.get("tags")) + _as_tags(j.get("job_types")),
                posted_at=j.get("created_at"),
            )
            if job.uid not in seen:
                seen.add(job.uid)
                out.append(job)
        nxt = (data.get("links") or {}).get("next")
        if not nxt or not isinstance(nxt, str) or not nxt.startswith("http"):
            break
        url = nxt
        if len(out) >= cfg.sources.max_jobs_per_feed:
            break
    return out[: cfg.sources.max_jobs_per_feed]


# --------------------------------------------------------------------------- #
def fetch_remoteok(cfg: Config) -> list[Job]:
    data = fetch_json("https://remoteok.com/api", timeout=cfg.sources.timeout_seconds)
    if not isinstance(data, list):
        return []
    out: list[Job] = []
    for j in data:
        if not isinstance(j, dict) or "position" not in j:
            continue
        title = j.get("position") or ""
        if not is_candidate_title(title):
            continue
        salary = ""
        smin, smax = j.get("salary_min"), j.get("salary_max")
        try:
            if (smin and float(smin) > 0) or (smax and float(smax) > 0):
                salary = f"${int(float(smin or 0)):,}–${int(float(smax or 0)):,}"
        except (TypeError, ValueError):
            salary = ""
        posted = j.get("date") or j.get("epoch")
        out.append(
            make_job(
                source="remoteok",
                tier="curated",
                company=j.get("company") or "Unknown",
                title=title,
                url=j.get("url") or j.get("apply_url") or "",
                apply_url=j.get("apply_url") or j.get("url") or "",
                location=j.get("location") or "Remote",
                remote_flag=True,
                description_html=j.get("description") or "",
                tags=_as_tags(j.get("tags")),
                salary=salary,
                posted_at=posted,
            )
        )
    return out[: cfg.sources.max_jobs_per_feed]


# --------------------------------------------------------------------------- #
def fetch_weworkremotely(cfg: Config) -> list[Job]:
    feeds = (
        "https://weworkremotely.com/categories/remote-programming-jobs.rss",
        "https://weworkremotely.com/categories/remote-full-stack-programming-jobs.rss",
    )
    out: list[Job] = []
    seen: set[str] = set()
    errors: list[str] = []
    for feed in feeds:
        try:
            raw = fetch_bytes(feed, timeout=cfg.sources.timeout_seconds, max_bytes=4_000_000)
            root = ET.fromstring(raw)
        except Exception as exc:
            errors.append(str(exc))
            continue
        for item in root.findall("./channel/item"):
            def _txt(tag: str) -> str:
                el = item.find(tag)
                return (el.text or "") if el is not None else ""

            raw_title = one_line(_txt("title"))
            company, title = "", raw_title
            if ": " in raw_title:
                left, _, right = raw_title.partition(": ")
                if 0 < len(left) <= 60 and len(right) >= 4:
                    company, title = left, right
            if not is_candidate_title(title):
                continue
            link = _txt("link") or _txt("guid")
            job = make_job(
                source="weworkremotely",
                tier="curated",
                company=company or "Unknown",
                title=title,
                url=link,
                location=_txt("region") or "Remote",
                remote_flag=True,
                description_html=_txt("description"),
                tags=[_txt("category")],
                posted_at=_txt("pubDate"),
            )
            if job.uid not in seen:
                seen.add(job.uid)
                out.append(job)
    if not out and errors:
        raise RuntimeError("; ".join(errors)[:200])
    return out[: cfg.sources.max_jobs_per_feed]


# --------------------------------------------------------------------------- #
def fetch_himalayas(cfg: Config) -> list[Job]:
    out: list[Job] = []
    seen: set[str] = set()
    limit = 100
    max_items = cfg.sources.max_jobs_per_feed
    offset = 0
    while offset < max_items:
        data = fetch_json(
            f"https://himalayas.app/jobs/api?limit={limit}&offset={offset}",
            timeout=cfg.sources.timeout_seconds,
        )
        if not isinstance(data, dict):
            break
        rows = data.get("jobs") or []
        if not rows:
            break
        for j in rows:
            if not isinstance(j, dict):
                continue
            title = j.get("title") or ""
            if not is_candidate_title(title):
                continue
            salary = ""
            smin, smax = j.get("minSalary"), j.get("maxSalary")
            if (smin and str(smin) != "None") or (smax and str(smax) != "None"):
                salary = f"{smin if smin != 'None' else ''}–{smax if smax != 'None' else ''} {j.get('currency') if str(j.get('currency')) != 'None' else ''}".strip()
            locs = _as_tags(j.get("locationRestrictions"))
            cats = _as_tags(j.get("categories")) + _as_tags(j.get("parentCategories")) + _as_tags(j.get("employmentType"))
            job = make_job(
                source="himalayas",
                tier="curated",
                company=j.get("companyName") or "Unknown",
                title=title,
                url=j.get("applicationLink") or j.get("guid") or "",
                location=", ".join(locs) if locs else "Remote",
                remote_flag=True,
                description_html=j.get("description") or j.get("excerpt") or "",
                tags=cats,
                salary=salary,
                posted_at=j.get("pubDate"),
            )
            if job.uid not in seen:
                seen.add(job.uid)
                out.append(job)
        if len(rows) < limit:
            break
        offset += limit
    return out[:max_items]


# --------------------------------------------------------------------------- #
def fetch_jobicy(cfg: Config) -> list[Job]:
    count = min(cfg.sources.max_jobs_per_feed, 50)
    data = fetch_json(
        f"https://jobicy.com/api/v2/remote-jobs?count={count}&tag=intern",
        timeout=cfg.sources.timeout_seconds,
    )
    if not isinstance(data, dict):
        return []
    out: list[Job] = []
    for j in data.get("jobs", []) or []:
        if not isinstance(j, dict):
            continue
        title = j.get("jobTitle") or ""
        if not is_candidate_title(title):
            continue
        salary = ""
        smin, smax = j.get("salaryMin"), j.get("salaryMax")
        if smin or smax:
            salary = f"{smin or ''}–{smax or ''} {j.get('salaryCurrency') or ''} {j.get('salaryPeriod') or ''}".strip()
        out.append(
            make_job(
                source="jobicy",
                tier="curated",
                company=j.get("companyName") or "Unknown",
                title=title,
                url=j.get("url") or "",
                location=j.get("jobGeo") or "Remote",
                remote_flag=True,
                description_html=j.get("jobDescription") or j.get("jobExcerpt") or "",
                tags=_as_tags(j.get("jobIndustry")) + _as_tags(j.get("jobType")),
                salary=salary,
                posted_at=j.get("pubDate"),
            )
        )
    return out


# --------------------------------------------------------------------------- #
def fetch_workingnomads(cfg: Config) -> list[Job]:
    data = fetch_json(
        "https://www.workingnomads.com/api/exposed_jobs/",
        timeout=cfg.sources.timeout_seconds,
    )
    if not isinstance(data, list):
        return []
    out: list[Job] = []
    for j in data:
        if not isinstance(j, dict):
            continue
        title = j.get("title") or ""
        if not is_candidate_title(title):
            continue
        out.append(
            make_job(
                source="workingnomads",
                tier="curated",
                company=j.get("company_name") or "Unknown",
                title=title,
                url=j.get("url") or "",
                location=j.get("location") or "Remote",
                remote_flag=True,
                description_html=j.get("description") or "",
                tags=_as_tags(j.get("tags")) + _as_tags(j.get("category_name")),
                posted_at=j.get("pub_date"),
            )
        )
    return out[: cfg.sources.max_jobs_per_feed]


# name -> (tier, fetcher, config attribute)
FEEDS: tuple[tuple[str, str, Any, str], ...] = (
    ("remotive", "curated", fetch_remotive, "remotive"),
    ("arbeitnow", "aggregator", fetch_arbeitnow, "arbeitnow"),
    ("remoteok", "curated", fetch_remoteok, "remoteok"),
    ("weworkremotely", "curated", fetch_weworkremotely, "weworkremotely"),
    ("himalayas", "curated", fetch_himalayas, "himalayas"),
    ("jobicy", "curated", fetch_jobicy, "jobicy"),
    ("workingnomads", "curated", fetch_workingnomads, "workingnomads"),
)
