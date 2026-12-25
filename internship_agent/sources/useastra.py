"""Astra (useastra.in) internships — India-first job board.

The listing pages are Next.js apps with no public JSON endpoint, but they
server-render the first page of internships as structured React flight data
inside the HTML. We parse those embedded job objects (no API key, no browser)
and link each result to its public detail page on useastra.in — Astra keeps
the final company apply link behind its own sign-in, so the Astra detail page
is the honest, stable URL for the candidate.

Only a couple of small HTML pages are fetched per run; pages are configurable
via ``[sources] useastra_pages``.
"""
from __future__ import annotations

import json
import logging
import re
from typing import Any

from ..config import Config
from ..http import fetch_text
from ..models import Job
from .base import is_candidate_title, make_job

log = logging.getLogger(__name__)

BASE_URL = "https://useastra.in"
DEFAULT_PAGES: tuple[str, ...] = ("/data/internships", "/internships/region/india")

_FLIGHT_PUSH_RE = re.compile(r'self\.__next_f\.push\(\[1,"(.*?)"\]\)</script>', re.S)
_JOB_OBJ_START_RE = re.compile(r'\{\s*"id"\s*:\s*\d+\s*,\s*"company_name"\s*:')
_FLIGHT_REF_RE = re.compile(r':"\$[0-9a-fA-F]+(?::[^"]*)?"')


def _flight_stream(html: str) -> str:
    """Decode the Next.js flight payload pushed in inline scripts."""
    parts: list[str] = []
    for chunk in _FLIGHT_PUSH_RE.findall(html or ""):
        try:
            parts.append(json.loads('"' + chunk + '"'))
        except json.JSONDecodeError:
            continue
    return "".join(parts)


def _balanced_object(text: str, start: int) -> str | None:
    """Return the balanced {...} object starting at *start* (string-aware)."""
    depth = 0
    in_str = False
    escape = False
    for i in range(start, len(text)):
        ch = text[i]
        if in_str:
            if escape:
                escape = False
            elif ch == "\\":
                escape = True
            elif ch == '"':
                in_str = False
            continue
        if ch == '"':
            in_str = True
        elif ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                return text[start : i + 1]
    return None


def _parse_internships(html: str) -> list[dict[str, Any]]:
    """Extract the internship objects embedded in an Astra listing page."""
    stream = _flight_stream(html)
    if not stream:
        return []
    out: list[dict[str, Any]] = []
    seen: set[str] = set()
    for match in _JOB_OBJ_START_RE.finditer(stream):
        raw = _balanced_object(stream, match.start())
        if not raw:
            continue
        try:
            obj = json.loads(raw)
        except json.JSONDecodeError:
            # Unresolved flight references (e.g. $"$1f:...") are not valid JSON.
            try:
                obj = json.loads(_FLIGHT_REF_RE.sub(":null", raw))
            except json.JSONDecodeError:
                continue
        if not isinstance(obj, dict):
            continue
        key = str(obj.get("id") or obj.get("publicSlug") or "")
        if not key or key in seen:
            continue
        seen.add(key)
        out.append(obj)
    return out


def _money(value: Any) -> str:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return ""
    if number <= 0:
        return ""
    if number.is_integer():
        return f"{int(number):,}"
    return f"{number:,.2f}"


def _stipend(obj: dict[str, Any]) -> str:
    """Format the stipend, clearly marking Astra's estimate when applicable."""
    raw = obj.get("stipend")
    if raw in (None, "", 0, "0"):
        raw = obj.get("internship_stipend")
    if raw not in (None, "", 0, "0"):
        if isinstance(raw, (int, float)) or str(raw).strip().isdigit():
            return f"₹{_money(raw)}/month"
        return str(raw).strip()

    low = _money(obj.get("stipend_estimate_min"))
    high = _money(obj.get("stipend_estimate_max"))
    if low and high and low != high:
        return f"₹{low}–₹{high}/month (estimated)"
    if low or high:
        return f"₹{low or high}/month (estimated)"
    return ""


def _description(obj: dict[str, Any]) -> str:
    parts: list[str] = []
    desc = str(obj.get("job_description") or "").strip()
    if desc:
        parts.append(desc)
    skills = obj.get("skills")
    if isinstance(skills, list) and skills:
        parts.append("Skills: " + ", ".join(str(s) for s in skills if s))
    return "\n".join(parts)


def _slug(obj: dict[str, Any]) -> str:
    slug = str(obj.get("publicSlug") or "").strip()
    if slug:
        return slug
    oid = obj.get("id")
    company = re.sub(r"[^a-z0-9]+", "-", str(obj.get("company_name") or "").lower()).strip("-")
    role = re.sub(r"[^a-z0-9]+", "-", str(obj.get("role_name") or "").lower()).strip("-")
    bits = [b for b in (company, role, str(oid or "")) if b]
    return "-".join(bits)


def _to_job(obj: dict[str, Any]) -> Job | None:
    if obj.get("is_expired") is True or obj.get("isPublic") is False:
        return None
    title = str(obj.get("role_name") or "").strip()
    if not title or not is_candidate_title(title):
        return None
    slug = _slug(obj)
    if not slug:
        return None
    url = f"{BASE_URL}/internships/{slug}"
    work_mode = str(obj.get("work_mode") or "").strip().lower()
    remote_flag: bool | None = None
    if work_mode == "remote":
        remote_flag = True
    elif work_mode in {"onsite", "on-site", "hybrid"}:
        remote_flag = False

    tags: list[object] = []
    skills = obj.get("skills")
    if isinstance(skills, list):
        tags.extend(skills)
    for field in ("category", "internship_level", "season", "work_mode"):
        value = obj.get(field)
        if isinstance(value, str) and value.strip() and value.strip().lower() not in {"other"}:
            tags.append(value.strip())

    return make_job(
        source="useastra",
        tier="curated",
        company=str(obj.get("company_name") or "Unknown"),
        title=title,
        url=url,
        apply_url=url,
        location=str(obj.get("location") or obj.get("region") or ""),
        remote_flag=remote_flag,
        description_text=_description(obj),
        tags=tags,
        salary=_stipend(obj),
        posted_at=obj.get("posted_at") or obj.get("created_at"),
    )


def fetch_useastra(cfg: Config) -> list[Job]:
    """Fetch the latest internships from Astra's public listing pages."""
    pages = [p for p in (cfg.sources.useastra_pages or list(DEFAULT_PAGES)) if str(p).strip()]
    if not pages:
        pages = list(DEFAULT_PAGES)
    cap = max(1, int(cfg.sources.max_jobs_per_feed))
    out: list[Job] = []
    seen: set[str] = set()
    errors: list[str] = []
    for path in pages:
        url = path if str(path).startswith("http") else BASE_URL + "/" + str(path).lstrip("/")
        try:
            html = fetch_text(url, timeout=cfg.sources.timeout_seconds, max_bytes=2_000_000)
        except Exception as exc:  # one bad page must not sink the others
            errors.append(f"{path}: {exc}")
            continue
        for obj in _parse_internships(html):
            key = str(obj.get("id") or obj.get("publicSlug") or "")
            if key in seen:
                continue
            seen.add(key)
            job = _to_job(obj)
            if job is not None:
                out.append(job)
            if len(out) >= cap:
                break
        if len(out) >= cap:
            break
    if not out and errors:
        raise RuntimeError("; ".join(errors)[:200])
    if errors:
        log.warning("Astra page(s) failed: %s", "; ".join(errors))
    return out
