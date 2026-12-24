"""Fetch and parse a public GitHub profile + repositories."""
from __future__ import annotations

import json
import logging
import os
from pathlib import Path
from typing import Any

from ..http import fetch_json, fetch_text, url_encode
from ..textutil import clean_text, one_line, truncate, utc_now_iso

log = logging.getLogger(__name__)

GITHUB_API = "https://api.github.com"

USER_FIELDS = (
    "login", "name", "bio", "company", "blog", "location", "twitter_username",
    "public_repos", "html_url", "avatar_url", "hireable", "created_at",
)
REPO_FIELDS = (
    "name", "html_url", "description", "language", "topics", "stargazers_count",
    "forks_count", "fork", "archived", "homepage", "updated_at", "pushed_at",
    "created_at", "size", "default_branch",
)


def _headers() -> dict[str, str]:
    h = {
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
    }
    token = (os.environ.get("GITHUB_TOKEN") or "").strip()
    if token:
        h["Authorization"] = f"Bearer {token}"
    return h


def _fetch_profile_readme(handle: str, timeout: float) -> str:
    """Fetch the profile README via raw.githubusercontent.com (no API quota)."""
    for branch in ("main", "master"):
        url = f"https://raw.githubusercontent.com/{url_encode(handle)}/{url_encode(handle)}/{branch}/README.md"
        try:
            text = fetch_text(url, timeout=min(timeout, 12), retries=0, max_bytes=400_000)
            if text.strip():
                return text
        except Exception:
            continue
    return ""


def fetch_github(handle: str, raw_dir: str | Path, timeout: float = 25.0) -> dict[str, Any]:
    """Fetch user profile + public repos (paginated) and save raw JSON."""
    handle = (handle or "").strip().lstrip("@")
    if not handle:
        raise ValueError("github_username is not configured")
    headers = _headers()
    user = fetch_json(
        f"{GITHUB_API}/users/{url_encode(handle)}",
        headers=headers,
        timeout=timeout,
        retries=4,
    )
    if not isinstance(user, dict):
        raise ValueError("unexpected GitHub user response")

    repos: list[dict[str, Any]] = []
    for page in range(1, 4):
        batch = fetch_json(
            f"{GITHUB_API}/users/{url_encode(handle)}/repos?per_page=100&page={page}&sort=updated",
            headers=headers,
            timeout=timeout,
            retries=4,
        )
        if not isinstance(batch, list):
            break
        for r in batch:
            if isinstance(r, dict):
                repos.append({k: r.get(k) for k in REPO_FIELDS})
        if len(batch) < 100:
            break

    readme = _fetch_profile_readme(handle, timeout)
    data: dict[str, Any] = {
        "fetched_at": utc_now_iso(),
        "user": {k: user.get(k) for k in USER_FIELDS},
        "repos": repos,
        "profile_readme": truncate(readme, 8000),
    }
    raw_dir = Path(raw_dir)
    raw_dir.mkdir(parents=True, exist_ok=True)
    (raw_dir / "github.json").write_text(
        json.dumps(data, indent=1, ensure_ascii=False), encoding="utf-8"
    )
    return data


def load_cached_github(raw_dir: str | Path) -> dict[str, Any] | None:
    path = Path(raw_dir) / "github.json"
    if not path.exists():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None


def parse_github(data: dict[str, Any] | None, fallback_handle: str = "") -> dict[str, Any]:
    """Turn raw GitHub JSON into name/headline/projects/languages/skills blob."""
    if not data:
        return {
            "name": fallback_handle,
            "headline": "",
            "location": "",
            "summary": "",
            "projects": [],
            "languages": {},
            "links": {"github": f"https://github.com/{fallback_handle}" if fallback_handle else ""},
            "blob": "",
        }
    user = data.get("user") or {}
    repos = [r for r in (data.get("repos") or []) if isinstance(r, dict)]
    login = user.get("login") or fallback_handle

    projects: list[dict[str, Any]] = []
    languages: dict[str, int] = {}
    for r in repos:
        name = str(r.get("name") or "")
        if not name or r.get("fork"):
            continue
        if login and name.lower() == login.lower():
            continue  # profile README repo
        lang = r.get("language")
        if lang:
            languages[str(lang)] = languages.get(str(lang), 0) + 1
        projects.append(
            {
                "name": name,
                "description": one_line(r.get("description") or "", 240),
                "language": lang or "",
                "topics": [str(t) for t in (r.get("topics") or [])][:10],
                "url": r.get("html_url") or "",
                "homepage": r.get("homepage") or "",
                "stars": int(r.get("stargazers_count") or 0),
                "pushed_at": r.get("pushed_at") or r.get("updated_at") or "",
            }
        )
    projects.sort(key=lambda p: (p["stars"], p["pushed_at"] or ""), reverse=True)
    projects = projects[:15]

    readme = data.get("profile_readme") or ""
    blob_parts = [
        user.get("name") or "",
        user.get("bio") or "",
        user.get("company") or "",
        " ".join(f"{k} ({v})" for k, v in sorted(languages.items(), key=lambda kv: -kv[1])),
    ]
    for p in projects:
        blob_parts.append(
            f"{p['name']}: {p['description']} lang={p['language']} topics={' '.join(p['topics'])}"
        )
    blob_parts.append(readme[:4000])
    blob = clean_text("\n".join(x for x in blob_parts if x))

    return {
        "name": user.get("name") or login or fallback_handle,
        "headline": one_line(user.get("bio") or "", 200),
        "location": one_line(user.get("location") or "", 120),
        "summary": one_line(user.get("bio") or "", 500),
        "projects": projects,
        "languages": languages,
        "links": {
            "github": user.get("html_url") or (f"https://github.com/{login}" if login else ""),
            "website": user.get("blog") or "",
            "twitter": f"https://twitter.com/{user['twitter_username']}" if user.get("twitter_username") else "",
        },
        "blob": blob,
    }
