"""Command-line interface: `python -m internship_agent <command>`."""
from __future__ import annotations

import argparse
import importlib.util
import json
import logging
import sys
from pathlib import Path
from typing import Any

from . import __version__
from .config import Config, load_config
from .dashboard import write_dashboard
from .hackathons import build_hackathon_results, load_hackathon_results, write_hackathon_results
from .notify.digest import send_digest
from .notify.email import email_config_status, send_email
from .oss import build_oss_results, load_oss_results, write_oss_results
from .oss.enrich import build_proposal_draft
from .oss.state import (
    USER_STATUSES,
    list_tracked,
    load_state,
    set_user_status,
    state_counts,
)
from .pipeline import fetch_jobs, run_once
from .profile.builder import build_profile, load_profile
from .scoring.rank import score_jobs
from .storage import Store
from .textutil import utc_now, utc_now_iso


# --------------------------------------------------------------------------- #
# helpers
# --------------------------------------------------------------------------- #
def _reconfigure_stdio() -> None:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")  # type: ignore[attr-defined]
        except Exception:
            pass


def _setup_logging(cfg: Config, verbose: bool = False) -> None:
    root = logging.getLogger()
    if getattr(root, "_intern_agent_configured", False):
        return
    root.setLevel(logging.DEBUG if verbose else logging.INFO)
    fmt = logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s", "%H:%M:%S")
    sh = logging.StreamHandler(sys.stderr)
    sh.setFormatter(fmt)
    sh.setLevel(logging.DEBUG if verbose else logging.INFO)
    root.addHandler(sh)
    try:
        cfg.logs_dir.mkdir(parents=True, exist_ok=True)
        fh = logging.FileHandler(cfg.logs_dir / "agent.log", encoding="utf-8")
        fh.setFormatter(fmt)
        fh.setLevel(logging.DEBUG)
        root.addHandler(fh)
    except OSError:
        pass
    logging.getLogger("urllib3").setLevel(logging.WARNING)
    setattr(root, "_intern_agent_configured", True)


def _print_json(data: Any) -> None:
    print(json.dumps(data, indent=1, ensure_ascii=False, default=str))


# --------------------------------------------------------------------------- #
# commands
# --------------------------------------------------------------------------- #
def _cmd_run(cfg: Config, args: argparse.Namespace) -> int:
    offline = bool(getattr(args, "offline", False))
    summary = run_once(
        cfg,
        fetch=not (args.no_fetch or offline),
        refresh_profile=not (args.no_profile_refresh or offline),
        refresh_linkedin=not (args.no_linkedin_refresh or offline),
        send_email_flag=not args.no_email,
        dry_run=bool(args.dry_run),
        allow_public_scrape=not (args.no_public_scrape or offline),
        refresh_hackathons=bool(getattr(args, "refresh_hackathons", False)),
    )
    _print_json(summary)
    return 0


def _cmd_profile(cfg: Config, args: argparse.Namespace) -> int:
    offline = bool(args.offline)
    profile = build_profile(
        cfg,
        refresh_github=not (offline or args.no_github),
        refresh_linkedin=not (offline or args.no_linkedin),
        allow_public_scrape=not (offline or args.no_public_scrape),
    )
    out = {
        "profile_file": str(cfg.profile_path),
        "name": profile.name,
        "headline": profile.headline,
        "location": profile.location,
        "skills": profile.skills,
        "skill_count": len(profile.skills),
        "projects": [p.get("name") for p in profile.projects][:12],
        "project_count": len(profile.projects),
        "languages": profile.languages,
        "experience_lines": len(profile.experience),
        "education_lines": len(profile.education),
        "links": profile.links,
        "sources": profile.sources,
        "updated_at": profile.updated_at,
    }
    _print_json(out)
    if not profile.skills:
        print("\nNo skills detected yet. Add a LinkedIn export to data/inbox/ for better matches.")
    return 0


def _cmd_fetch(cfg: Config, args: argparse.Namespace) -> int:
    store = Store(cfg.db_path)
    try:
        reports, info = fetch_jobs(cfg, store)
    finally:
        store.close()
    failed = [{"source": r.source, "error": r.error} for r in reports if not r.ok]
    _print_json({"summary": info, "failed_sources": failed})
    return 0


def _cmd_score(cfg: Config, args: argparse.Namespace) -> int:
    profile = load_profile(cfg)
    if profile is None:
        print("No profile yet — run `python -m internship_agent profile` first.", file=sys.stderr)
        return 1
    store = Store(cfg.db_path)
    try:
        jobs = store.get_jobs(active_only=True)
        now = utc_now()
        matches = score_jobs(profile, jobs, cfg, now=now)
        store.save_matches(matches, utc_now_iso())
        oss_results = build_oss_results(cfg, profile, now=now, offline=True)
        write_oss_results(cfg, oss_results)
        hackathon_results = build_hackathon_results(cfg, profile, now=now, offline=True)
        write_hackathon_results(cfg, hackathon_results)
        write_dashboard(
            cfg, store, profile, reports=[], run_summary={"fetch": {"skipped": True}},
            now=now, oss_results=oss_results, hackathon_results=hackathon_results,
        )
        ranked = sorted((m for m in matches if m.eligible), key=lambda m: -m.score)
        jobs_by_uid = {j.uid: j for j in jobs}
        top = []
        for m in ranked[:10]:
            j = jobs_by_uid.get(m.job_uid)
            if not j:
                continue
            top.append({"score": m.score, "company": j.company, "title": j.title, "source": j.source, "remote": j.remote, "pay": m.pay_status})
        summary = {
            "jobs_scored": len(jobs),
            "eligible": len(ranked),
            "above_min_score": sum(1 for m in ranked if m.score >= cfg.scoring.min_match_score),
            "top": top,
        }
    finally:
        store.close()
    _print_json(summary)
    return 0


def _print_oss(results: dict[str, Any], limit: int) -> None:
    items = results.get("items") or []
    summary = results.get("summary") or {}
    live = (results.get("live_feeds") or {}).get("opire") or {}
    print(
        f"Paid open-source opportunities — {summary.get('eligible', len(items))} active matches; "
        f"{summary.get('inventory_total', summary.get('active', len(items)))} open in full inventory "
        f"(curated facts verified {results.get('catalog_verified_on', '?')}; "
        f"live Opire: {live.get('status', 'off')}"
        + (f", {live.get('count')} open" if live.get("count") else "")
        + ")"
    )
    feeds = results.get("live_feeds") or {}
    if feeds:
        feed_bits = [
            f"{name}: {info.get('status')}"
            + (f" ({info.get('count')})" if info.get("count") else "")
            for name, info in feeds.items()
            if isinstance(info, dict) and name != "opire"
        ]
        if feed_bits:
            print("Sources: " + " · ".join(feed_bits))
    settings = results.get("settings") or {}
    if settings.get("usd_inr_rate"):
        print(
            f"USD→INR estimates use an offline rate of {settings.get('usd_inr_rate')} "
            f"({settings.get('fx_rate_date', 'rate date n/a')}); original currency is always shown."
        )
    print("Ranked by personal fit, then expected-reward heuristic, then freshness. Verify pay/dates on the official page.")
    print("")
    if not items:
        print("No paid open-source opportunities matched yet. Run without --offline once to refresh live feeds.")
        return
    for i, it in enumerate(items[:limit], 1):
        b = it.get("breakdown") or {}
        print(f"{i:2d}. [{it.get('score', 0):5.1f}] {it.get('title', '')}")
        print(f"    {it.get('kind_label', it.get('kind', ''))} · {it.get('org', '')} · {it.get('status', '')}")
        print(f"    Pay: {it.get('pay_text', '')}")
        timing = it.get("deadline_text") or it.get("timeline") or it.get("weekly_hours") or ""
        if timing:
            print(f"    When: {timing}")
        print(
            "    Fit: "
            f"skills {b.get('skill', 0):.2f} · learning {b.get('learning', 0):.2f} · "
            f"money {b.get('money', 0):.2f} · speed {b.get('speed', 0):.2f} · access {b.get('access', 0):.2f}"
        )
        for r in (it.get("reasons") or [])[:4]:
            print(f"    - {r}")
        reqs = it.get("requirements") or []
        if reqs:
            print(f"    Requirements: {'; '.join(str(r) for r in reqs[:3])}")
        caveats = it.get("caveats") or []
        if caveats:
            print(f"    Caveats: {'; '.join(str(c) for c in caveats)}")
        print(f"    Apply/info: {it.get('apply_url') or it.get('url', '')}")
        print("")
    remaining = len(items) - limit
    if remaining > 0:
        print(f"… {remaining} more in data/oss_matches.json (use --limit {len(items)} or --json).")


def _find_paid_item(cfg: Config, item_id: str) -> dict[str, Any] | None:
    """Find a cached inventory item by id or dedupe key (local, no network)."""
    wanted = str(item_id or "").strip()
    if not wanted:
        return None
    candidates: list[dict[str, Any]] = []
    results = load_oss_results(cfg)
    if results:
        candidates.extend(x for x in (results.get("items") or []) if isinstance(x, dict))
        candidates.extend(x for x in (results.get("inventory") or []) if isinstance(x, dict))
    snapshot = Path(cfg.paid_projects_inventory_path)
    if snapshot.exists():
        try:
            snap = json.loads(snapshot.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            snap = {}
        candidates.extend(x for x in (snap.get("items") or []) if isinstance(x, dict))
    for row in candidates:
        if wanted in {str(row.get("id") or ""), str(row.get("dedupe_key") or "")}:
            return row
    return None


def _cmd_oss(cfg: Config, args: argparse.Namespace) -> int:
    # ---- local workflow actions (no network) -------------------------------
    if getattr(args, "list_tracked", False):
        wanted = getattr(args, "status_filter", None)
        try:
            rows = list_tracked(cfg, status=wanted)
        except ValueError as exc:
            print(str(exc), file=sys.stderr)
            return 2
        if args.json:
            _print_json({"statuses": list(USER_STATUSES), "count": len(rows), "items": rows})
        else:
            if not rows:
                print("No tracked paid projects yet. Run `python -X utf8 -m internship_agent oss` first.")
            for row in rows:
                print(
                    f"[{row.get('status_label', row.get('user_status', 'new'))}] {row.get('title') or row.get('id')} "
                    f"— {row.get('org') or ''} · {row.get('url') or ''}"
                )
        return 0
    if getattr(args, "set_status", None):
        item_id, status = args.set_status
        try:
            entry = set_user_status(cfg, item_id, status, note=str(getattr(args, "note", "") or ""))
        except ValueError as exc:
            print(str(exc), file=sys.stderr)
            return 2
        if args.json:
            _print_json(entry)
        else:
            print(f"{entry.get('id') or entry.get('key')}: {entry.get('status_label')}")
            if entry.get("url"):
                print(f"  {entry.get('url')}")
        return 0
    if getattr(args, "draft", None):
        item = _find_paid_item(cfg, args.draft)
        if item is None:
            print(f"No cached paid project matches {args.draft!r}. Run `oss` first or pass an id from the inventory.", file=sys.stderr)
            return 1
        draft = build_proposal_draft(item)
        if args.json:
            _print_json({"id": item.get("id"), "title": item.get("title"), "draft": draft})
        else:
            print(draft)
        return 0

    profile = load_profile(cfg)
    if profile is None:
        print("No profile yet — run `python -m internship_agent profile` first.", file=sys.stderr)
        return 1
    results = build_oss_results(cfg, profile, offline=bool(args.offline))
    write_oss_results(cfg, results)
    source_key = "inventory" if getattr(args, "inventory", False) else "items"
    items = list(results.get(source_key) or [])
    if args.kind:
        items = [it for it in items if it.get("kind") == args.kind]
    if args.live:
        items = [it for it in items if it.get("live")]
    limit = int(args.limit) if args.limit is not None else int(cfg.paid_oss.cli_items)
    if args.json:
        out = dict(results)
        out["items"] = items[:limit] if limit >= 0 else items
        _print_json(out)
    else:
        filtered = dict(results)
        filtered["items"] = items
        _print_oss(filtered, limit)
        inv_total = int(results.get("inventory_total") or 0)
        if inv_total:
            print(
                f"Full open inventory: {inv_total} item(s) · local snapshot {cfg.paid_projects_inventory_path} "
                f"(gitignored) · dashboard embeds up to {cfg.paid_oss.max_inventory_items} with pagination, filters and JSON/CSV export."
            )
    return 0


def _cmd_digest(cfg: Config, args: argparse.Namespace) -> int:
    profile = load_profile(cfg)
    if profile is None:
        print("No profile yet — run `python -m internship_agent profile` first.", file=sys.stderr)
        return 1
    store = Store(cfg.db_path)
    try:
        result = send_digest(cfg, store, profile, dry_run=bool(args.dry_run), limit=args.limit)
    finally:
        store.close()
    _print_json(result)
    return 0


def _cmd_dashboard(cfg: Config, args: argparse.Namespace) -> int:
    profile = load_profile(cfg)
    if profile is None:
        print("No profile yet — run `python -m internship_agent profile` first.", file=sys.stderr)
        return 1
    now = utc_now()
    offline = bool(getattr(args, "offline", False))
    oss_results = build_oss_results(cfg, profile, now=now, offline=offline)
    write_oss_results(cfg, oss_results)
    hackathon_results = build_hackathon_results(
        cfg, profile, now=now, offline=offline,
        force_refresh=bool(getattr(args, "refresh_hackathons", False)),
    )
    write_hackathon_results(cfg, hackathon_results)
    store = Store(cfg.db_path)
    try:
        result = write_dashboard(
            cfg, store, profile, reports=[], run_summary={"fetch": {"skipped": True}},
            now=now, oss_results=oss_results, hackathon_results=hackathon_results,
        )
    finally:
        store.close()
    _print_json(result)
    return 0


def _print_hackathons(results: dict[str, Any], limit: int) -> None:
    items = results.get("items") or []
    summary = results.get("summary") or {}
    home = (results.get("home") or {}).get("label") or "India"
    settings = results.get("settings") or {}
    fee_policy = settings.get("fee_policy", "free_only")
    if fee_policy == "free_only":
        fee_line = f"{summary.get('free', 0)} free (explicitly labelled Free only)"
    else:
        fee_line = (
            f"{summary.get('free', 0)} free · {summary.get('paid', 0)} paid · "
            f"{summary.get('fee_unknown', 0)} fee not stated"
        )
    print(
        f"Upcoming hackathons — {len(items)} shown (best fit + near you) of {summary.get('eligible', len(items))} eligible "
        f"({summary.get('near', 0)} near {home} · {summary.get('online', 0)} online · {fee_line})"
    )
    hidden = (
        f"{summary.get('hidden_paid', 0)} paid + {summary.get('hidden_fee_unknown', 0)} fee-not-stated hidden by free_only; "
        f"{summary.get('hidden_eligibility', 0)} explicit eligibility mismatches hidden"
    )
    print(f"Policy: {hidden}.")
    print("Facts come from public source listings — verify dates, fee, venue and eligibility on the official page.")
    print("")
    if not items:
        print("No upcoming hackathons matched yet. Run without --offline once to refresh the listings.")
        return
    for i, it in enumerate(items[:limit], 1):
        print(f"{i:2d}. [{it.get('score', 0):5.1f}] {it.get('title', '')}  ({it.get('source_label') or it.get('source', '')})")
        if it.get("prize_text"):
            print(f"    Prize: {it.get('prize_text')}")
        fee = it.get("cost_text") or it.get("cost_label", "Fee not stated")
        print(f"    {it.get('mode_label', '')} · {it.get('near_label', '')} · {fee}")
        status = it.get("status_label") or ""
        dates = it.get("date_text") or ""
        when = status + (f" · {dates}" if dates and dates not in status else "")
        if when:
            print(f"    When: {when}")
        if it.get("eligibility_note"):
            print(f"    Eligibility: {it.get('eligibility_note')}")
        for reason in (it.get("reasons") or [])[:4]:
            print(f"    - {reason}")
        caveats = it.get("caveats") or []
        if caveats:
            print(f"    Caveats: {'; '.join(caveats[:3])}")
        print(f"    Open: {it.get('apply_url') or it.get('url', '')}")
        print("")
    remaining = len(items) - limit
    if remaining > 0:
        print(f"… {remaining} more in data/hackathons_matches.json (use --limit {len(items)} or --json).")


def _cmd_hackathons(cfg: Config, args: argparse.Namespace) -> int:
    profile = load_profile(cfg)
    if profile is None:
        print("No profile yet — run `python -m internship_agent profile` first.", file=sys.stderr)
        return 1
    results = build_hackathon_results(
        cfg, profile, offline=bool(args.offline),
        force_refresh=bool(getattr(args, "refresh", False)),
    )
    write_hackathon_results(cfg, results)
    items = list(results.get("items") or [])
    if args.mode:
        items = [it for it in items if it.get("mode") == args.mode]
    if args.cost:
        items = [it for it in items if it.get("cost") == args.cost]
    if args.near:
        items = [it for it in items if it.get("near_me")]
    limit = int(args.limit) if args.limit is not None else int(cfg.hackathons.cli_items)
    if args.json:
        out = dict(results)
        out["items"] = items[:limit] if limit >= 0 else items
        _print_json(out)
    else:
        filtered = dict(results)
        filtered["items"] = items
        if args.mode or args.cost or args.near:
            summary = dict(results.get("summary") or {})
            summary["shown"] = len(items)
            filtered["summary"] = summary
        _print_hackathons(filtered, limit)
    return 0


def _cmd_web(cfg: Config, args: argparse.Namespace) -> int:
    from .web import serve_dashboard

    serve_dashboard(cfg, host=args.host, port=args.port)
    return 0


def _cmd_test_email(cfg: Config, args: argparse.Namespace) -> int:
    subject = "Internship Agent — test email"
    text = (
        "This is a test email from your Internship Agent.\n\n"
        "If you received this, email alerts are configured correctly.\n"
        "Digests arrive twice daily and include only new, verified matches.\n"
    )
    html = (
        '<div style="font-family:Arial,sans-serif;font-size:14px;line-height:1.6;color:#222;">'
        "<h2 style=\"font-family:Georgia,serif;\">Internship Agent — test email</h2>"
        "<p>If you received this, email alerts are configured correctly.</p>"
        "<p>Digests arrive twice daily and include only new, verified matches.</p>"
        "</div>"
    )
    res = send_email(subject, html, text)
    _print_json({"status": res.status, "detail": res.detail, "config": email_config_status()})
    return 0 if res.status.startswith("sent_") else 2


def _cmd_status(cfg: Config, args: argparse.Namespace) -> int:
    store = Store(cfg.db_path)
    try:
        stats = store.stats(cfg.scoring.notify_min_score)
        recent = store.recent_runs(3)
    finally:
        store.close()
    profile = load_profile(cfg)
    ec = email_config_status()
    oss = load_oss_results(cfg)
    hackathons = load_hackathon_results(cfg)
    out = {
        "version": __version__,
        "base_dir": str(cfg.base_dir),
        "data_dir": str(cfg.data_dir),
        "profile": {
            "exists": profile is not None,
            "name": profile.name if profile else "",
            "skills": len(profile.skills) if profile else 0,
            "projects": len(profile.projects) if profile else 0,
            "sources": profile.sources if profile else {},
        },
        "stats": stats,
        "recent_runs": recent,
        "email": {
            "configured": bool(ec["smtp_configured"] or ec["resend_configured"]),
            "smtp": ec["smtp_configured"],
            "resend": ec["resend_configured"],
            "mail_to": ec["mail_to"],
        },
        "embeddings": {
            "mode": cfg.embeddings.mode,
            "sentence_transformers_installed": importlib.util.find_spec("sentence_transformers") is not None,
        },
        "llm": {"enabled": cfg.llm.enabled, "model_present": cfg.llm_model_path.exists()},
        "sources": {
            "greenhouse_boards": len(cfg.sources.greenhouse),
            "lever_boards": len(cfg.sources.lever),
            "ashby_boards": len(cfg.sources.ashby),
            "feeds": [n for n in ("amazon", "remotive", "arbeitnow", "remoteok", "weworkremotely", "himalayas", "jobicy", "workingnomads") if getattr(cfg.sources, n, False)],
        },
        "eligibility": {
            "degree": cfg.eligibility.degree,
            "year_of_study": cfg.eligibility.year_of_study,
            "graduation_year": cfg.eligibility.graduation_year,
            "year_gate": cfg.eligibility.year_gate,
            "degree_gate": cfg.eligibility.degree_gate,
            "flag_prior_experience": cfg.eligibility.flag_prior_experience,
            "flag_cgpa_cutoff": cfg.eligibility.flag_cgpa_cutoff,
        },
        "thresholds": {
            "min_match_score": cfg.scoring.min_match_score,
            "notify_min_score": cfg.scoring.notify_min_score,
            "prefer_remote": cfg.preferences.prefer_remote,
            "unpaid_only_reputable": cfg.preferences.unpaid_only_reputable,
        },
        "paid_oss": {
            "enabled": cfg.paid_oss.enabled,
            "summary": (oss or {}).get("summary") or {},
            "live_feeds": (oss or {}).get("live_feeds") or {},
            "tracked": state_counts(load_state(cfg)),
            "results_file": str(cfg.oss_matches_path),
            "inventory_file": str(cfg.paid_projects_inventory_path),
            "inventory_exists": Path(cfg.paid_projects_inventory_path).exists(),
            "cache_file": str(cfg.paid_projects_cache_path),
            "state_file": str(cfg.paid_projects_state_path),
            "algora_import_dir": str(cfg.algora_import_dir),
            "fx": {
                "usd_inr_rate": cfg.paid_oss.usd_inr_rate,
                "fx_rate_date": cfg.paid_oss.fx_rate_date,
                "note": cfg.paid_oss.fx_rate_note,
            },
            "source_toggles": {
                name: bool(getattr(cfg.paid_oss, name, False))
                for name in (
                    "opire", "superteam", "cantina", "code4rena", "sherlock",
                    "bugcrowd", "immunefi", "algora_legacy",
                )
            },
        },
        "hackathons": {
            "enabled": cfg.hackathons.enabled,
            "home": (hackathons or {}).get("home") or {},
            "summary": (hackathons or {}).get("summary") or {},
            "sources": (hackathons or {}).get("sources") or {},
            "results_file": str(cfg.hackathons_matches_path),
        },
        "docs": {"index_exists": (cfg.docs_dir / "index.html").exists(), "docs_dir": str(cfg.docs_dir)},
    }
    _print_json(out)
    return 0


# --------------------------------------------------------------------------- #
# parser
# --------------------------------------------------------------------------- #
def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="internship-agent",
        description="Zero-cost, offline-capable internship matcher built from your GitHub + LinkedIn profile.",
    )
    p.add_argument("--version", action="version", version=f"internship-agent {__version__}")
    p.add_argument("--config", default=None, help="path to config.toml (default: ./config.toml)")
    p.add_argument("-v", "--verbose", action="store_true", help="debug logging")
    sub = p.add_subparsers(dest="command", required=True)

    sp = sub.add_parser("run", help="full pipeline: profile -> fetch jobs -> score -> digest -> dashboard")
    sp.add_argument("--no-fetch", action="store_true", help="skip fetching new jobs (use cached jobs)")
    sp.add_argument("--no-email", action="store_true", help="do not build/send the email digest")
    sp.add_argument("--dry-run", action="store_true", help="write digest preview to data/outbox, do not send email")
    sp.add_argument("--no-profile-refresh", action="store_true", help="use cached data/profile.json")
    sp.add_argument("--no-linkedin-refresh", action="store_true", help="skip LinkedIn inbox/public refresh")
    sp.add_argument("--no-public-scrape", action="store_true", help="skip best-effort LinkedIn public URL fetch")
    sp.add_argument("--offline", action="store_true", help="no network at all: cached profile + cached jobs")
    sp.add_argument("--refresh-hackathons", action="store_true", help="re-fetch hackathon sources now instead of waiting for the weekly refresh")
    sp.set_defaults(func=_cmd_run)

    sp = sub.add_parser("profile", help="build/refresh data/profile.json from GitHub + LinkedIn export")
    sp.add_argument("--offline", action="store_true", help="use cached GitHub data and local inbox only")
    sp.add_argument("--no-github", action="store_true", help="do not fetch GitHub live")
    sp.add_argument("--no-linkedin", action="store_true", help="do not read inbox / fetch LinkedIn")
    sp.add_argument("--no-public-scrape", action="store_true", help="skip best-effort LinkedIn public URL fetch")
    sp.set_defaults(func=_cmd_profile)

    sp = sub.add_parser("fetch", help="fetch jobs from all sources and store them (no scoring)")
    sp.set_defaults(func=_cmd_fetch)

    sp = sub.add_parser("score", help="re-score cached jobs + rebuild dashboard")
    sp.set_defaults(func=_cmd_score)

    sp = sub.add_parser("oss", help="rank paid open-source + paid-project opportunities by personal fit")
    sp.add_argument("--offline", action="store_true", help="use cached sources only (no network)")
    sp.add_argument("--refresh", action="store_true", help="manually refresh every enabled paid-project source now (same as online default)")
    sp.add_argument("--kind", choices=["mentorship", "bounty", "fellowship", "sponsored_project", "hackathon"], default=None,
                    help="only show one opportunity type")
    sp.add_argument("--live", action="store_true", help="only show live fetched projects")
    sp.add_argument("--limit", type=int, default=None, help="max items to print")
    sp.add_argument("--json", action="store_true", help="print full JSON")
    sp.add_argument("--inventory", action="store_true", help="print the full open inventory instead of only the personal top picks")
    sp.add_argument("--set-status", nargs=2, metavar=("ITEM_ID", "STATUS"), default=None,
                    help=f"save local status for an item ({'|'.join(USER_STATUSES)})")
    sp.add_argument("--note", default="", help="optional note to save with --set-status")
    sp.add_argument("--list-tracked", action="store_true", help="list locally tracked paid projects and their statuses")
    sp.add_argument(
        "--status-filter",
        default=None,
        help="filter --list-tracked by status (new, saved, ignored, applied, submitted, won_paid, lost_closed; common aliases like won/paid/closed accepted)",
    )
    sp.add_argument("--draft", metavar="ITEM_ID", default=None, help="print a short proposal comment draft (never posts it)")
    sp.set_defaults(func=_cmd_oss)

    sp = sub.add_parser("hackathons", help="upcoming free hackathons from Devpost, Devfolio, MLH, Unstop, DoraHacks, HackerEarth, Hack2skill, Kaggle and curated tech fests")
    sp.add_argument("--offline", action="store_true", help="use cached listings only (no network)")
    sp.add_argument("--refresh", "--refresh-hackathons", dest="refresh", action="store_true", help="ignore the weekly cache and re-fetch sources now")
    sp.add_argument("--near", action="store_true", help="only in-person/hybrid events near your saved home base")
    sp.add_argument("--mode", choices=["online", "offline", "hybrid", "unknown"], default=None, help="only this format")
    sp.add_argument("--cost", choices=["free", "paid", "unknown"], default=None, help="only this fee status")
    sp.add_argument("--limit", type=int, default=None, help="max items to print")
    sp.add_argument("--json", action="store_true", help="print full JSON")
    sp.set_defaults(func=_cmd_hackathons)

    sp = sub.add_parser("digest", help="send the digest for unnotified matches (or --dry-run)")
    sp.add_argument("--dry-run", action="store_true", help="write preview only, do not send")
    sp.add_argument("--limit", type=int, default=None, help="max matches in this digest")
    sp.set_defaults(func=_cmd_digest)

    sp = sub.add_parser("dashboard", help="rebuild docs/index.html from the database + paid OSS + hackathons")
    sp.add_argument("--offline", action="store_true", help="use cached paid-OSS and hackathon listings only")
    sp.add_argument("--refresh-hackathons", action="store_true", help="re-fetch hackathon sources now instead of waiting for the weekly refresh")
    sp.set_defaults(func=_cmd_dashboard)

    sp = sub.add_parser("web", help="serve the dashboard locally")
    sp.add_argument("--host", default=None)
    sp.add_argument("--port", type=int, default=None)
    sp.set_defaults(func=_cmd_web)

    sp = sub.add_parser("test-email", help="send a test email to confirm credentials")
    sp.set_defaults(func=_cmd_test_email)

    sp = sub.add_parser("status", help="show profile, database, email and source status")
    sp.set_defaults(func=_cmd_status)

    return p


def main(argv: list[str] | None = None) -> int:
    _reconfigure_stdio()
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        cfg = load_config(args.config)
    except Exception as exc:
        print(f"Failed to load config: {exc}", file=sys.stderr)
        return 2
    _setup_logging(cfg, verbose=bool(args.verbose))
    try:
        return int(args.func(cfg, args) or 0)
    except KeyboardInterrupt:
        return 130
    except Exception as exc:
        logging.getLogger("internship_agent.cli").error("Command failed: %s", exc, exc_info=bool(args.verbose))
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
