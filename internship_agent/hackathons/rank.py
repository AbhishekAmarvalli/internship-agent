"""Ranking, cross-source dedupe and near-me labels for hackathons.

Score (0–100) = 100 * (
    skills_weight    * skills_fit     +  # profile skills found in title/themes/description
    relevance_weight * relevance_fit  +  # stated learning goals + focus domains
    access_weight    * access_fit     +  # online, near me (home country/city) or far away
    cost_weight      * cost_fit       +  # free > fee not stated > paid
    timing_weight    * timing_fit     +  # actionable deadline
    beginner_weight  * beginner_fit      # student/beginner-friendly signals
) * gate_multiplier

Facts come only from the source adapters. Labels never invent a city, fee or
date: unknown values stay "verify" and sources disagreeing on a fee are
flagged for manual checking.
"""
from __future__ import annotations

import json
import logging
import re
from datetime import date, datetime
from pathlib import Path
from typing import Any

from ..config import Config
from ..models import Hackathon, Profile
from ..taxonomy import find_skills
from ..textutil import utc_now
from .feeds import (
    DEFAULT_COST_TEXT,
    SOURCE_LABELS,
    _fmt_range,
    canonical_country,
    collect_hackathons,
    resolve_country,
)

log = logging.getLogger(__name__)

MODE_LABELS: dict[str, str] = {
    "online": "Online",
    "offline": "In person",
    "hybrid": "Hybrid",
    "unknown": "Format not stated — verify",
}
COST_LABELS: dict[str, str] = {
    "free": "Free",
    "paid": "Paid",
    "unknown": "Fee not stated",
}
SOURCE_PRIORITY: dict[str, int] = {
    "devfolio": 4,
    "unstop": 4,
    "techfests": 4,
    "hack2skill": 3,
    "mlh": 3,
    "devpost": 2,
    "hackerearth": 2,
    "kaggle": 2,
    "dorahacks": 1,
}
# Weights when beginner-friendliness is preferred; no_preference lowers the
# beginner component (see _effective_weights).
WEIGHTS: dict[str, float] = {
    "skills": 0.34,
    "relevance": 0.16,
    "access": 0.22,
    "cost": 0.12,
    "timing": 0.09,
    "beginner": 0.07,
}
NO_PREFERENCE_BEGINNER_WEIGHT = 0.02
TEAM_BOOST_MAX = 0.08
_PLACEHOLDER_ORGS = {
    "",
    "Devpost host",
    "Unstop host",
    "DoraHacks host",
    "MLH season",
}

# Keyword groups for hackathon themes; matched against title/themes/description.
DOMAIN_HINTS: dict[str, tuple[str, ...]] = {
    "AI/ML": (
        "ai", "artificial intelligence", "machine learning", "ml", "llm", "agent",
        "agents", "generative", "neural", "deep learning", "computer vision", "nlp",
    ),
    "Web/full-stack": (
        "web", "frontend", "front-end", "backend", "back-end", "full stack",
        "fullstack", "api", "apis", "react", "javascript", "saas",
    ),
    "Data": ("data", "analytics", "data science", "sql", "database", "databases", "etl"),
    "Cloud/DevOps": ("cloud", "devops", "kubernetes", "docker", "aws", "serverless", "infrastructure"),
    "Security/Privacy": ("security", "cybersecurity", "cyber security", "privacy", "cyber"),
    "Systems/C++": ("systems", "c++", "embedded", "rust", "operating system", "iot", "hardware"),
    "Mobile": ("mobile", "android", "ios", "flutter", "react native"),
    "Social good/Health": (
        "social good", "health", "healthcare", "healthtech", "climate", "sustainability",
        "education", "accessibility", "civic", "nonprofit", "non-profit", "wellness",
    ),
    "Open source/Dev tools": ("open source", "open-source", "developer tool", "developer tools", "devtool"),
    "Web3/Blockchain": ("web3", "blockchain", "solana", "ethereum", "smart contract", "defi", "crypto"),
    "Fintech": ("fintech", "finance", "payments", "banking"),
    "Quantum": ("quantum",),
}

_ELIG_POSITIVE: tuple[str, ...] = (
    "open to all", "open for all", "anyone can", "all students", "students from any",
    "undergraduate students", "college students", "university students", "student teams",
    "students and professionals", "beginners welcome", "beginners are welcome",
    "no experience required", "no prior experience", "students only", "for students",
    "high school students", "high-school students",
)
# (key, pattern, message, severity). "hard" restrictions explicitly exclude a
# B.Tech student and are hidden under eligibility_policy = "hide_mismatches"
# (kept with a caveat + lower rank under "warn"). "soft" restrictions are
# always kept with a caveat (women-only, 18+, India-residency); invite-only is
# handled separately as a score gate.
_ELIG_RESTRICTIONS: tuple[tuple[str, str, str, str], ...] = (
    (
        "high_school",
        r"\bhigh[- ]?school(?:ers| students?)?\s+only\b|\b(?:only\s+for|open\s+only\s+to|exclusively\s+for)\s+high[- ]?school",
        "Listing says high-school students only — verify you qualify",
        "hard",
    ),
    (
        "women_only",
        r"\bwomen[- ]only\b|\bonly\s+for\s+women\b|\bfemale\s+students?\s+only\b",
        "Listing says women-only — verify whether you qualify",
        "soft",
    ),
    (
        "phd_only",
        r"\b(?:phd|doctoral)\s+students?\s+only\b|\bopen\s+only\s+to\s+phd\b",
        "Listing says PhD students only — verify you qualify",
        "hard",
    ),
    (
        "postgraduate_only",
        r"\bpostgraduate\s+students?\s+only\b|\bpg\s+students?\s+only\b",
        "Listing says postgraduate students only — verify you qualify",
        "hard",
    ),
    (
        "professionals_only",
        r"\bworking\s+professionals?\s+only\b|\bprofessionals?\s+only\b",
        "Listing says working professionals only — verify you qualify",
        "hard",
    ),
    (
        "age_18_plus",
        r"\bmust\s+be\s+18\b|\b18\+\s*only\b|\bage\s+18\s+or\s+older\b",
        "Listing mentions an 18+ age requirement — verify you qualify",
        "soft",
    ),
    (
        "startups_only",
        r"\bstartups?\s+only\b",
        "Listing mentions startups only — verify you qualify",
        "hard",
    ),
    (
        "us_residency",
        r"\b(?:us|usa|united\s+states)\s+(?:residents?|citizens?)\s+only\b|\bmust\s+be\s+(?:a\s+)?(?:resident|citizen)\s+of\s+the\s+(?:us|usa|united\s+states)\b|\bmust\s+be\s+(?:based|located)\s+in\s+the\s+(?:us|usa|united\s+states)\b",
        "Listing mentions a US residency requirement — verify you qualify",
        "hard",
    ),
    (
        "india_residency",
        r"\bindia\s+only\b|\bindian\s+residents?\s+only\b|\bmust\s+be\s+(?:based|located)\s+in\s+india\b",
        "Listing says India-based participants only — verify you qualify",
        "soft",
    ),
    (
        "eu_residency",
        r"\b(?:eu|europe)\s+(?:residents?|citizens?)\s+only\b|\bmust\s+be\s+(?:based|located)\s+in\s+(?:the\s+)?eu\b",
        "Listing mentions an EU residency requirement — verify you qualify",
        "hard",
    ),
    (
        "foreign_residency",
        r"\b(?:uk|united\s+kingdom|canada|australia|singapore)\s+(?:residents?|citizens?)\s+only\b|\bmust\s+be\s+(?:based|located)\s+in\s+(?:the\s+)?(?:uk|united\s+kingdom|canada|australia|singapore)\b",
        "Listing mentions a foreign residency requirement — verify you qualify",
        "hard",
    ),
)

_BEGINNER_HINTS: tuple[str, ...] = (
    "beginner", "beginners", "beginner friendly", "beginner-friendly", "first-time",
    "first time", "no experience", "mentor", "mentorship", "workshop", "learning",
)
_STUDENT_HINTS: tuple[str, ...] = (
    "student", "students", "university", "college", "campus", "undergrad", "undergraduate",
)


def _clamp(value: float, lo: float = 0.0, hi: float = 1.0) -> float:
    return max(lo, min(hi, value))


def _has_phrase(blob: str, phrase: str) -> bool:
    return re.search(r"(?<![a-z0-9])" + re.escape(phrase) + r"(?![a-z0-9])", blob) is not None


def _parse_iso(value: str | None) -> date | None:
    if not value:
        return None
    try:
        return date.fromisoformat(str(value)[:10])
    except ValueError:
        return None


def _fmt_day(iso: str) -> str:
    d = date.fromisoformat(iso)
    return f"{d.strftime('%b')} {d.day}, {d.year}"


def _days_word(n: int) -> str:
    return "day" if n == 1 else "days"


def _text_blob(h: Hackathon) -> str:
    return " ".join(
        p for p in (
            h.title, h.org, h.location, h.city, h.region, h.country, h.venue,
            h.description, h.prize_text, h.eligibility_text, h.team_text,
            " ".join(h.themes), " ".join(h.skills),
        ) if p
    )


# --------------------------------------------------------------------------- #
# Location: online vs near me vs outside home country vs not stated
# --------------------------------------------------------------------------- #
def classify_location(h: Hackathon, cfg: Config) -> dict[str, Any]:
    """Return the near-me classification for one hackathon (pure; never invents a city)."""
    ha = cfg.hackathons
    home_country = canonical_country(ha.home_country) or "India"
    home_city = (ha.home_city or "").strip()
    home_region = (ha.home_region or "").strip()

    if h.mode == "online":
        return {
            "tier": "online",
            "near_me": False,
            "label": "Online — join from anywhere",
            "note": "No travel needed. Check time zone and eligibility on the official page.",
            "country": "",
        }

    country = canonical_country(h.country) or resolve_country(
        city=h.city, region=h.region, location=h.location or h.venue
    )
    blob = " ".join(x for x in (h.city, h.region, h.location, h.venue) if x).casefold()
    in_home = bool(country) and country.casefold() == home_country.casefold()

    if in_home:
        if home_city or home_region:
            city_ok = bool(home_city) and (
                (h.city or "").strip().casefold() == home_city.casefold()
                or _has_phrase(blob, home_city.casefold())
            )
            region_ok = bool(home_region) and (
                (h.region or "").strip().casefold() == home_region.casefold()
                or _has_phrase(blob, home_region.casefold())
            )
            if city_ok:
                place = h.city or home_city
                return {
                    "tier": "near",
                    "near_me": True,
                    "label": f"Near you — {place}, {country}",
                    "note": f"In {country} and matches your saved home city ({home_city}).",
                    "country": country,
                }
            if not home_city and region_ok:
                return {
                    "tier": "near",
                    "near_me": True,
                    "label": f"Near you — {h.region or home_region}, {country}",
                    "note": f"In {country} and matches your saved home region ({home_region}).",
                    "country": country,
                }
            return {
                "tier": "home_country",
                "near_me": False,
                "label": f"In {country} — not near {home_city or home_region} (verify)",
                "note": (
                    f"Country is {country}, but the listing does not confirm it is near your "
                    f"saved home location ({home_city or home_region})."
                ),
                "country": country,
            }
        place = h.city or h.region or h.venue or home_country
        suffix = "" if country.casefold() in place.casefold() else f", {country}"
        return {
            "tier": "near",
            "near_me": True,
            "label": f"Near you — {place}{suffix}",
            "note": (
                f"In {home_country}, your saved home country. No home city is saved, so "
                "near-me means the same country — check the exact venue."
            ),
            "country": country,
        }

    if country:
        hybrid_note = " Hybrid events usually have an online option — verify." if h.mode == "hybrid" else ""
        return {
            "tier": "abroad",
            "near_me": False,
            "label": f"Outside {home_country} — not near you",
            "note": f"Listed location is in {country}.{hybrid_note}",
            "country": country,
        }
    return {
        "tier": "unknown",
        "near_me": False,
        "label": "Location not stated — verify",
        "note": "The listing does not state where the in-person event is held.",
        "country": "",
    }


# --------------------------------------------------------------------------- #
# Timing, eligibility and cost facts
# --------------------------------------------------------------------------- #
def effective_deadline(h: Hackathon, today: date) -> tuple[date | None, str]:
    """Return (deadline, kind) where kind is registration | submission | event start | end."""
    reg = _parse_iso(h.reg_deadline)
    if reg is not None:
        return reg, "registration"
    starts = _parse_iso(h.starts_at)
    ends = _parse_iso(h.ends_at)
    if starts and ends and starts <= today <= ends:
        return ends, "submission"
    if starts and starts > today:
        return starts, "event start"
    if ends:
        return ends, "end"
    return None, ""


def _timing_status(
    h: Hackathon, today: date
) -> tuple[str, str, int | None, bool, str, date | None, str]:
    """Return (status, status_label, days_left, expired, deadline_text, deadline, kind)."""
    deadline, kind = effective_deadline(h, today)
    if deadline is None:
        return "unknown", "Dates not stated — verify", None, False, "", None, ""
    days = (deadline - today).days
    when = _fmt_day(deadline.isoformat())
    left = f"{days} {_days_word(days)} left"
    if kind == "registration" and days < 0:
        return (
            "reg_closed",
            f"Registration deadline passed ({when}) — verify",
            days,
            True,
            f"Registration closed {when}",
            deadline,
            kind,
        )
    if kind == "submission" and h.starts_at and h.starts_at <= today.isoformat():
        if days >= 0:
            label = f"In progress — submission closes {when} ({left})"
            return "in_progress", label, days, False, f"Submission closes {when}", deadline, kind
        return "ended", f"Event ended {when} — verify", days, True, f"Ended {when}", deadline, kind
    if days < 0:
        return "ended", f"Event ended {when} — verify", days, True, f"Ended {when}", deadline, kind
    if days == 0:
        if kind == "event start":
            return "closing_soon", f"Starts today ({when})", 0, False, f"Starts {when}", deadline, kind
        what = "Registration closes" if kind == "registration" else "Deadline"
        return "closing_soon", f"{what} today ({when})", 0, False, f"{what} {when}", deadline, kind
    if days <= 7:
        if kind == "registration":
            label = f"Registration closes {when} ({left})"
        elif kind == "event start":
            label = f"Starts {when} ({left})"
        elif kind == "submission":
            label = f"Submission closes {when} ({left})"
        else:
            label = f"Ends {when} ({left})"
        return "closing_soon", label, days, False, label, deadline, kind
    if kind == "registration":
        return "upcoming", f"Registration closes {when} ({left})", days, False, f"Registration closes {when}", deadline, kind
    if kind == "event start":
        return "upcoming", f"Starts {when} ({left})", days, False, f"Starts {when}", deadline, kind
    if kind == "submission":
        return "upcoming", f"Submission closes {when} ({left})", days, False, f"Submission closes {when}", deadline, kind
    return "upcoming", f"Ends {when} ({left})", days, False, f"Ends {when}", deadline, kind


def assess_eligibility(h: Hackathon) -> dict[str, Any]:
    """Return structured eligibility info from explicit listing wording only.

    ``hard`` restrictions explicitly exclude a B.Tech student (high-school-only,
    PhD-only, postgraduate-only, professionals-only, startups-only,
    foreign-residency-only). ``soft`` restrictions are kept with a caveat.
    """
    blob = _text_blob(h).casefold()
    caveats: list[str] = []
    hard: list[dict[str, str]] = []
    soft: list[dict[str, str]] = []
    for key, pattern, message, severity in _ELIG_RESTRICTIONS:
        if not re.search(pattern, blob, re.I):
            continue
        entry = {"key": key, "message": message}
        if severity == "hard":
            if not any(x["key"] == key for x in hard):
                hard.append(entry)
        else:
            if not any(x["key"] == key for x in soft):
                soft.append(entry)
        if message not in caveats:
            caveats.append(message)
    explicit = (h.eligibility_text or "").strip()
    positive = next((p for p in _ELIG_POSITIVE if _has_phrase(blob, p)), "")
    if explicit:
        note = explicit if len(explicit) <= 120 else explicit[:119].rstrip() + "…"
        if positive and positive not in note.casefold():
            note = f"{note} (listing text)"
    elif positive:
        note = f"Listing mentions “{positive}” — verify the exact criteria"
    elif caveats:
        note = "Eligibility restrictions mentioned — verify you qualify"
    elif h.mode == "unknown":
        note = "Eligibility not stated — verify"
    else:
        note = "Eligibility not stated — verify students can participate"
    if not explicit and not positive and not caveats and not h.invite_only:
        caveats.append("Eligibility not stated by the source — check that students can participate")
    if h.invite_only and not any("invite" in c.casefold() for c in caveats):
        caveats.append("Invite-only listing — you need an invitation to join")
    return {"note": note, "caveats": caveats, "hard": hard, "soft": soft}


def eligibility_info(h: Hackathon) -> tuple[str, list[str]]:
    """Return (eligibility_note, caveats) from explicit listing wording only."""
    info = assess_eligibility(h)
    return info["note"], info["caveats"]


def _effective_weights(cfg: Config) -> dict[str, float]:
    """Normalised weights for the configured beginner preference."""
    base = dict(WEIGHTS)
    if cfg.hackathons.beginner_preference == "no_preference":
        base["beginner"] = NO_PREFERENCE_BEGINNER_WEIGHT
    total = sum(base.values()) or 1.0
    return {k: v / total for k, v in base.items()}


def _team_fit(h: Hackathon, cfg: Config) -> float:
    """How well the event fits the solo-or-small-teams preference (0..1)."""
    if cfg.hackathons.team_preference != "solo_or_small":
        return 0.0
    blob = (h.team_text or "").casefold()
    team_min = h.team_min
    team_max = h.team_max
    solo_ok = (team_min is not None and team_min <= 1) or any(
        k in blob for k in ("solo", "individual")
    )
    if solo_ok and (team_max is None or team_max <= 4):
        return 1.0
    if team_max is not None and team_max <= 4:
        return 0.8
    if solo_ok:
        return 0.7
    if team_max is not None and team_max <= 6:
        return 0.45
    if team_max is not None and team_max <= 8:
        return 0.25
    return 0.0


def _cost_fit(h: Hackathon) -> float:
    if h.cost == "free":
        return 1.0
    if h.cost == "paid":
        return 0.5
    return 0.72


def _access_fit(h: Hackathon, loc: dict[str, Any]) -> float:
    tier = loc.get("tier")
    if h.mode == "online":
        return 1.0
    if h.mode == "offline":
        return {"near": 1.0, "home_country": 0.65, "abroad": 0.2, "unknown": 0.45}.get(tier, 0.45)
    if h.mode == "hybrid":
        return {"near": 0.95, "home_country": 0.8, "abroad": 0.62, "unknown": 0.55}.get(tier, 0.55)
    return 0.5


def _timing_fit(days_left: int | None) -> float:
    if days_left is None:
        return 0.55
    if days_left < 0:
        return 0.05
    if days_left <= 7:
        return 0.95
    if days_left <= 21:
        return 1.0
    if days_left <= 45:
        return 0.9
    if days_left <= 90:
        return 0.75
    if days_left <= 180:
        return 0.55
    return 0.4


def _beginner_fit(h: Hackathon, blob: str) -> float:
    fit = 0.55
    if any(_has_phrase(blob, hint) for hint in _BEGINNER_HINTS):
        fit += 0.25
    if any(_has_phrase(blob, hint) for hint in _STUDENT_HINTS):
        fit += 0.1
    if h.team_text or _has_phrase(blob, "team") or _has_phrase(blob, "teams"):
        fit += 0.05
    if h.source == "mlh":
        # MLH seasons are student hackathon leagues.
        fit += 0.05
    return _clamp(fit)


# --------------------------------------------------------------------------- #
# Scoring
# --------------------------------------------------------------------------- #
def _allowed_skills(profile: Profile, cfg: Config) -> tuple[set[str], dict[str, float]]:
    allowed: set[str] = set(profile.skills or [])
    weights: dict[str, float] = {name: 1.0 for name in (profile.skills or [])}
    for name, value in (profile.skill_weights or {}).items():
        weights[name] = float(value)
    focus_text = " ".join(cfg.paid_oss.focus_skills or [])
    for sk, _ in find_skills(focus_text):
        allowed.add(sk.name)
        weights.setdefault(sk.name, float(sk.weight))
    return allowed, weights


def _match_domains(blob: str) -> list[str]:
    hits: list[str] = []
    for domain, hints in DOMAIN_HINTS.items():
        if any(_has_phrase(blob, hint) for hint in hints):
            hits.append(domain)
    return hits


def score_hackathon(
    h: Hackathon,
    profile: Profile,
    cfg: Config,
    now: datetime,
    *,
    allowed_skills: set[str] | None = None,
    skill_weights: dict[str, float] | None = None,
) -> dict[str, Any]:
    """Score one hackathon (0–100) and return a ranked dict with only source-backed facts."""
    if allowed_skills is None or skill_weights is None:
        allowed_skills, skill_weights = _allowed_skills(profile, cfg)
    today = now.date()
    blob = _text_blob(h).casefold()

    # --- skills -------------------------------------------------------------
    found = find_skills(_text_blob(h))
    matched_objs = [(sk, n) for sk, n in found if sk.name in allowed_skills]
    matched_objs.sort(key=lambda kv: (-(skill_weights.get(kv[0].name, kv[0].weight)), kv[0].name))
    matched_skills = [sk.name for sk, _ in matched_objs]
    skill_total = sum(skill_weights.get(sk.name, sk.weight) for sk, _ in matched_objs)
    skills_fit = _clamp(skill_total / 4.0)

    # --- learning goals + domains ------------------------------------------
    goal_names = {sk.name for sk, _ in find_skills(" ".join(cfg.paid_oss.learning_goals or []))}
    matched_learning = [name for name in matched_skills if name in goal_names]
    matched_domains = _match_domains(blob)
    learning_fit = _clamp(len(matched_learning) / 2.0)
    domain_fit = _clamp(len(matched_domains) / 3.0)
    relevance_fit = _clamp(0.6 * learning_fit + 0.4 * domain_fit)

    # --- access, cost, timing, beginner ------------------------------------
    loc = classify_location(h, cfg)
    if loc.get("country") and not h.country:
        h.country = loc["country"]
    access_fit = _access_fit(h, loc)
    cost_fit = _cost_fit(h)
    status, status_label, days_left, expired, deadline_text, deadline, deadline_kind = _timing_status(h, today)
    timing_fit = _timing_fit(days_left)
    beginner_fit = _beginner_fit(h, blob)

    w = _effective_weights(cfg)
    raw_score = 100.0 * (
        w["skills"] * skills_fit
        + w["relevance"] * relevance_fit
        + w["access"] * access_fit
        + w["cost"] * cost_fit
        + w["timing"] * timing_fit
        + w["beginner"] * beginner_fit
    )

    elig = assess_eligibility(h)
    elig_note = elig["note"]
    elig_caveats = elig["caveats"]
    hard_keys = [x["key"] for x in elig["hard"]]
    soft_keys = [x["key"] for x in elig["soft"]]

    # --- gates / boosts -----------------------------------------------------
    gates: list[str] = []
    multiplier = 1.0
    if h.invite_only:
        multiplier *= 0.55
        gates.append("Invite-only — you need an invitation to join")
    if elig["hard"]:
        if cfg.hackathons.eligibility_policy == "warn":
            multiplier *= 0.6
            gates.append("Explicit eligibility restriction — verify you qualify")
        else:
            # Under hide_mismatches these records are filtered out after scoring.
            multiplier *= 0.6
    if status in ("reg_closed", "ended"):
        multiplier *= 0.5
        if status == "reg_closed":
            gates.append("Registration deadline listed as passed — verify whether late entry is possible")
        else:
            gates.append("Event dates have passed — verify")
    team_fit = _team_fit(h, cfg)
    team_boost = 1.0 + TEAM_BOOST_MAX * team_fit if cfg.hackathons.team_preference == "solo_or_small" else 1.0
    score = round(_clamp(raw_score * multiplier * team_boost, 0.0, 100.0), 1)

    # --- explanation --------------------------------------------------------
    caveats: list[str] = []

    def add_caveat(message: str) -> None:
        message = (message or "").strip()
        if message and message not in caveats:
            caveats.append(message)

    for c in h.caveats or []:
        add_caveat(c)
    for c in elig_caveats:
        add_caveat(c)
    if h.mode in ("offline", "hybrid") and loc.get("tier") == "unknown":
        add_caveat("Location not stated — verify where the in-person event is held")

    cost = h.cost if h.cost in ("free", "paid") else "unknown"
    if cost == "paid":
        fee_text = h.cost_text or "Paid — amount not stated (verify)"
        add_caveat("Paid registration listed — confirm the fee, refund terms and what it covers before paying")
    elif cost == "free":
        if not any(
            ("free registration" in c.casefold() or "travel" in c.casefold() or "no registration payment" in c.casefold())
            for c in caveats
        ):
            add_caveat("Free registration per the source — travel, food or stay costs may still apply")
    else:
        add_caveat("Registration fee is not stated by the source — verify on the official page before committing")

    reasons: list[str] = []
    if matched_skills:
        reasons.append(f"Matches your skills: {', '.join(matched_skills[:6])}")
    else:
        reasons.append("No direct overlap with your recorded skills — explore if the theme interests you")
    if matched_learning:
        reasons.append(f"Builds your learning goals: {', '.join(matched_learning[:5])}")
    if matched_domains:
        reasons.append(f"Themes: {', '.join(matched_domains[:4])}")
    mode_label = MODE_LABELS.get(h.mode, MODE_LABELS["unknown"])
    if h.mode == "online":
        reasons.append(loc["label"])
    elif h.mode == "hybrid":
        reasons.append(f"Hybrid · {loc['label']}")
    else:
        reasons.append(str(loc["label"]))
    if cost == "free":
        reasons.append(f"Free: {h.cost_text or 'Free registration (verify)'}")
    elif cost == "paid":
        reasons.append(f"Paid: {h.cost_text or 'Paid — amount not stated (verify)'}")
    else:
        reasons.append("Fee not stated — verify on the official page")
    if status_label:
        date_bit = f" · {h.date_text}" if h.date_text and h.date_text not in status_label else ""
        reasons.append(f"{status_label}{date_bit}")
    if h.prize_text:
        reasons.append(f"Prize: {h.prize_text}")
    if h.team_text:
        reasons.append(h.team_text)
    if team_fit > 0:
        reasons.append(
            f"Team fit: {h.team_text or 'solo or small teams allowed'}"
            + (" (eligible for your solo/small-team preference)" if team_fit >= 0.8 else "")
        )
    if h.also_on:
        reasons.append(f"Also listed on {', '.join(h.also_on)}")

    breakdown = {
        "skills": round(skills_fit, 3),
        "relevance": round(relevance_fit, 3),
        "access": round(access_fit, 3),
        "cost": round(cost_fit, 3),
        "timing": round(timing_fit, 3),
        "beginner": round(beginner_fit, 3),
        "team_fit": round(team_fit, 3),
        "team_boost": round(team_boost, 3),
        "matched_skills": matched_skills[:12],
        "matched_learning": matched_learning[:8],
        "matched_domains": matched_domains,
        "eligibility_hard": hard_keys,
        "eligibility_soft": soft_keys,
        "weights": {k: round(v, 3) for k, v in w.items()},
        "raw_score": round(raw_score, 1),
        "multiplier": round(multiplier, 3),
        "gates": gates,
    }

    description = (h.description or "").strip()
    if len(description) > 360:
        description = description[:359].rstrip() + "…"

    return {
        "id": h.id,
        "source": h.source,
        "source_label": SOURCE_LABELS.get(h.source, h.source),
        "also_on": list(h.also_on),
        "title": h.title,
        "org": h.org,
        "url": h.url,
        "apply_url": h.apply_url or h.url,
        "mode": h.mode,
        "mode_label": mode_label,
        "location": h.location,
        "city": h.city,
        "region": h.region,
        "country": h.country,
        "venue": h.venue,
        "near_me": bool(loc["near_me"]),
        "location_tier": loc["tier"],
        "near_label": loc["label"],
        "location_note": loc["note"],
        "starts_at": h.starts_at,
        "ends_at": h.ends_at,
        "date_text": h.date_text or _fmt_range(h.starts_at, h.ends_at),
        "reg_deadline": h.reg_deadline,
        "deadline": deadline.isoformat() if deadline else None,
        "deadline_kind": deadline_kind,
        "deadline_text": deadline_text,
        "days_left": days_left,
        "status": status,
        "status_label": status_label,
        "cost": cost,
        "cost_label": COST_LABELS[cost],
        "cost_text": h.cost_text or DEFAULT_COST_TEXT,
        "cost_evidence": h.cost_evidence,
        "fee_amount": h.fee_amount,
        "fee_currency": h.fee_currency,
        "prize_text": h.prize_text,
        "themes": list(h.themes),
        "skills": list(h.skills),
        "team_text": h.team_text,
        "team_min": h.team_min,
        "team_max": h.team_max,
        "eligibility_text": h.eligibility_text,
        "eligibility_note": elig_note,
        "eligibility_hard": hard_keys,
        "eligibility_soft": soft_keys,
        "description": description,
        "caveats": caveats,
        "reasons": reasons,
        "score": score,
        "expired": bool(expired),
        "breakdown": breakdown,
        "fetched_at": h.fetched_at,
    }


def rank_hackathons(
    items: list[Hackathon],
    profile: Profile,
    cfg: Config,
    now: datetime | None = None,
) -> list[dict[str, Any]]:
    """Score and sort hackathons (highest score, then soonest deadline, then title)."""
    now = now or utc_now()
    allowed, weights = _allowed_skills(profile, cfg)
    rows = [
        score_hackathon(h, profile, cfg, now, allowed_skills=allowed, skill_weights=weights)
        for h in items
    ]
    rows.sort(
        key=lambda r: (
            -float(r.get("score") or 0),
            str(r.get("deadline") or "9999-12-31"),
            str(r.get("title") or "").casefold(),
        )
    )
    return rows


def compact_hackathon_item(item: dict[str, Any]) -> dict[str, Any]:
    """Keep the fields the dashboard/CLI/digest need (description already capped)."""
    keep = (
        "id", "source", "source_label", "also_on", "title", "org", "url", "apply_url",
        "mode", "mode_label", "location", "city", "region", "country", "venue",
        "near_me", "location_tier", "near_label", "location_note",
        "starts_at", "ends_at", "date_text", "reg_deadline", "deadline", "deadline_kind",
        "deadline_text", "days_left", "status", "status_label",
        "cost", "cost_label", "cost_text", "cost_evidence", "fee_amount", "fee_currency",
        "prize_text", "themes", "skills", "team_text", "team_min", "team_max",
        "eligibility_text", "eligibility_note", "eligibility_hard", "eligibility_soft",
        "description", "caveats", "reasons", "score", "breakdown", "fetched_at",
    )
    out = {k: item.get(k) for k in keep}
    breakdown = item.get("breakdown") or {}
    out["breakdown"] = {
        k: breakdown.get(k)
        for k in (
            "skills", "relevance", "access", "cost", "timing", "beginner",
            "team_fit", "team_boost", "matched_skills", "matched_learning", "matched_domains",
            "eligibility_hard", "eligibility_soft",
            "weights", "raw_score", "multiplier", "gates",
        )
        if k in breakdown
    }
    return out


# --------------------------------------------------------------------------- #
# Cross-source dedupe (same event listed on MLH + DoraHacks + Devfolio, etc.)
# --------------------------------------------------------------------------- #
def _norm_title(title: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", (title or "").casefold()).strip()


def _dates_compatible(a: Hackathon, b: Hackathon) -> bool:
    # Some sources track a long submission window (e.g. DoraHacks starts the
    # timeline at registration) while others list the event weekend; matching
    # end dates identify the same event even if start dates differ.
    ends_a, ends_b = _parse_iso(a.ends_at), _parse_iso(b.ends_at)
    if ends_a and ends_b:
        return abs((ends_a - ends_b).days) <= 21
    starts_a, starts_b = _parse_iso(a.starts_at), _parse_iso(b.starts_at)
    if starts_a and starts_b:
        return abs((starts_a - starts_b).days) <= 21
    return True


def _richness(h: Hackathon) -> int:
    score = SOURCE_PRIORITY.get(h.source, 0)
    if h.mode == "online" or h.country:
        score += 3
    if h.cost != "unknown":
        score += 3
    if h.description:
        score += 2
    if h.reg_deadline:
        score += 1
    if h.prize_text:
        score += 1
    if h.team_text:
        score += 1
    if h.city:
        score += 1
    return score


def _prune_caveats(h: Hackathon) -> None:
    kept: list[str] = []
    for caveat in h.caveats:
        low = caveat.casefold()
        if "date" in low and "not stated" in low and (h.starts_at or h.ends_at):
            continue
        if "location not stated" in low and (h.location or h.country or h.venue):
            continue
        if "location country not stated" in low and h.country:
            continue
        if "format not stated" in low and h.mode != "unknown":
            continue
        if "registration deadline not stated" in low and h.reg_deadline:
            continue
        if "not open yet" in low and h.starts_at and _parse_iso(h.starts_at) and h.starts_at <= utc_now().date().isoformat():
            continue
        if caveat not in kept:
            kept.append(caveat)
    h.caveats = kept


def _merge_group(group: list[Hackathon]) -> Hackathon:
    ordered = sorted(group, key=lambda h: (-_richness(h), h.title.casefold(), h.id))
    merged = Hackathon.from_dict(ordered[0].to_dict())
    also: list[str] = list(merged.also_on)
    fee_conflict = False
    for other in ordered[1:]:
        label = SOURCE_LABELS.get(other.source, other.source)
        if other.source != merged.source and label not in also:
            also.append(label)
        if merged.mode == "unknown" and other.mode != "unknown":
            merged.mode = other.mode
        if merged.mode != "online":
            if not merged.city and other.city:
                merged.city = other.city
            if not merged.region and other.region:
                merged.region = other.region
            if not merged.venue and other.venue:
                merged.venue = other.venue
            if (not merged.location or merged.location == "Location not stated — verify") and other.location and other.location != "Online":
                merged.location = other.location
        if not merged.country and other.country:
            merged.country = other.country
        if not merged.starts_at and other.starts_at:
            merged.starts_at = other.starts_at
        if not merged.ends_at and other.ends_at:
            merged.ends_at = other.ends_at
        if not merged.reg_deadline and other.reg_deadline:
            merged.reg_deadline = other.reg_deadline
        if not fee_conflict:
            if other.cost != "unknown" and merged.cost == "unknown":
                merged.cost = other.cost
                merged.cost_text = other.cost_text
                merged.cost_evidence = other.cost_evidence
                merged.fee_amount = other.fee_amount
                merged.fee_currency = other.fee_currency
            elif other.cost != "unknown" and merged.cost != "unknown" and other.cost != merged.cost:
                fee_conflict = True
                merged.cost = "unknown"
                merged.cost_text = DEFAULT_COST_TEXT
                merged.cost_evidence = ""
                merged.fee_amount = None
                merged.fee_currency = ""
        if other.description and len(other.description) > len(merged.description):
            merged.description = other.description
        if not merged.prize_text and other.prize_text:
            merged.prize_text = other.prize_text
        if not merged.team_text and other.team_text:
            merged.team_text = other.team_text
        if merged.team_min is None and other.team_min is not None:
            merged.team_min = other.team_min
        if merged.team_max is None and other.team_max is not None:
            merged.team_max = other.team_max
        if not merged.eligibility_text and other.eligibility_text:
            merged.eligibility_text = other.eligibility_text
        if merged.org in _PLACEHOLDER_ORGS and other.org and other.org not in _PLACEHOLDER_ORGS:
            merged.org = other.org
        if (not merged.apply_url or merged.apply_url == merged.url) and other.apply_url and other.apply_url != other.url:
            merged.apply_url = other.apply_url
        for theme in other.themes:
            if theme and theme not in merged.themes:
                merged.themes.append(theme)
        for skill in other.skills:
            if skill and skill not in merged.skills:
                merged.skills.append(skill)
        for caveat in other.caveats:
            if caveat and caveat not in merged.caveats:
                merged.caveats.append(caveat)
    if merged.mode == "online":
        merged.location = "Online"
        merged.city = merged.region = merged.country = merged.venue = ""
    elif not merged.location or merged.location == "Location not stated — verify":
        merged.location = ", ".join(
            x for x in (merged.city, merged.region, merged.country) if x
        ) or merged.venue or "Location not stated — verify"
    if merged.starts_at or merged.ends_at:
        merged.date_text = _fmt_range(merged.starts_at, merged.ends_at)
    if not merged.team_text and (merged.team_min or merged.team_max):
        lo = merged.team_min or 0
        hi = merged.team_max or 0
        if hi and lo > 1:
            merged.team_text = f"Teams of {lo}–{hi}"
        elif hi:
            merged.team_text = f"Up to {hi} members"
        elif lo:
            merged.team_text = f"At least {lo} members"
    if fee_conflict:
        merged.caveats.append("Sources disagree on whether there is a registration fee — verify on the official page")
        merged.cost_text = "Sources disagree on the fee — verify on the official page"
    merged.also_on = also
    _prune_caveats(merged)
    return merged


def dedupe_hackathons(items: list[Hackathon]) -> list[Hackathon]:
    """Merge the same event listed on multiple sources (title + compatible dates)."""
    groups: list[list[Hackathon]] = []
    index: dict[str, list[int]] = {}
    for h in items:
        key = _norm_title(h.title)
        placed = False
        if key:
            for gi in index.get(key, []):
                if _dates_compatible(groups[gi][0], h):
                    groups[gi].append(h)
                    placed = True
                    break
        if not placed:
            groups.append([h])
            if key:
                index.setdefault(key, []).append(len(groups) - 1)
    return [_merge_group(group) for group in groups]


# --------------------------------------------------------------------------- #
# Build / persist results
# --------------------------------------------------------------------------- #
def _empty_summary() -> dict[str, Any]:
    return {
        "fetched": 0, "merged": 0, "active": 0, "eligible": 0, "shown": 0, "expired": 0,
        "hidden_paid": 0, "hidden_fee_unknown": 0, "hidden_eligibility": 0,
        "near": 0, "online": 0, "offline": 0, "hybrid": 0, "unknown_mode": 0,
        "free": 0, "paid": 0, "fee_unknown": 0, "by_source": {}, "by_mode": {},
    }


def build_hackathon_results(
    cfg: Config,
    profile: Profile,
    now: datetime | None = None,
    *,
    offline: bool = False,
    force_refresh: bool = False,
) -> dict[str, Any]:
    """Collect, merge, rank, apply policy filters and summarise upcoming hackathons.

    Policy (config ``[hackathons]``):
      * ``fee_policy = "free_only"`` keeps only events explicitly labelled Free;
        paid and fee-not-stated events are hidden and counted in the summary.
      * ``eligibility_policy = "hide_mismatches"`` hides events whose stated
        eligibility explicitly excludes a B.Tech student; soft restrictions stay
        with a caveat. ``warn`` keeps all with a caveat.
    """
    now = now or utc_now()
    today = now.date()
    ha = cfg.hackathons
    home_country = canonical_country(ha.home_country) or "India"
    home = {
        "country": home_country,
        "city": ha.home_city,
        "region": ha.home_region,
        "label": ", ".join(x for x in (ha.home_city, ha.home_region, home_country) if x),
    }
    settings = {
        "min_score": float(ha.min_score),
        "max_dashboard_items": int(ha.max_dashboard_items),
        "weights": {k: round(v, 3) for k, v in _effective_weights(cfg).items()},
        "fee_policy": ha.fee_policy,
        "eligibility_policy": ha.eligibility_policy,
        "team_preference": ha.team_preference,
        "beginner_preference": ha.beginner_preference,
        "home": home,
        "note": (
            "Facts come from public source listings; dates, fees, venues and eligibility "
            "change — re-check the official page before applying."
        ),
    }
    if not ha.enabled:
        return {
            "generated_at": now.isoformat(),
            "enabled": False,
            "home": home,
            "settings": settings,
            "sources": {},
            "summary": _empty_summary(),
            "items": [],
        }

    raw_items, source_status = collect_hackathons(
        cfg, now, offline=offline, force_refresh=force_refresh
    )
    # A cached record may have ended since it was fetched.
    upcoming = [
        h for h in raw_items
        if not (h.ends_at and h.ends_at < today.isoformat())
    ]
    merged = dedupe_hackathons(upcoming)
    ranked = rank_hackathons(merged, profile, cfg, now=now)
    active = [r for r in ranked if not r.get("expired")]
    expired_count = len(ranked) - len(active)

    # ---- policy: fee (only events explicitly labelled Free by default) -----
    hidden_paid = 0
    hidden_fee_unknown = 0
    if ha.fee_policy == "free_only":
        hidden_paid = sum(1 for r in active if r.get("cost") == "paid")
        hidden_fee_unknown = sum(1 for r in active if r.get("cost") not in ("free", "paid"))
        fee_pool = [r for r in active if r.get("cost") == "free"]
    else:
        fee_pool = list(active)

    # ---- policy: explicit eligibility mismatches ---------------------------
    hidden_eligibility = 0
    if ha.eligibility_policy == "hide_mismatches":
        hidden_eligibility = sum(1 for r in fee_pool if r.get("eligibility_hard"))
        elig_pool = [r for r in fee_pool if not r.get("eligibility_hard")]
    else:
        elig_pool = fee_pool

    min_score = float(ha.min_score)
    eligible = [r for r in elig_pool if float(r.get("score") or 0) >= min_score]
    limit = max(int(ha.max_dashboard_items), int(ha.cli_items), 0)
    if limit <= 0:
        shown = eligible
    else:
        # Best-fit items first, then make sure every eligible near-me event is
        # included (up to 2x the limit) so "Near me" is never emptied by the cap.
        shown = list(eligible[:limit])
        chosen = {r["id"] for r in shown}
        for row in eligible[limit:]:
            if row.get("near_me") and row["id"] not in chosen and len(shown) < limit * 2:
                shown.append(row)
                chosen.add(row["id"])
    items = [compact_hackathon_item(r) for r in shown]

    by_source: dict[str, int] = {}
    by_mode: dict[str, int] = {}
    for r in eligible:
        by_source[r["source"]] = by_source.get(r["source"], 0) + 1
        by_mode[r["mode"]] = by_mode.get(r["mode"], 0) + 1
    summary = {
        "fetched": len(raw_items),
        "merged": len(merged),
        "active": len(active),
        "eligible": len(eligible),
        "shown": len(items),
        "expired": expired_count,
        "hidden_paid": hidden_paid,
        "hidden_fee_unknown": hidden_fee_unknown,
        "hidden_eligibility": hidden_eligibility,
        "near": sum(1 for r in eligible if r.get("near_me")),
        "online": sum(1 for r in eligible if r.get("mode") == "online"),
        "offline": sum(1 for r in eligible if r.get("mode") == "offline"),
        "hybrid": sum(1 for r in eligible if r.get("mode") == "hybrid"),
        "unknown_mode": sum(1 for r in eligible if r.get("mode") == "unknown"),
        "free": sum(1 for r in eligible if r.get("cost") == "free"),
        "paid": sum(1 for r in eligible if r.get("cost") == "paid"),
        "fee_unknown": sum(1 for r in eligible if r.get("cost") == "unknown"),
        "by_source": by_source,
        "by_mode": by_mode,
    }
    return {
        "generated_at": now.isoformat(),
        "enabled": True,
        "home": home,
        "settings": settings,
        "sources": source_status,
        "summary": summary,
        "items": items,
    }


def write_hackathon_results(cfg: Config, results: dict[str, Any]) -> Path:
    path = Path(cfg.hackathons_matches_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(results, indent=1, ensure_ascii=False), encoding="utf-8")
    return path


def load_hackathon_results(cfg: Config) -> dict[str, Any] | None:
    path = Path(cfg.hackathons_matches_path)
    if not path.exists():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    return data if isinstance(data, dict) and isinstance(data.get("items"), list) else None
