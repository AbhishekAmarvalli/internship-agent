"""Merge GitHub + LinkedIn data into a single profile used for matching."""
from __future__ import annotations

import json
import logging
from collections import Counter
from pathlib import Path

from ..config import Config
from ..models import Profile
from ..taxonomy import SKILLS_BY_NAME, find_skills
from ..textutil import clean_text, one_line, truncate, utc_now_iso
from .github import fetch_github, load_cached_github, parse_github
from .linkedin import load_linkedin_state

log = logging.getLogger(__name__)


def _profile_text(
    *,
    name: str,
    headline: str,
    location: str,
    summary: str,
    skills: list[str],
    projects: list[dict],
    experience: list[str],
    education: list[str],
    certifications: list[str],
) -> str:
    lines: list[str] = [name, headline, location, ""]
    if skills:
        lines.append("Skills: " + ", ".join(skills))
    if summary:
        lines.append("Summary: " + one_line(summary, 2000))
    if projects:
        lines.append("\nProjects:")
        for p in projects[:15]:
            bits = [f"- {p.get('name', '')}"]
            if p.get("description"):
                bits.append(f": {p['description']}")
            if p.get("language"):
                bits.append(f" [{p['language']}]")
            if p.get("topics"):
                bits.append(f" topics: {', '.join(p['topics'][:8])}")
            lines.append("".join(bits))
    if experience:
        lines.append("\nExperience:")
        for item in experience[:30]:
            lines.append(f"- {item}")
    if education:
        lines.append("\nEducation:")
        for item in education[:20]:
            lines.append(f"- {item}")
    if certifications:
        lines.append("\nCertifications:")
        for item in certifications[:20]:
            lines.append(f"- {item}")
    return truncate(clean_text("\n".join(lines)), 12_000)


def build_profile(
    cfg: Config,
    *,
    refresh_github: bool = True,
    refresh_linkedin: bool = True,
    allow_public_scrape: bool = True,
) -> Profile:
    """Fetch/refresh sources and write data/profile.json."""
    raw_dir = cfg.raw_dir
    raw_dir.mkdir(parents=True, exist_ok=True)

    # ---------------- GitHub ----------------
    gh_status = "missing"
    gh_data = None
    if refresh_github and cfg.profile.github_username:
        try:
            gh_data = fetch_github(cfg.profile.github_username, raw_dir, timeout=cfg.sources.timeout_seconds)
            gh_status = "fetched"
        except Exception as exc:
            log.warning("GitHub fetch failed (%s); trying cache", exc)
            gh_data = load_cached_github(raw_dir)
            gh_status = "cache" if gh_data else "error"
    else:
        gh_data = load_cached_github(raw_dir)
        if gh_data:
            gh_status = "cache"
        elif cfg.profile.github_username:
            try:
                gh_data = fetch_github(cfg.profile.github_username, raw_dir, timeout=cfg.sources.timeout_seconds)
                gh_status = "fetched"
            except Exception as exc:
                log.warning("GitHub fetch failed: %s", exc)
                gh_status = "error"
    gh = parse_github(gh_data, cfg.profile.github_username)

    # ---------------- LinkedIn ----------------
    li = load_linkedin_state(
        raw_dir,
        cfg.inbox_dir,
        cfg.profile.linkedin_url,
        allow_fetch=refresh_linkedin and allow_public_scrape,
        timeout=min(cfg.sources.timeout_seconds, 20),
    )
    li_fields = li.get("fields") or {}
    li_raw = li.get("raw_text") or ""

    # If no LinkedIn source is available in this environment (e.g., a clean CI
    # checkout without the git-ignored inbox export), reuse LinkedIn-derived
    # fields from the committed profile.json so a GitHub-only refresh does not
    # silently drop them.
    old_profile: Profile | None = None
    old_li: dict | None = None
    li_from_cache = False
    if li.get("status") != "ok":
        old_profile = load_profile(cfg)
        old_li_state = ((old_profile.sources or {}).get("linkedin") or {}) if old_profile else {}
        if old_profile is not None and old_li_state.get("status") in ("ok", "cached"):
            old_li = {
                "name": old_profile.name,
                "headline": old_profile.headline,
                "location": old_profile.location,
                "summary": old_profile.summary,
                "experience": list(old_profile.experience or []),
                "education": list(old_profile.education or []),
                "certifications": list(old_profile.certifications or []),
            }

    # ---------------- Merge ----------------
    li_effective = li_fields or old_li or {}
    li_from_cache = bool(old_li and not li_fields)
    name = one_line(li_effective.get("name") or gh.get("name") or cfg.profile.github_username, 120)
    headline = one_line(li_effective.get("headline") or gh.get("headline") or "", 200)
    location = one_line(li_effective.get("location") or gh.get("location") or "", 120)
    summary = one_line(li_effective.get("summary") or gh.get("summary") or "", 3000)
    projects: list[dict] = gh.get("projects") or []
    experience: list[str] = list(li_effective.get("experience") or [])
    education: list[str] = list(li_effective.get("education") or [])
    certifications: list[str] = list(li_effective.get("certifications") or [])
    li_skills: list[str] = list((li_fields or {}).get("skills") or [])

    # ---------------- Skills ----------------
    corpus_parts = [li_raw, " ".join(li_skills), gh.get("blob") or ""]
    for p in projects:
        corpus_parts.append(" ".join(str(x) for x in (p.get("name"), p.get("description"), p.get("language"), " ".join(p.get("topics") or []))))
    corpus = "\n".join(x for x in corpus_parts if x)
    found = find_skills(corpus)
    if li_from_cache and old_profile is not None:
        # Preserve skills discovered from the earlier LinkedIn export.
        existing = {sk.name for sk, _ in found}
        for sk_name in old_profile.skills:
            sk = SKILLS_BY_NAME.get(sk_name)
            if sk is not None and sk.name not in existing:
                found.append((sk, 1))
                existing.add(sk.name)
    found.sort(key=lambda pair: (-pair[0].weight, pair[0].name.lower()))
    skills = [sk.name for sk, _ in found]
    skill_weights = {sk.name: sk.weight for sk, _ in found}

    lang_counter: Counter[str] = Counter(gh.get("languages") or {})
    # LinkedIn explicit skill list contributes to language counts too (best effort)
    links = {k: v for k, v in (gh.get("links") or {}).items() if v}
    if cfg.profile.linkedin_url:
        links["linkedin"] = cfg.profile.linkedin_url

    text = _profile_text(
        name=name, headline=headline, location=location, summary=summary,
        skills=skills, projects=projects, experience=experience,
        education=education, certifications=certifications,
    )

    public_info = li.get("public") or {}
    linkedin_status = li.get("status", "missing")
    linkedin_source = li.get("source", "none")
    linkedin_file = li.get("source_file") or ""
    linkedin_method = li.get("method") or ""
    if li_from_cache:
        linkedin_status = "cached"
        linkedin_source = "profile.json"
        linkedin_method = "cached_profile"
        linkedin_file = ((old_profile.sources or {}).get("linkedin") or {}).get("source_file") or "profile.json"
    sources = {
        "github": {
            "status": gh_status,
            "username": cfg.profile.github_username,
            "projects": len(projects),
            "top_languages": [l for l, _ in lang_counter.most_common(6)],
        },
        "linkedin": {
            "status": linkedin_status,
            "source": linkedin_source,
            "source_file": linkedin_file,
            "method": linkedin_method,
            "public_url_attempt": public_info.get("status", "skipped"),
            "public_url_http_status": public_info.get("http_status"),
        },
    }

    profile = Profile(
        name=name, headline=headline, location=location, summary=summary,
        skills=skills, skill_weights=skill_weights, projects=projects,
        experience=experience, education=education,
        certifications=certifications, languages=dict(lang_counter),
        links=links, sources=sources, updated_at=utc_now_iso(), text=text,
    )
    save_profile(cfg, profile)
    return profile


def save_profile(cfg: Config, profile: Profile) -> None:
    cfg.profile_path.parent.mkdir(parents=True, exist_ok=True)
    cfg.profile_path.write_text(
        json.dumps(profile.to_dict(), indent=1, ensure_ascii=False), encoding="utf-8"
    )


def load_profile(cfg: Config) -> Profile | None:
    path = Path(cfg.profile_path)
    if not path.exists():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return Profile.from_dict(data)
    except (OSError, json.JSONDecodeError, TypeError) as exc:
        log.warning("Could not read profile cache: %s", exc)
        return None


def load_or_build_profile(
    cfg: Config,
    *,
    refresh: bool = True,
    refresh_linkedin: bool = True,
    allow_public_scrape: bool = True,
) -> Profile:
    if not refresh:
        cached = load_profile(cfg)
        if cached is not None:
            return cached
    return build_profile(
        cfg,
        refresh_github=refresh,
        refresh_linkedin=refresh or refresh_linkedin,
        allow_public_scrape=allow_public_scrape,
    )
