"""Normalisation helpers shared by all job sources."""
from __future__ import annotations

from ..models import Job
from ..taxonomy import is_internship_title
from ..textutil import (
    clean_text,
    detect_remote,
    html_to_text,
    job_uid,
    one_line,
    parse_datetime_any,
    to_iso,
)

# How much we trust a listing's origin.
SOURCE_TRUST: dict[str, float] = {
    "official": 1.0,   # official company applicant-tracking system / career API
    "curated": 0.65,   # established remote job board
    "aggregator": 0.5,  # mixed aggregator
}

SOURCE_TIER_LABEL: dict[str, str] = {
    "official": "Official career board",
    "curated": "Curated job board",
    "aggregator": "Aggregator",
}


def is_candidate_title(title: str) -> bool:
    """Cheap pre-filter: does this title look like an internship?"""
    return is_internship_title(title or "")


def make_job(
    *,
    source: str,
    tier: str,
    company: str,
    title: str,
    url: str,
    apply_url: str = "",
    location: str = "",
    remote_flag: object = None,
    description_html: str = "",
    description_text: str = "",
    tags: list[object] | None = None,
    salary: str = "",
    posted_at: object = None,
) -> Job:
    """Build a normalised Job from raw source fields."""
    desc = clean_text(description_text) if description_text else html_to_text(description_html)
    desc = desc[:14_000]
    company = one_line(company or "Unknown", 120) or "Unknown"
    title = one_line(title or "", 200)
    location = one_line(location or "", 160)
    clean_tags: list[str] = []
    for t in tags or []:
        s = one_line(str(t), 40)
        if s and s.lower() not in {"none", "null"} and s not in clean_tags:
            clean_tags.append(s)
    clean_tags = clean_tags[:20]
    remote = detect_remote(title, location, desc, remote_flag)
    posted = parse_datetime_any(posted_at)
    return Job(
        uid=job_uid(company, title, location),
        source=source,
        source_tier=tier,
        company=company,
        title=title,
        location=location,
        remote=remote,
        url=(url or "").strip(),
        apply_url=(apply_url or url or "").strip(),
        description=desc,
        tags=clean_tags,
        salary=one_line(salary or "", 160),
        posted_at=to_iso(posted) or None if posted else None,
    )
