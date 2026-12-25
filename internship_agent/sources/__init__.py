"""Job source registry: fetch everything from free, keyless sources."""
from __future__ import annotations

import logging
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Callable

from ..config import Config
from ..models import Job, SourceReport
from .amazon import fetch_amazon
from .ats import fetch_ats
from .base import SOURCE_TRUST, SOURCE_TIER_LABEL
from .feeds import FEEDS
from .useastra import fetch_useastra

log = logging.getLogger(__name__)

__all__ = ["fetch_all_sources", "SOURCE_TRUST", "SOURCE_TIER_LABEL"]

_TIER_RANK = {"official": 3, "curated": 2, "aggregator": 1}


def _dedupe(jobs: list[Job]) -> list[Job]:
    """Keep the most trustworthy version of each job uid."""
    best: dict[str, Job] = {}
    for job in jobs:
        cur = best.get(job.uid)
        if cur is None:
            best[job.uid] = job
            continue
        new_rank = _TIER_RANK.get(job.source_tier, 0)
        cur_rank = _TIER_RANK.get(cur.source_tier, 0)
        if new_rank > cur_rank or (new_rank == cur_rank and len(job.description) > len(cur.description)):
            best[job.uid] = job
    return list(best.values())


def fetch_all_sources(cfg: Config) -> tuple[list[Job], list[SourceReport]]:
    """Fetch from every configured source concurrently. Never raises."""
    jobs: list[Job] = []
    reports: list[SourceReport] = []

    ats_jobs, ats_reports = fetch_ats(cfg)
    jobs.extend(ats_jobs)
    reports.extend(ats_reports)

    # Top-level feed tasks run in parallel too.
    feed_tasks: list[tuple[str, str, Callable[[], list[Job]]]] = []
    if cfg.sources.amazon:
        feed_tasks.append(("amazon", "official", lambda: fetch_amazon(cfg)))
    if cfg.sources.useastra:
        feed_tasks.append(("useastra", "curated", lambda: fetch_useastra(cfg)))
    for name, tier, fn, attr in FEEDS:
        if getattr(cfg.sources, attr, False):
            feed_tasks.append((name, tier, lambda f=fn: f(cfg)))

    def run_feed(name: str, tier: str, fn: Callable[[], list[Job]]) -> tuple[SourceReport, list[Job]]:
        start = time.monotonic()
        try:
            found = fn()
            rep = SourceReport(
                source=name, tier=tier, ok=True, fetched=len(found), kept=len(found),
                duration_ms=int((time.monotonic() - start) * 1000),
            )
            return rep, found
        except Exception as exc:
            rep = SourceReport(
                source=name, tier=tier, ok=False, error=str(exc)[:200],
                duration_ms=int((time.monotonic() - start) * 1000),
            )
            return rep, []

    if feed_tasks:
        with ThreadPoolExecutor(max_workers=min(8, len(feed_tasks))) as pool:
            futs = [pool.submit(run_feed, n, t, fn) for n, t, fn in feed_tasks]
            for fut in as_completed(futs):
                rep, found = fut.result()
                reports.append(rep)
                jobs.extend(found)

    reports.sort(key=lambda r: (r.source.split(":", 1)[0], r.source))
    jobs = _dedupe(jobs)
    return jobs, reports
