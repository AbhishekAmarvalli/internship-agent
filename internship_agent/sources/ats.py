"""Official applicant-tracking-system boards: Greenhouse, Lever, Ashby."""
from __future__ import annotations

import logging
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Callable

from ..config import Config
from ..http import HttpError, fetch_json, url_encode
from ..models import Job, SourceReport
from ..textutil import html_to_text
from .base import is_candidate_title, make_job

log = logging.getLogger(__name__)

# Human-friendly display names for board tokens (falls back to Title Case).
COMPANY_NAMES: dict[str, str] = {
    "stripe": "Stripe", "affirm": "Affirm", "airbnb": "Airbnb", "anthropic": "Anthropic",
    "asana": "Asana", "brex": "Brex", "carta": "Carta", "cloudflare": "Cloudflare",
    "coinbase": "Coinbase", "databricks": "Databricks", "datadog": "Datadog",
    "dropbox": "Dropbox", "duolingo": "Duolingo", "elastic": "Elastic", "faire": "Faire",
    "fastly": "Fastly", "figma": "Figma", "fivetran": "Fivetran", "gusto": "Gusto",
    "instacart": "Instacart", "labelbox": "Labelbox", "lyft": "Lyft", "mongodb": "MongoDB",
    "okta": "Okta", "pinterest": "Pinterest", "robinhood": "Robinhood", "roblox": "Roblox",
    "samsara": "Samsara", "scaleai": "Scale AI", "snorkelai": "Snorkel AI",
    "stockx": "StockX", "tomorrow": "Tomorrow", "twilio": "Twilio", "twitch": "Twitch",
    "vercel": "Vercel", "zscaler": "Zscaler", "palantir": "Palantir", "openai": "OpenAI",
    "notion": "Notion", "ramp": "Ramp", "perplexity": "Perplexity", "sierra": "Sierra",
    "harvey": "Harvey", "abridge": "Abridge", "cognition": "Cognition", "hex": "Hex",
    "vanta": "Vanta", "supabase": "Supabase", "temporal": "Temporal",
    "elevenlabs": "ElevenLabs", "posthog": "PostHog", "linear": "Linear", "warp": "Warp",
    "openrouter": "OpenRouter", "hightouch": "Hightouch", "inngest": "Inngest",
}


def display_name(token: str) -> str:
    return COMPANY_NAMES.get(token.lower(), token.replace("-", " ").replace("_", " ").title())


# --------------------------------------------------------------------------- #
# Greenhouse
# --------------------------------------------------------------------------- #
def _greenhouse_board(board: str, cfg: Config) -> list[Job]:
    base = "https://boards-api.greenhouse.io/v1/boards"
    timeout = cfg.sources.timeout_seconds
    data = fetch_json(f"{base}/{url_encode(board)}/jobs?content=false", timeout=timeout)
    raw_jobs = data.get("jobs", []) if isinstance(data, dict) else []
    candidates = [j for j in raw_jobs if isinstance(j, dict) and is_candidate_title(j.get("title", ""))]
    candidates = candidates[: cfg.sources.max_details_per_board]

    out: list[Job] = []
    for j in candidates:
        content_html = ""
        job_id = j.get("id")
        if job_id is not None:
            try:
                detail = fetch_json(
                    f"{base}/{url_encode(board)}/jobs/{job_id}",
                    timeout=timeout,
                    retries=1,
                )
                if isinstance(detail, dict):
                    content_html = detail.get("content") or ""
            except HttpError as exc:
                log.debug("Greenhouse detail failed for %s/%s: %s", board, job_id, exc)
        loc = ""
        if isinstance(j.get("location"), dict):
            loc = j["location"].get("name") or ""
        out.append(
            make_job(
                source=f"greenhouse:{board}",
                tier="official",
                company=display_name(board),
                title=j.get("title") or "",
                url=j.get("absolute_url") or "",
                location=loc,
                description_html=content_html,
                posted_at=j.get("first_published") or j.get("updated_at"),
            )
        )
    return out


# --------------------------------------------------------------------------- #
# Lever
# --------------------------------------------------------------------------- #
def _lever_board(board: str, cfg: Config) -> list[Job]:
    timeout = cfg.sources.timeout_seconds
    data = fetch_json(
        f"https://api.lever.co/v0/postings/{url_encode(board)}?mode=json",
        timeout=timeout,
    )
    if not isinstance(data, list):
        return []
    out: list[Job] = []
    for j in data:
        if not isinstance(j, dict):
            continue
        title = j.get("text") or ""
        if not is_candidate_title(title):
            continue
        cats = j.get("categories") if isinstance(j.get("categories"), dict) else {}
        loc = cats.get("location") or ""
        if not loc:
            all_locs = cats.get("allLocations") or []
            if isinstance(all_locs, list) and all_locs:
                loc = ", ".join(str(x) for x in all_locs[:3])
        description = j.get("descriptionPlain") or html_to_text(j.get("description") or "")
        additional = j.get("additionalPlain") or html_to_text(j.get("additional") or "")
        list_bits: list[str] = []
        for lst in j.get("lists") or []:
            if isinstance(lst, dict):
                list_bits.append(html_to_text(lst.get("text") or ""))
                list_bits.append(html_to_text(lst.get("content") or ""))
        description_text = "\n".join(x for x in (description, additional, " ".join(list_bits)) if x)
        workplace = str(j.get("workplaceType") or "").lower()
        remote_flag = True if workplace == "remote" else (False if workplace in {"onsite", "hybrid"} else None)
        out.append(
            make_job(
                source=f"lever:{board}",
                tier="official",
                company=display_name(board),
                title=title,
                url=j.get("hostedUrl") or "",
                apply_url=j.get("applyUrl") or j.get("hostedUrl") or "",
                location=loc,
                remote_flag=remote_flag,
                description_text=description_text,
                tags=[cats.get("team") or "", cats.get("commitment") or ""],
                posted_at=j.get("createdAt"),
            )
        )
    return out


# --------------------------------------------------------------------------- #
# Ashby
# --------------------------------------------------------------------------- #
def _ashby_board(org: str, cfg: Config) -> list[Job]:
    timeout = cfg.sources.timeout_seconds
    data = fetch_json(
        f"https://api.ashbyhq.com/posting-api/job-board/{url_encode(org)}?includeCompensation=true",
        timeout=timeout,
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
        comp = j.get("compensation") if isinstance(j.get("compensation"), dict) else {}
        salary = comp.get("compensationTierSummary") or comp.get("scrapeableCompensationSalarySummary") or ""
        description = j.get("descriptionPlain") or html_to_text(j.get("descriptionHtml") or "")
        # workplaceType ("Hybrid"/"OnSite"/"Remote") is the structured field;
        # Ashby's isRemote boolean is often True for hybrid roles, so only use
        # it when workplaceType does not settle the question.
        workplace = str(j.get("workplaceType") or "").strip().lower()
        if workplace == "remote":
            remote_flag: object = True
        elif workplace in {"hybrid", "onsite", "on-site", "in-office", "in office"}:
            remote_flag = False
        else:
            remote_raw = j.get("isRemote")
            if isinstance(remote_raw, str):
                remote_flag = remote_raw.strip().lower() == "true"
            elif isinstance(remote_raw, bool):
                remote_flag = remote_raw
            else:
                remote_flag = None
        out.append(
            make_job(
                source=f"ashby:{org}",
                tier="official",
                company=display_name(org),
                title=title,
                url=j.get("jobUrl") or "",
                apply_url=j.get("applyUrl") or j.get("jobUrl") or "",
                location=j.get("location") or "",
                remote_flag=remote_flag,
                description_text=description,
                tags=[j.get("department") or "", j.get("team") or "", j.get("employmentType") or ""],
                salary=salary,
                posted_at=j.get("publishedAt"),
            )
        )
    return out


# --------------------------------------------------------------------------- #
# Orchestrator
# --------------------------------------------------------------------------- #
def fetch_ats(cfg: Config) -> tuple[list[Job], list[SourceReport]]:
    """Fetch every enabled ATS board concurrently. Never raises."""
    tasks: list[tuple[str, str, Callable[[str, Config], list[Job]]]] = []
    for board in cfg.sources.greenhouse:
        tasks.append((f"greenhouse:{board}", "official", _greenhouse_board))
    for board in cfg.sources.lever:
        tasks.append((f"lever:{board}", "official", _lever_board))
    for org in cfg.sources.ashby:
        tasks.append((f"ashby:{org}", "official", _ashby_board))

    jobs: list[Job] = []
    reports: list[SourceReport] = []
    if not tasks:
        return jobs, reports

    def run_one(source: str, tier: str, fn: Callable[[str, Config], list[Job]], token: str) -> tuple[SourceReport, list[Job]]:
        start = time.monotonic()
        token = token.split(":", 1)[1]
        try:
            found = fn(token, cfg)
            rep = SourceReport(
                source=source, tier=tier, ok=True, fetched=len(found), kept=len(found),
                duration_ms=int((time.monotonic() - start) * 1000),
            )
            return rep, found
        except Exception as exc:  # one dead board must never break the run
            rep = SourceReport(
                source=source, tier=tier, ok=False, error=str(exc)[:200],
                duration_ms=int((time.monotonic() - start) * 1000),
            )
            return rep, []

    with ThreadPoolExecutor(max_workers=8) as pool:
        futures = {pool.submit(run_one, src, tier, fn, src): (src, tier) for src, tier, fn in tasks}
        for fut in as_completed(futures):
            src, _ = futures[fut]
            try:
                rep, found = fut.result()
            except Exception as exc:  # pragma: no cover - defensive
                rep = SourceReport(source=src, tier="official", ok=False, error=str(exc)[:200])
                found = []
            reports.append(rep)
            jobs.extend(found)
    reports.sort(key=lambda r: r.source)
    return jobs, reports
