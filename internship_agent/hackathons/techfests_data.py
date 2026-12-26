"""Curated university tech fests / campus innovation challenges (India).

Only facts stated on the official programme page are stored here. Dates, team
rules and fees change every edition, so each entry carries a caveat telling the
reader to re-check the official site. You can add your own campus fests without
editing code: drop a JSON list of objects with the same keys into
``data/techfests.json`` (title and url are required; everything else optional).
"""
from __future__ import annotations

import json
import logging
from datetime import datetime
from pathlib import Path
from typing import Any

from ..config import Config
from ..models import Hackathon
from ..textutil import utc_now

log = logging.getLogger(__name__)

VERIFIED_ON = "2026-12-26"

# Facts checked on the official programme page (sih.gov.in) on VERIFIED_ON.
CURATED_TECHFESTS: list[dict[str, Any]] = [
    {
        "id": "techfests:sih",
        "title": "Smart India Hackathon (SIH)",
        "org": "Ministry of Education Innovation Cell (MIC), AICTE",
        "url": "https://www.sih.gov.in/",
        "mode": "offline",
        "location": "India — nodal centres (college SPOC internal round first)",
        "country": "India",
        "date_text": "Next edition dates TBA — 2026 edition team nomination closed 9 Oct 2026",
        "cost": "free",
        "cost_text": "Free to participate for students — Government of India programme (verify current edition)",
        "cost_evidence": "Official SIH programme page: student teams nominated through college SPOCs, no entry fee",
        "prize_text": "Prizes for winning teams — amounts vary by edition (verify on the official page)",
        "themes": [
            "Smart Automation", "MedTech/HealthTech", "Clean & Green Technology",
            "Smart Vehicles", "Robotics and Drones", "Blockchain & Cybersecurity",
            "Smart Education", "Fintech", "Space Technology",
        ],
        "skills": ["Python", "Artificial Intelligence", "Web", "Mobile"],
        "team_text": "Teams of 6 students + 2 mentors (verify current guidelines)",
        "team_min": 6,
        "team_max": 6,
        "eligibility_text": "Students of higher education institutions (HEIs) across India; teams nominated by their college SPOC",
        "description": (
            "Nationwide initiative by the Ministry of Education's Innovation Cell and "
            "AICTE: students form teams through their college SPOC, solve problem "
            "statements from ministries and industries, and present at the Grand Finale."
        ),
        "caveats": [
            "Campus fest programme — dates, problem statements and team rules change every edition; verify on sih.gov.in",
        ],
    },
]


def _as_int(value: Any) -> int | None:
    try:
        n = int(value)
    except (TypeError, ValueError):
        return None
    return n if n > 0 else None


def parse_techfests(records: list[dict[str, Any]], now: datetime | None = None) -> list[Hackathon]:
    """Turn curated fest records into Hackathon rows (facts as written in the record)."""
    now = now or utc_now()
    out: list[Hackathon] = []
    seen: set[str] = set()
    for rec in records or []:
        if not isinstance(rec, dict):
            continue
        title = str(rec.get("title") or "").strip()
        url = str(rec.get("url") or "").strip()
        if not title or not url.startswith(("http://", "https://")):
            continue
        raw_id = str(rec.get("id") or url).strip()
        record_id = raw_id if raw_id.startswith("techfests:") else f"techfests:{raw_id}"
        if record_id in seen:
            continue
        seen.add(record_id)
        caveats = [str(c) for c in (rec.get("caveats") or []) if str(c).strip()]
        if not caveats:
            caveats.append(
                "Curated campus fest — dates and rules change every edition; verify on the official site"
            )
        out.append(
            Hackathon(
                id=record_id,
                source="techfests",
                title=title,
                org=str(rec.get("org") or "").strip(),
                url=url,
                apply_url=str(rec.get("apply_url") or url),
                mode=str(rec.get("mode") or "unknown"),
                location=str(rec.get("location") or ""),
                city=str(rec.get("city") or ""),
                region=str(rec.get("region") or ""),
                country=str(rec.get("country") or ""),
                venue=str(rec.get("venue") or ""),
                starts_at=rec.get("starts_at") or None,
                ends_at=rec.get("ends_at") or None,
                reg_deadline=rec.get("reg_deadline") or None,
                date_text=str(rec.get("date_text") or ""),
                cost=str(rec.get("cost") or "unknown"),
                cost_text=str(rec.get("cost_text") or ""),
                cost_evidence=str(rec.get("cost_evidence") or ""),
                prize_text=str(rec.get("prize_text") or ""),
                themes=[str(t) for t in (rec.get("themes") or []) if str(t).strip()],
                skills=[str(s) for s in (rec.get("skills") or []) if str(s).strip()],
                team_text=str(rec.get("team_text") or ""),
                team_min=_as_int(rec.get("team_min")),
                team_max=_as_int(rec.get("team_max")),
                eligibility_text=str(rec.get("eligibility_text") or ""),
                description=str(rec.get("description") or ""),
                caveats=caveats,
                fetched_at=now.isoformat(),
            )
        )
    return out


def load_extra_techfests(cfg: Config) -> list[dict[str, Any]]:
    """Read user-added campus fests from data/techfests.json (optional)."""
    path: Path = cfg.data_dir / "techfests.json"
    if not path.exists():
        return []
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        log.warning("Could not read %s (ignored): %s", path, exc)
        return []
    if isinstance(data, dict):
        data = data.get("techfests") or []
    if not isinstance(data, list):
        return []
    return [x for x in data if isinstance(x, dict)]


def fetch_techfests(cfg: Config, now: datetime | None = None) -> list[Hackathon]:
    """Curated campus tech fests + any user-maintained entries in data/techfests.json."""
    now = now or utc_now()
    records = list(CURATED_TECHFESTS) + load_extra_techfests(cfg)
    return parse_techfests(records, now=now)
