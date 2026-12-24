"""Amazon Jobs public search API (official source)."""
from __future__ import annotations

import logging
import re
from typing import Any

from ..config import Config
from ..http import fetch_json
from ..models import Job
from ..textutil import html_to_text
from .base import is_candidate_title, make_job

log = logging.getLogger(__name__)

SEARCH_URL = "https://www.amazon.jobs/en/search.json"
# Amazon-owned entities appear under various legal names in the jobs API.
_AMAZON_FAMILY_RE = re.compile(
    r"amazon|aws|adci|adsipl|adspl|evi\s+technologies|rivr\s+technologies|afaq|"
    r"annapurna|lab126|audible|twitch|zoox|ring|whole\s+foods|mcf|"
    r"amazon\s+web\s+services|amazon\s+data\s+services",
    re.IGNORECASE,
)


def fetch_amazon(cfg: Config) -> list[Job]:
    """Fetch internship postings from Amazon's public jobs search JSON."""
    timeout = cfg.sources.timeout_seconds
    limit = 100
    max_items = min(cfg.sources.max_jobs_per_feed, 500)
    out: list[Job] = []
    seen: set[str] = set()

    for offset in range(0, max_items, limit):
        url = f"{SEARCH_URL}?base_query=intern&result_limit={limit}&sort=recent&offset={offset}"
        try:
            data: Any = fetch_json(url, timeout=timeout)
        except Exception as exc:
            if offset == 0:
                raise
            log.debug("Amazon page offset=%s failed: %s", offset, exc)
            break
        rows = data.get("jobs") if isinstance(data, dict) else None
        if not isinstance(rows, list) or not rows:
            break
        for j in rows:
            if not isinstance(j, dict):
                continue
            title = j.get("title") or ""
            if not is_candidate_title(title):
                continue
            company_raw = str(j.get("company_name") or "Amazon")
            company = "Amazon" if _AMAZON_FAMILY_RE.search(company_raw) else company_raw
            loc = j.get("normalized_location") or j.get("location") or ""
            desc_parts = [
                j.get("description") or "",
                j.get("basic_qualifications") or "",
                j.get("preferred_qualifications") or "",
            ]
            desc = "\n".join(html_to_text(p) for p in desc_parts if p)
            job_path = j.get("job_path") or ""
            url_job = ("https://www.amazon.jobs" + job_path) if job_path else ""
            tags = [j.get("job_category") or "", j.get("job_family") or "", j.get("job_schedule_type") or ""]
            job = make_job(
                source="amazon",
                tier="official",
                company=company,
                title=title,
                url=url_job,
                location=loc,
                description_text=desc,
                tags=tags,
                posted_at=j.get("posted_date"),
            )
            if job.uid not in seen:
                seen.add(job.uid)
                out.append(job)
        if len(rows) < limit:
            break
    return out
