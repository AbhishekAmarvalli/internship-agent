"""Static dashboard generation: docs/index.html + matches.js + matches.json."""
from __future__ import annotations

import base64
import json
import logging
from datetime import datetime
from functools import lru_cache
from pathlib import Path
from typing import Any

from .config import Config
from .dashboard_template import INDEX_HTML
from .hackathons import build_hackathon_results, load_hackathon_results
from .models import Profile, SourceReport
from .notify.digest import dedupe_matches
from .oss import build_oss_results, load_oss_results
from .storage import Store
from .taxonomy import year_label
from .textutil import to_iso, utc_now

log = logging.getLogger(__name__)

_FONT_DIR = Path(__file__).resolve().parent / "assets" / "fonts"
_EMBEDDED_FONTS = (
    ("Newsreader", "newsreader-latin.woff2", "400 600"),
    ("Inter", "inter-latin.woff2", "400 600"),
)


@lru_cache(maxsize=1)
def _embedded_font_css() -> str:
    """Return @font-face CSS with the local WOFF2 fonts embedded as data URIs.

    The dashboard is published as a standalone static page, so it must not call
    a font CDN. Every requested face is inlined; missing files are skipped so
    the page still falls back to system fonts instead of breaking.
    """
    faces: list[str] = []
    for family, filename, weight in _EMBEDDED_FONTS:
        path = _FONT_DIR / filename
        if not path.is_file():
            log.warning("Embedded dashboard font missing: %s", path)
            continue
        encoded = base64.b64encode(path.read_bytes()).decode("ascii")
        faces.append(
            "@font-face { "
            f'font-family: "{family}"; '
            "font-style: normal; "
            f"font-weight: {weight}; "
            "font-display: swap; "
            f'src: url("data:font/woff2;base64,{encoded}") format("woff2"); '
            "}"
        )
    return "\n  ".join(faces)


def _render_index_html() -> str:
    return INDEX_HTML.replace("/*__EMBEDDED_FONTS__*/", _embedded_font_css())


CAREER_LINKS: list[dict[str, str]] = [
    {"name": "Google", "url": "https://www.google.com/about/careers/applications/jobs/results/?q=intern&hl=en"},
    {"name": "Microsoft", "url": "https://jobs.careers.microsoft.com/global/en/search?q=intern"},
    {"name": "Amazon", "url": "https://www.amazon.jobs/en/search?base_query=intern"},
    {"name": "Meta", "url": "https://www.metacareers.com/jobs"},
    {"name": "Apple", "url": "https://jobs.apple.com/en-us/search?search=intern"},
    {"name": "Netflix", "url": "https://explore.jobs.netflix.net/careers"},
    {"name": "NVIDIA", "url": "https://nvidia.wd5.myworkdayjobs.com/NVIDIAExternalCareerSite"},
    {"name": "Stripe", "url": "https://stripe.com/jobs/search?q=intern"},
    {"name": "Databricks", "url": "https://www.databricks.com/company/careers/university-recruiting"},
    {"name": "OpenAI", "url": "https://jobs.ashbyhq.com/openai"},
    {"name": "Adobe", "url": "https://careers.adobe.com/us/en/search-results?keywords=intern"},
    {"name": "Salesforce", "url": "https://salesforce.wd12.myworkdayjobs.com/External_Career_Site"},
    {"name": "Uber", "url": "https://www.uber.com/us/en/careers/list/?query=intern"},
    {"name": "Goldman Sachs", "url": "https://www.goldmansachs.com/careers/students/programs"},
    {"name": "JPMorganChase", "url": "https://careers.jpmorgan.com/global/en/students/programs"},
    {"name": "Palantir", "url": "https://jobs.lever.co/palantir"},
]


def _compact_match(m: dict[str, Any]) -> dict[str, Any]:
    b = m.get("breakdown") or {}
    return {
        "uid": m.get("job_uid"),
        "score": round(float(m.get("score") or 0), 1),
        "title": m.get("title") or "",
        "company": b.get("canonical_company") or m.get("company") or "",
        "companyRaw": m.get("company") or "",
        "location": m.get("location") or "",
        "remote": bool(m.get("remote")),
        "url": m.get("apply_url") or m.get("url") or "",
        "source": m.get("source") or "",
        "tier": m.get("source_tier") or "",
        "pay": m.get("pay_status") or "unknown",
        "salary": m.get("salary") or b.get("pay_evidence") or "",
        "posted": m.get("posted_at"),
        "firstSeen": m.get("first_seen"),
        "reasons": m.get("reasons") or [],
        "gaps": m.get("gaps") or [],
        "reputable": float(b.get("reputation") or 0) >= 0.8,
        "yearFit": b.get("year_fit") or "off",
        "yearLabel": b.get("year_label") or "",
        "yearReason": b.get("year_reason") or "",
        "yearEvidence": b.get("year_evidence") or "",
        "priorExperience": bool(b.get("prior_experience_flag")),
        "cgpaCutoff": bool(b.get("cgpa_cutoff_flag")),
        "caveats": b.get("eligibility_caveats") or [],
        "breakdown": {
            "skill": b.get("skill"),
            "semantic": b.get("semantic"),
            "role": b.get("role"),
            "trust": b.get("trust"),
            "reputation": b.get("reputation"),
            "freshness": b.get("freshness"),
            "matched_skills": b.get("matched_skills") or [],
            "soft_flags": b.get("soft_flags") or [],
            "semantic_backend": b.get("semantic_backend") or "tfidf",
            "reputation_label": b.get("reputation_label") or "",
            "canonical_company": b.get("canonical_company") or "",
            "llm_note": b.get("llm_note") or "",
            "prior_experience_evidence": b.get("prior_experience_evidence") or "",
            "cgpa_cutoff_evidence": b.get("cgpa_cutoff_evidence") or "",
        },
    }


def _clean_links(links: dict[str, str]) -> dict[str, str]:
    out: dict[str, str] = {}
    for k, v in (links or {}).items():
        v = (v or "").strip()
        if not v:
            continue
        if k in {"website", "homepage"} and not v.startswith(("http://", "https://")):
            v = "https://" + v
        out[k] = v
    return out


def build_dashboard_data(
    cfg: Config,
    store: Store,
    profile: Profile,
    reports: list[SourceReport] | None,
    run_summary: dict[str, Any] | None,
    now: datetime,
    *,
    oss_results: dict[str, Any] | None = None,
    hackathon_results: dict[str, Any] | None = None,
) -> dict[str, Any]:
    reports = reports or []
    raw = store.get_matches(min_score=cfg.scoring.min_match_score, eligible_only=True)
    picked = dedupe_matches(raw, limit=cfg.scoring.max_dashboard_items)
    matches = [_compact_match(m) for m in picked]

    if oss_results is None:
        oss_results = load_oss_results(cfg)
    if oss_results is None and cfg.paid_oss.enabled:
        # No cached paid-OSS result yet: build offline so dashboard never blocks on the network.
        oss_results = build_oss_results(cfg, profile, now=now, offline=True)
    oss_items = (oss_results or {}).get("items") or []
    oss_inventory = (oss_results or {}).get("inventory") or []
    oss_summary = (oss_results or {}).get("summary") or {}
    if oss_results is not None:
        # Keep the public data file small: top cards honour max_dashboard_items;
        # the full inventory table embeds at most max_inventory_items rows.
        oss_results = dict(oss_results)
        oss_results["items"] = list(oss_items)[: max(0, int(cfg.paid_oss.max_dashboard_items))]
        oss_results["inventory"] = list(oss_inventory)[: max(0, int(cfg.paid_oss.max_inventory_items))]
        oss_results["inventory_total"] = int(
            (oss_results.get("inventory_total") or oss_summary.get("inventory_total") or len(oss_inventory))
        )
        settings = dict(oss_results.get("settings") or {})
        defaults = {
            "inventory_page_size": cfg.paid_oss.inventory_page_size,
            "max_inventory_items": cfg.paid_oss.max_inventory_items,
            "freshness_days": cfg.paid_oss.freshness_days,
            "usd_inr_rate": cfg.paid_oss.usd_inr_rate,
            "fx_rate_date": cfg.paid_oss.fx_rate_date,
            "fx_rate_note": cfg.paid_oss.fx_rate_note,
        }
        for key, value in defaults.items():
            settings.setdefault(key, value)
        oss_results["settings"] = settings
        oss_items = oss_results["items"]
        oss_inventory = oss_results["inventory"]

    if hackathon_results is None:
        hackathon_results = load_hackathon_results(cfg)
    if hackathon_results is None and cfg.hackathons.enabled:
        # No cached hackathon result yet: build offline from cache so the dashboard never blocks.
        hackathon_results = build_hackathon_results(cfg, profile, now=now, offline=True)
    hackathon_items = list((hackathon_results or {}).get("items") or [])
    hackathon_summary = (hackathon_results or {}).get("summary") or {}
    if hackathon_results is not None:
        hackathon_results = dict(hackathon_results)
        hackathon_results["items"] = hackathon_items

    base_stats = store.stats(cfg.scoring.notify_min_score)
    try:
        gate_counts = store.gate_counts()
    except Exception:
        gate_counts = {}
    ok_reports = [r for r in reports if r.ok]
    failed = [r for r in reports if not r.ok]
    fetch = (run_summary or {}).get("fetch") or {}

    li = (profile.sources or {}).get("linkedin") or {}
    gh = (profile.sources or {}).get("github") or {}
    if li.get("source") == "inbox":
        li_note = f"{li.get('source_file') or 'export'} ({li.get('method') or 'parsed'})"
    elif li.get("status") == "ok":
        li_note = "public profile parsed"
    elif li.get("public_url_attempt") == "blocked":
        li_note = "public URL blocked (HTTP 999) — add a PDF/TXT export to data/inbox/"
    elif li.get("status") == "cached":
        li_note = "cached from data/profile.json (add a LinkedIn export to data/inbox/ locally, then rebuild profile)"
    elif li.get("status") == "missing":
        li_note = "not provided — add a LinkedIn PDF/TXT export to data/inbox/"
    else:
        li_note = str(li.get("status") or "not provided")

    data: dict[str, Any] = {
        "generated_at": to_iso(now),
        "profile": {
            "name": profile.name,
            "headline": profile.headline,
            "location": profile.location,
            "skills": profile.skills,
            "projects_count": len(profile.projects),
            "top_languages": [k for k, _ in sorted((profile.languages or {}).items(), key=lambda kv: -kv[1])[:6]],
            "links": _clean_links(profile.links),
            "updated_at": profile.updated_at,
            "github_status": gh.get("status", ""),
            "linkedin": {"status": li.get("status"), "source": li.get("source"), "note": li_note},
        },
        "stats": {
            "jobs_tracked": base_stats.get("jobs_active", 0),
            "eligible_matches": len(matches),
            "remote_matches": sum(1 for m in matches if m["remote"]),
            "official_matches": sum(1 for m in matches if m["tier"] == "official"),
            "reputed_matches": sum(1 for m in matches if m["reputable"]),
            "paid_stated": sum(1 for m in matches if m["pay"] == "paid"),
            "new_this_run": int(fetch.get("inserted") or 0),
            "sources_ok": len(ok_reports),
            "sources_total": len(reports),
            "notified_total": base_stats.get("notified", 0),
            "notify_ready": base_stats.get("notify_ready", 0),
            "paid_oss_shown": len(oss_items),
            "paid_oss_inventory": len(oss_inventory),
            "paid_oss_live": int(oss_summary.get("live_active") or 0),
            "hackathons_shown": len(hackathon_items),
            "hackathons_near": sum(1 for h in hackathon_items if h.get("near_me")),
            "hackathons_online": sum(1 for h in hackathon_items if h.get("mode") == "online"),
            "hackathons_eligible": int(hackathon_summary.get("eligible") or len(hackathon_items)),
            "year_eligible_matches": sum(1 for m in matches if m["yearFit"] == "eligible"),
            "year_unstated_matches": sum(1 for m in matches if m["yearFit"] == "unstated"),
            "year_filtered_out": int(gate_counts.get("year_of_study") or 0),
            "degree_filtered_out": int(gate_counts.get("degree") or 0),
            "filtered_by_gate": gate_counts,
        },
        "eligibility": {
            "degree": cfg.eligibility.degree,
            "year_of_study": cfg.eligibility.year_of_study,
            "year_label": year_label(cfg.eligibility.year_of_study),
            "graduation_year": cfg.eligibility.graduation_year,
            "year_gate": cfg.eligibility.year_gate,
            "degree_gate": cfg.eligibility.degree_gate,
        },
        "matches": matches,
        "paid_oss": oss_results or {"enabled": False, "items": [], "summary": {}},
        "hackathons": hackathon_results or {"enabled": False, "items": [], "summary": {}},
        "sources_failed": [{"source": r.source, "error": r.error} for r in failed],
        "career_links": CAREER_LINKS,
    }
    return data


def write_dashboard(
    cfg: Config,
    store: Store,
    profile: Profile,
    reports: list[SourceReport] | None,
    run_summary: dict[str, Any] | None,
    now: datetime | None = None,
    *,
    oss_results: dict[str, Any] | None = None,
    hackathon_results: dict[str, Any] | None = None,
) -> dict[str, Any]:
    now = now or utc_now()
    data = build_dashboard_data(
        cfg, store, profile, reports, run_summary, now,
        oss_results=oss_results, hackathon_results=hackathon_results,
    )
    docs = Path(cfg.docs_dir)
    docs.mkdir(parents=True, exist_ok=True)
    (docs / "matches.json").write_text(json.dumps(data, indent=1, ensure_ascii=False), encoding="utf-8")
    (docs / "matches.js").write_text(
        "window.AGENT_DATA = " + json.dumps(data, ensure_ascii=False) + ";\n",
        encoding="utf-8",
    )
    (docs / "index.html").write_text(_render_index_html(), encoding="utf-8")
    return {
        "docs_dir": str(docs),
        "index": str(docs / "index.html"),
        "matches": len(data["matches"]),
        "paid_oss": len((data.get("paid_oss") or {}).get("items") or []),
        "paid_oss_inventory": len((data.get("paid_oss") or {}).get("inventory") or []),
        "hackathons": len((data.get("hackathons") or {}).get("items") or []),
    }
