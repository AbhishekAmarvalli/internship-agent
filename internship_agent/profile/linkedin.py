"""LinkedIn profile ingestion: PDF/TXT/JSON export (reliable) + public URL (best effort)."""
from __future__ import annotations

import json
import logging
import re
from pathlib import Path
from typing import Any

from ..http import HttpError, fetch_bytes
from ..textutil import clean_text, one_line, truncate, utc_now_iso
from .pdf_text import extract_pdf_text

log = logging.getLogger(__name__)

ALLOWED_SUFFIXES = {".pdf", ".txt", ".md", ".json"}

_HEADING_MAP = {
    "about": "about",
    "summary": "about",
    "experience": "experience",
    "education": "education",
    "skills": "skills",
    "top skills": "skills",
    "projects": "projects",
    "certifications": "certifications",
    "licenses & certifications": "certifications",
    "licenses and certifications": "certifications",
    "honors & awards": "honors",
    "honors and awards": "honors",
    "publications": "publications",
    "volunteering": "volunteering",
    "contact": "contact",
    "courses": "courses",
    "languages": "languages",
    "featured": "featured",
    "interests": "interests",
    "recommendations": "recommendations",
    "causes": "causes",
}


# --------------------------------------------------------------------------- #
# Text parsing
# --------------------------------------------------------------------------- #
def _heading_key(line: str) -> str | None:
    cleaned = line.strip().strip(":•-–— ").lower()
    if not cleaned or len(cleaned) > 45:
        return None
    if cleaned in _HEADING_MAP and (line.strip()[:1].isupper() or line.strip().isupper()):
        return _HEADING_MAP[cleaned]
    return None


def _split_skill_tokens(lines: list[str]) -> list[str]:
    tokens: list[str] = []
    seen: set[str] = set()
    for line in lines:
        line = line.strip().lstrip("•-–—* ").strip()
        if not line:
            continue
        for part in re.split(r"[,;·•|]", line):
            tok = one_line(part).strip(" .-–—")
            if not tok or len(tok) > 55 or len(tok.split()) > 7:
                continue
            key = tok.lower()
            if key not in seen:
                seen.add(key)
                tokens.append(tok)
    return tokens[:80]


def _clean_list(lines: list[str], max_items: int, max_len: int = 220) -> list[str]:
    out: list[str] = []
    for ln in lines:
        s = one_line(ln).lstrip("•-–—* ").strip()
        if not s:
            continue
        out.append(truncate(s, max_len))
        if len(out) >= max_items:
            break
    return out


def parse_linkedin_text(raw: str) -> dict[str, Any]:
    """Heuristically parse a LinkedIn profile export or copy-paste text."""
    text = clean_text(raw or "")
    lines = [ln.strip() for ln in text.split("\n") if ln.strip()]
    sections: dict[str, list[str]] = {"_pre": []}
    current = "_pre"

    for ln in lines:
        key = _heading_key(ln)
        if key:
            current = key
            sections.setdefault(current, [])
            continue
        # Inline heading like "Skills: Python, SQL, ..."
        lower = ln.lower()
        matched_inline = False
        for raw_key, mapped in _HEADING_MAP.items():
            if lower.startswith(raw_key + ":"):
                rest = ln[len(raw_key) + 1 :].strip()
                current = mapped
                sections.setdefault(current, [])
                if rest:
                    sections[current].append(rest)
                matched_inline = True
                break
        if matched_inline:
            continue
        sections.setdefault(current, []).append(ln)

    pre = sections.get("_pre", [])
    name = pre[0] if pre else ""
    headline = pre[1] if len(pre) > 1 and len(pre[1]) <= 180 else ""
    location = ""
    for cand in pre[2:6]:
        if len(cand) <= 90 and ("," in cand or cand.lower() in {"india", "remote", "worldwide"}) and "@" not in cand and not cand.lower().startswith("http"):
            location = cand
            break

    summary = one_line(" ".join(sections.get("about", [])), 3000)
    skills = _split_skill_tokens(sections.get("skills", []))
    experience = _clean_list(sections.get("experience", []), 60)
    education = _clean_list(sections.get("education", []), 30)
    certifications = _clean_list(
        sections.get("certifications", []) + sections.get("courses", []), 30
    )
    projects = _clean_list(sections.get("projects", []), 30)

    return {
        "name": name,
        "headline": headline,
        "location": location,
        "summary": summary,
        "skills": skills,
        "experience": experience,
        "education": education,
        "certifications": certifications,
        "projects": projects,
        "raw_text": text,
    }


def _normalize_json_profile(obj: Any) -> dict[str, Any]:
    if not isinstance(obj, dict):
        return parse_linkedin_text(json.dumps(obj, ensure_ascii=False))

    def _as_list(value: Any, max_items: int = 40) -> list[str]:
        if not value:
            return []
        if isinstance(value, str):
            return _clean_list(value.split("\n"), max_items)
        if isinstance(value, list):
            out = []
            for v in value:
                if isinstance(v, dict):
                    out.append(one_line(" — ".join(str(x) for x in v.values() if isinstance(x, (str, int)))[:300]))
                else:
                    out.append(one_line(str(v))[:300])
                if len(out) >= max_items:
                    break
            return out
        return [one_line(str(value))[:300]]

    skills_raw = obj.get("skills") or []
    skills = _split_skill_tokens(_as_list(skills_raw, 80)) if not isinstance(skills_raw, str) else _split_skill_tokens([skills_raw])
    name = one_line(str(obj.get("name") or obj.get("full_name") or ""), 120)
    headline = one_line(str(obj.get("headline") or obj.get("title") or ""), 200)
    location = one_line(str(obj.get("location") or ""), 120)
    summary = one_line(str(obj.get("summary") or obj.get("about") or obj.get("description") or ""), 3000)
    raw_text = clean_text(json.dumps(obj, ensure_ascii=False))
    return {
        "name": name,
        "headline": headline,
        "location": location,
        "summary": summary,
        "skills": skills,
        "experience": _as_list(obj.get("experience")),
        "education": _as_list(obj.get("education")),
        "certifications": _as_list(obj.get("certifications") or obj.get("licenses")),
        "projects": _as_list(obj.get("projects")),
        "raw_text": raw_text,
    }


# --------------------------------------------------------------------------- #
# File extraction
# --------------------------------------------------------------------------- #
def extract_text_from_pdf(path: Path) -> tuple[str, str]:
    """Return (text, method). Tries pypdf first, then the built-in fallback."""
    try:
        from pypdf import PdfReader  # type: ignore

        reader = PdfReader(str(path))
        pages = [(pg.extract_text() or "") for pg in reader.pages]
        text = clean_text("\n".join(pages))
        if text:
            return text, "pypdf"
    except ImportError:
        pass
    except Exception as exc:  # corrupt/encrypted PDF
        log.warning("pypdf failed for %s: %s", path.name, exc)
    try:
        text = extract_pdf_text(path.read_bytes())
    except Exception as exc:
        log.warning("built-in PDF extraction failed for %s: %s", path.name, exc)
        text = ""
    return text, "builtin_pdf"


def extract_file(path: Path) -> tuple[dict[str, Any], str]:
    """Parse a LinkedIn export file; returns (fields, method)."""
    suffix = path.suffix.lower()
    if suffix == ".json":
        obj = json.loads(path.read_text(encoding="utf-8", errors="replace"))
        return _normalize_json_profile(obj), "json"
    if suffix == ".pdf":
        text, method = extract_text_from_pdf(path)
        return parse_linkedin_text(text), method
    # .txt / .md
    text = path.read_text(encoding="utf-8", errors="replace")
    return parse_linkedin_text(text), "text"


def find_inbox_file(inbox_dir: str | Path) -> Path | None:
    inbox = Path(inbox_dir)
    if not inbox.exists():
        return None
    candidates: list[Path] = []
    for p in inbox.iterdir():
        if not p.is_file() or p.suffix.lower() not in ALLOWED_SUFFIXES:
            continue
        name = p.name.lower()
        if name in {"readme.md", "readme.txt"}:
            continue
        if "linkedin" in name or name.startswith("resume"):
            candidates.append(p)
    if not candidates:
        return None
    candidates.sort(key=lambda p: p.stat().st_mtime, reverse=True)
    return candidates[0]


# --------------------------------------------------------------------------- #
# Public URL (best effort — LinkedIn usually answers HTTP 999)
# --------------------------------------------------------------------------- #
_LD_JSON_RE = re.compile(
    r'<script[^>]+type=["\']application/ld\+json["\'][^>]*>(.*?)</script>',
    re.IGNORECASE | re.DOTALL,
)
_META_RE = re.compile(
    r'<meta[^>]+(?:property|name)=["\'](?P<key>og:title|og:description|description)["\'][^>]+content=["\'](?P<val>[^"\']*)["\']',
    re.IGNORECASE,
)


def fetch_public_profile(url: str, timeout: float = 20.0) -> dict[str, Any]:
    """Try to read a public LinkedIn profile. Never raises."""
    if not url:
        return {"status": "not_configured", "fetched_at": utc_now_iso()}
    headers = {
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        "Accept-Language": "en-US,en;q=0.9",
    }
    try:
        raw = fetch_bytes(url, headers=headers, timeout=timeout, retries=0, max_bytes=3_000_000)
        page = raw.decode("utf-8", errors="replace")
    except HttpError as exc:
        status = "blocked" if exc.status in (999, 403, 429, 401, 302) else "error"
        return {
            "status": status,
            "http_status": exc.status,
            "error": str(exc)[:200],
            "fetched_at": utc_now_iso(),
        }
    except Exception as exc:  # pragma: no cover - defensive
        return {"status": "error", "error": str(exc)[:200], "fetched_at": utc_now_iso()}

    fields: dict[str, Any] = {}
    for block in _LD_JSON_RE.findall(page):
        try:
            obj = json.loads(block.strip())
        except json.JSONDecodeError:
            continue
        items = obj if isinstance(obj, list) else [obj]
        for item in items:
            if not isinstance(item, dict):
                continue
            if str(item.get("@type", "")).lower() in {"person", "profilepage"}:
                if item.get("@type", "").lower() == "profilepage" and isinstance(item.get("mainEntity"), dict):
                    item = item["mainEntity"]
                fields["name"] = item.get("name") or fields.get("name", "")
                fields["headline"] = item.get("jobTitle") or item.get("headline") or fields.get("headline", "")
                desc = item.get("description") or ""
                if desc:
                    fields["summary"] = one_line(desc, 3000)
                    fields["raw_text"] = clean_text(str(desc))
                knows = item.get("knowsAbout")
                if isinstance(knows, list):
                    fields["skills"] = [one_line(str(k), 60) for k in knows if str(k).strip()][:80]
                elif isinstance(knows, str):
                    fields["skills"] = _split_skill_tokens([knows])
                break
        if fields:
            break
    if not fields:
        meta = {m.group("key").lower(): m.group("val") for m in _META_RE.finditer(page)}
        if meta:
            title = meta.get("og:title", "")
            parts = [p.strip() for p in title.split("|") if p.strip()]
            fields = {
                "name": parts[0] if parts else "",
                "headline": meta.get("og:description", "")[:200],
                "summary": one_line(meta.get("description") or meta.get("og:description") or "", 3000),
                "raw_text": clean_text(title + "\n" + meta.get("og:description", "")),
            }
    if not fields:
        return {"status": "blocked", "error": "no structured profile data found (auth wall)", "fetched_at": utc_now_iso()}
    return {
        "status": "ok",
        "fields": fields,
        "raw_text": fields.get("raw_text", ""),
        "fetched_at": utc_now_iso(),
    }


# --------------------------------------------------------------------------- #
# State orchestration
# --------------------------------------------------------------------------- #
def _cache_path(raw_dir: str | Path) -> Path:
    return Path(raw_dir) / "linkedin.json"


def load_cached_linkedin(raw_dir: str | Path) -> dict[str, Any] | None:
    p = _cache_path(raw_dir)
    if not p.exists():
        return None
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None


def load_linkedin_state(
    raw_dir: str | Path,
    inbox_dir: str | Path,
    linkedin_url: str = "",
    *,
    allow_fetch: bool = True,
    timeout: float = 20.0,
) -> dict[str, Any]:
    """Ingest inbox export if present/newer; otherwise use cache; else try URL."""
    raw_dir = Path(raw_dir)
    raw_dir.mkdir(parents=True, exist_ok=True)
    cached = load_cached_linkedin(raw_dir)

    inbox_file = find_inbox_file(inbox_dir)
    if inbox_file is not None:
        mtime = inbox_file.stat().st_mtime
        if cached and cached.get("source") == "inbox" and cached.get("file_mtime") == mtime and cached.get("fields"):
            return cached
        try:
            fields, method = extract_file(inbox_file)
            state = {
                "source": "inbox",
                "status": "ok",
                "source_file": inbox_file.name,
                "file_mtime": mtime,
                "method": method,
                "fetched_at": utc_now_iso(),
                "fields": fields,
                "raw_text": fields.get("raw_text", ""),
            }
            _cache_path(raw_dir).write_text(
                json.dumps(state, indent=1, ensure_ascii=False), encoding="utf-8"
            )
            log.info("LinkedIn export parsed from %s (%s)", inbox_file.name, method)
            return state
        except Exception as exc:
            log.warning("Could not parse %s: %s", inbox_file.name, exc)
            if cached and cached.get("fields"):
                return cached

    # No usable inbox export: try public URL once (usually blocked), keep any cache.
    public: dict[str, Any] = {"status": "skipped", "fetched_at": utc_now_iso()}
    if allow_fetch and linkedin_url:
        public = fetch_public_profile(linkedin_url, timeout=timeout)
        log.info("LinkedIn public URL attempt: %s", public.get("status"))

    if public.get("status") == "ok" and public.get("fields"):
        fields = public["fields"]
        fields.setdefault("skills", [])
        fields.setdefault("experience", [])
        fields.setdefault("education", [])
        fields.setdefault("certifications", [])
        fields.setdefault("projects", [])
        state = {
            "source": "public_url",
            "status": "ok",
            "method": "public_url",
            "fetched_at": utc_now_iso(),
            "fields": fields,
            "raw_text": public.get("raw_text", ""),
            "public": {k: v for k, v in public.items() if k != "fields"},
        }
        _cache_path(raw_dir).write_text(
            json.dumps(state, indent=1, ensure_ascii=False), encoding="utf-8"
        )
        return state

    if cached:
        cached["public"] = {k: v for k, v in public.items() if k != "fields"}
        _cache_path(raw_dir).write_text(
            json.dumps(cached, indent=1, ensure_ascii=False), encoding="utf-8"
        )
        return cached

    return {
        "source": "none",
        "status": "missing",
        "fields": {},
        "raw_text": "",
        "public": {k: v for k, v in public.items() if k != "fields"},
    }
