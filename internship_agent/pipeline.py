"""Pipeline orchestration: profile -> fetch -> score -> digest -> dashboard."""
from __future__ import annotations

import logging
from datetime import datetime, timedelta
from typing import Any

from .config import Config
from .dashboard import write_dashboard
from .hackathons import build_hackathon_results, write_hackathon_results
from .models import SourceReport
from .notify.digest import send_digest
from .oss import build_oss_results, write_oss_results
from .profile.builder import load_or_build_profile
from .scoring.rank import score_jobs
from .sources import fetch_all_sources
from .storage import Store
from .textutil import to_iso, utc_now

log = logging.getLogger(__name__)

STALE_AFTER_DAYS = 7


def fetch_jobs(cfg: Config, store: Store, now: datetime | None = None) -> tuple[list[SourceReport], dict[str, Any]]:
    """Fetch all sources, upsert into SQLite, expire jobs not seen for a week."""
    now = now or utc_now()
    fetch_start = to_iso(now)
    jobs, reports = fetch_all_sources(cfg)
    info = store.upsert_jobs(jobs, fetch_start)
    ok = [r for r in reports if r.ok]
    if ok:
        # Jobs missing from a source that answered this run are closed right away;
        # jobs from failed sources stay active for up to STALE_AFTER_DAYS.
        closed_from_ok = store.deactivate_missing_for_sources(
            fetch_start, [r.source for r in ok]
        )
        stale_before = to_iso(now - timedelta(days=STALE_AFTER_DAYS))
        closed_stale = store.deactivate_missing(stale_before)
        info["deactivated"] = closed_from_ok + closed_stale
    else:
        info["deactivated"] = 0
        log.warning("No source succeeded — keeping all cached jobs (offline mode)")
    info["jobs_fetched"] = len(jobs)
    info["sources_ok"] = len(ok)
    info["sources_total"] = len(reports)
    return reports, info


def run_once(
    cfg: Config,
    *,
    fetch: bool = True,
    refresh_profile: bool = True,
    refresh_linkedin: bool = True,
    send_email_flag: bool = True,
    dry_run: bool = False,
    allow_public_scrape: bool = True,
    refresh_hackathons: bool = False,
    now: datetime | None = None,
) -> dict[str, Any]:
    """Run the full pipeline once. Returns a JSON-serialisable summary."""
    now = now or utc_now()
    started_iso = to_iso(now)
    store = Store(cfg.db_path)
    run_id = store.start_run(started_iso)
    summary: dict[str, Any] = {}

    try:
        # 1) profile ---------------------------------------------------------
        profile = load_or_build_profile(
            cfg,
            refresh=refresh_profile,
            refresh_linkedin=refresh_linkedin,
            allow_public_scrape=allow_public_scrape and refresh_profile,
        )
        gh = (profile.sources or {}).get("github") or {}
        li = (profile.sources or {}).get("linkedin") or {}
        summary["profile"] = {
            "name": profile.name,
            "skills": len(profile.skills),
            "projects": len(profile.projects),
            "github": gh.get("status", ""),
            "linkedin": li.get("source") if li.get("status") == "ok" else li.get("status", "missing"),
        }

        # 2) fetch jobs ------------------------------------------------------
        reports: list[SourceReport] = []
        if fetch:
            reports, fetch_info = fetch_jobs(cfg, store, now)
            summary["fetch"] = fetch_info
        else:
            summary["fetch"] = {"skipped": True}

        # 3) score cached active jobs ----------------------------------------
        score_now = utc_now()
        active_jobs = store.get_jobs(active_only=True)
        matches = score_jobs(profile, active_jobs, cfg, now=score_now)
        store.save_matches(matches, to_iso(score_now))
        eligible = [m for m in matches if m.eligible]
        above = [m for m in eligible if m.score >= cfg.scoring.min_match_score]
        gates: dict[str, int] = {}
        for m in matches:
            if m.eligible:
                continue
            gate = (m.breakdown or {}).get("gate")
            if gate:
                gates[str(gate)] = gates.get(str(gate), 0) + 1
        summary["score"] = {
            "jobs_scored": len(active_jobs),
            "eligible": len(eligible),
            "shown": len(above),
            "top_score": max((m.score for m in above), default=0.0),
            "filtered_by_gate": gates,
            "year_filtered_out": int(gates.get("year_of_study") or 0),
            "degree_filtered_out": int(gates.get("degree") or 0),
        }

        # 3b) paid open-source opportunities (curated + live bounties) ------
        oss_results = build_oss_results(cfg, profile, now=score_now, offline=not fetch)
        write_oss_results(cfg, oss_results)
        oss_summary = oss_results.get("summary") or {}
        summary["paid_oss"] = {
            "enabled": bool(oss_results.get("enabled", True)),
            "eligible": oss_summary.get("eligible", 0),
            "shown": oss_summary.get("shown", 0),
            "inventory_total": oss_summary.get("inventory_total", 0),
            "inventory_shown": oss_summary.get("inventory_shown", 0),
            "by_source": oss_summary.get("by_source") or {},
            "by_category": oss_summary.get("by_category") or {},
            "live_active": oss_summary.get("live_active", 0),
            "live_feeds": oss_results.get("live_feeds") or {},
            "inventory_file": str(cfg.paid_projects_inventory_path),
        }

        # 3c) hackathons from trusted public listings (dashboard section) ----
        hackathon_results = build_hackathon_results(
            cfg, profile, now=score_now, offline=not fetch,
            force_refresh=bool(refresh_hackathons),
        )
        write_hackathon_results(cfg, hackathon_results)
        hack_summary = hackathon_results.get("summary") or {}
        summary["hackathons"] = {
            "enabled": bool(hackathon_results.get("enabled", True)),
            "fetched": hack_summary.get("fetched", 0),
            "eligible": hack_summary.get("eligible", 0),
            "shown": hack_summary.get("shown", 0),
            "near": hack_summary.get("near", 0),
            "hidden_paid": hack_summary.get("hidden_paid", 0),
            "hidden_fee_unknown": hack_summary.get("hidden_fee_unknown", 0),
            "hidden_eligibility": hack_summary.get("hidden_eligibility", 0),
            "sources": hackathon_results.get("sources") or {},
        }

        # 4) digest ----------------------------------------------------------
        if send_email_flag or dry_run:
            digest_result = send_digest(
                cfg, store, profile, dry_run=dry_run, now=score_now,
                oss_results=oss_results, hackathon_results=hackathon_results,
            )
        else:
            digest_result = {"status": "skipped"}
        summary["digest"] = digest_result

        # 5) dashboard -------------------------------------------------------
        dash = write_dashboard(
            cfg, store, profile, reports, summary, score_now,
            oss_results=oss_results, hackathon_results=hackathon_results,
        )
        summary["dashboard"] = dash

        store.finish_run(run_id, "ok", summary, to_iso(utc_now()))
        return summary
    except Exception as exc:
        log.exception("Pipeline run failed: %s", exc)
        store.finish_run(run_id, "error", {"error": str(exc)[:500]}, to_iso(utc_now()))
        raise
    finally:
        store.close()
