"""Ranking for paid open-source opportunities.

Score (0–100) = 100 * (
    skill_weight    * skill_fit       +  # overlap with profile + recorded focus skills
    learning_weight * learning_fit    +  # learning goals + preferred domains
    money_weight    * money_fit       +  # pay certainty + pay amount
    speed_weight    * speed_fit       +  # pace (microtask/cohort/project), hours, timing
    access_weight   * access_fit         # remote, India-eligible, student-friendly, no exp needed
)

The ranked "items" list stays the personal top picks (fit first). The separate
"inventory" list retains every open project from every enabled source, sorted
by personal fit, then the expected-reward heuristic (reward × odds × pay
certainty × effort factor, not profit after expenses), then freshness.
"""
from __future__ import annotations

import json
import logging
import re
from datetime import date, datetime
from pathlib import Path
from typing import Any

from ..config import Config
from ..models import OssOpportunity, Profile
from ..taxonomy import find_skills
from ..textutil import utc_now
from .catalog import VERIFIED_ON, curated_catalog
from .enrich import (
    CATEGORY_LABELS,
    EFFORT_FACTOR,
    EFFORT_LABELS,
    PAY_KIND_DETAIL_LABELS,
    PAY_KIND_LABELS,
    PORTFOLIO_LABELS,
    SKILL_LEVEL_LABELS,
    SOURCE_LABELS,
    TRUST_LABELS,
    clarity_from_text,
    effort_label,
    estimate_effort,
    estimate_portfolio_value,
    estimate_skill_level,
    india_payout_caveat,
    inr_note,
    make_dedupe_key,
    merge_duplicate_opportunities,
    parse_dt,
    to_usd,
    usd_to_inr,
)
from .feeds import (
    fetch_bugcrowd,
    fetch_cantina,
    fetch_code4rena,
    fetch_immunefi,
    fetch_opire_bounties,
    fetch_sherlock,
    fetch_superteam,
    load_algora_legacy_imports,
    load_live_cache,
    load_source_cache,
    save_live_cache,
    save_source_cache,
)
from .state import (
    apply_state_to_rows,
    load_state,
    save_state,
    update_state_with_items,
)

log = logging.getLogger(__name__)

KIND_LABELS: dict[str, str] = {
    "mentorship": "Mentorship program",
    "bounty": "Bounty / microtask",
    "fellowship": "Paid fellowship",
    "sponsored_project": "Sponsored project / grant",
    "hackathon": "Hackathon with prizes",
}

PAY_CERTAINTY: dict[str, float] = {
    "guaranteed": 1.0,
    "bounty": 0.8,
    "varies": 0.65,
    "select": 0.55,
    "prize": 0.4,
}

# Neutral placeholder used only for ranking when a source publishes no
# solver/applicant count: treat unknown competition like 8 competitors instead
# of zero. This is an assumption/prior, not a verified or "conservative" bound.
UNKNOWN_COMPETITION_FLOOR = 8
# Sources whose published count is absent or measures activity (submissions,
# findings, entries), never a unique competitor/solver count.
UNKNOWN_COMPETITION_SOURCES = {
    "bugcrowd", "immunefi", "code4rena", "sherlock", "superteam", "cantina",
}

PACE_SCORE: dict[str, float] = {"microtask": 1.0, "cohort": 0.55, "project": 0.35}
INTENSITY_SCORE: dict[str, float] = {
    "flexible": 1.0,
    "part_time": 0.8,
    "full_time": 0.3,
    "unknown": 0.6,
}
AVAILABILITY_SCORE: dict[str, float] = {"open": 1.0, "upcoming": 0.85, "tba": 0.45}

# Live paid-project source order (Algora live is intentionally absent: its
# bounty board is closed; optional legacy records are imported locally).
LIVE_SOURCES: tuple[str, ...] = (
    "opire",
    "superteam",
    "cantina",
    "code4rena",
    "sherlock",
    "bugcrowd",
    "immunefi",
)
NEW_SOURCE_FETCHERS = {
    "superteam": fetch_superteam,
    "cantina": fetch_cantina,
    "code4rena": fetch_code4rena,
    "sherlock": fetch_sherlock,
    "bugcrowd": fetch_bugcrowd,
    "immunefi": fetch_immunefi,
}
SOURCE_CATEGORY_DEFAULT = {
    "curated": "curated",
    "opire": "open_source_bounties",
    "superteam": "web3_tasks",
    "cantina": "security_bounties",
    "code4rena": "audit_contests",
    "sherlock": "audit_contests",
    "bugcrowd": "security_bounties",
    "immunefi": "security_bounties",
    "algora_legacy": "legacy_algora",
}

LEARNING_PATTERNS: dict[str, str] = {
    "ml/ai research": (
        r"\bml\b|\bai\b|machine learning|artificial intelligence|pytorch|\btorch\b|"
        r"tensorflow|\bllm\b|agent|neural|data science|\bresearch\b|model|"
        r"scikit|sparse|gnn|vision|\bnlp\b"
    ),
    "backend/apis": (
        r"backend|back-end|\bapi\b|apis|rest|server|django|flask|fastapi|spring|"
        r"express|node\.?js|microservice|database|\bsql\b|endpoint|library|sdk"
    ),
    "data engineering": (
        r"data pipeline|etl|elt|data engineering|\bsql\b|pandas|spark|airflow|"
        r"kafka|analytics|database|mysql|postgres|data analysis|data set|dataset"
    ),
    "cloud/devops": (
        r"cloud|devops|kubernetes|k8s|docker|ci/cd|github actions|terraform|"
        r"linux|infrastructure|\baws\b|\bgcp\b|azure|container|deployment"
    ),
    "security/privacy": (
        r"security|privacy|vulnerab|cryptograph|authentication|\bauth\b|secure|"
        r"bug bounty|supply chain risk|malware|fuzzing|openssf|alpha-omega"
    ),
    "systems/c++": (
        r"c\+\+|\bcpp\b|\bc language\b|\bc\b|systems?|kernel|compiler|risc-v|"
        r"embedded|operating system|hardware|verilog|fpga|riscv|memory|"
        r"performance|low-level|\bcpu\b|\bgpu\b|assembly|architecture|chisel"
    ),
}

DOMAIN_PATTERNS: dict[str, str] = {
    "ai/ml tools": r"\bml\b|\bai\b|machine learning|artificial intelligence|pytorch|"
    r"tensorflow|\bllm\b|agent|model|vision|\bnlp\b|data science",
    "developer tools": r"developer|dev tool|\bcli\b|\bsdk\b|\bapi\b|linter|compiler|"
    r"framework|\bgit\b|debug|testing|tooling|ide|code",
    "data & analytics": r"\bdata\b|analytics|\bsql\b|database|pipeline|pandas|"
    r"visualization|spreadsheet|statistics",
    "databases/infra": r"database|\bsql\b|postgres|mysql|kubernetes|infrastructure|"
    r"cloud|devops|storage|container|docker|server|distributed",
    "security/privacy": r"security|privacy|cryptograph|vulnerab|authentication|"
    r"bug bounty|supply chain|secure|malware",
    "science/health/social good": r"health|science|social|government|public good|\bdpi\b|"
    r"digital public|education|geospatial|climate|nonprofit|population-scale|"
    r"tech-for-good|social impact",
    "web/full-stack": r"\bweb\b|frontend|backend|react|node|javascript|typescript|"
    r"html|css|full[- ]?stack|express|django|flask",
}


def _clamp(value: float, lo: float = 0.0, hi: float = 1.0) -> float:
    return max(lo, min(hi, value))


def _allowed_skills(profile: Profile, cfg: Config) -> tuple[set[str], dict[str, float]]:
    allowed: set[str] = set(profile.skills or [])
    weights: dict[str, float] = dict(profile.skill_weights or {})
    for name in profile.skills or []:
        weights.setdefault(name, 1.0)
    focus_text = " ".join(cfg.paid_oss.focus_skills)
    for sk, _ in find_skills(focus_text):
        allowed.add(sk.name)
        weights.setdefault(sk.name, sk.weight)
    return allowed, weights


def _matches_patterns(text: str, items: list[str], patterns: dict[str, str]) -> list[str]:
    low = (text or "").lower()
    out: list[str] = []
    for item in items:
        pat = patterns.get(item.strip().lower())
        if pat:
            try:
                if re.search(pat, low, flags=re.IGNORECASE):
                    out.append(item)
            except re.error:
                pass
        else:
            words = [w for w in re.findall(r"[a-zA-Z+#]{3,}", item.lower()) if w]
            if any(w in low for w in words):
                out.append(item)
    return out


def _status(opp: OssOpportunity, today: date) -> tuple[str, int | None, bool]:
    """Return (status, days_left, expired)."""
    if opp.deadline:
        try:
            deadline = date.fromisoformat(opp.deadline[:10])
        except ValueError:
            deadline = None
        if deadline is not None:
            days = (deadline - today).days
            if days < 0:
                return "closed", days, True
            if days <= 21:
                return "closing_soon", days, False
            return "upcoming", days, False
    if opp.availability == "open":
        return "rolling", None, False
    if opp.availability == "upcoming":
        return "upcoming", None, False
    return "tba", None, False


def _effective_competition(opp: OssOpportunity) -> int:
    """Competition used for ranking.

    Only a count the source actually publishes as competitors is used as-is.
    When ``competition_known`` is False, the raw field may be a proxy such as
    submissions or findings (or missing), so ranking uses the neutral floor
    placeholder instead of treating that proxy as an exact competitor count.
    """
    if getattr(opp, "competition_known", True):
        return max(0, int(opp.competition or 0))
    return UNKNOWN_COMPETITION_FLOOR


def _money_fit(opp: OssOpportunity) -> tuple[float, float, float]:
    certainty = PAY_CERTAINTY.get(opp.pay_kind, 0.5)
    usd = opp.pay_usd_est
    if usd is None or usd <= 0:
        amount = 0.4
    elif usd < 50:
        amount = 0.5
    elif usd < 250:
        amount = 0.65
    elif usd < 1000:
        amount = 0.8
    elif usd < 3000:
        amount = 0.92
    else:
        amount = 1.0
    # A $100 bounty with 30 competing solvers is not worth $100 in expectation.
    odds = 1.0 / (1.0 + _effective_competition(opp) / 4.0)
    expected = amount * odds
    return _clamp(0.55 * certainty + 0.45 * expected), certainty, amount


def _net_expected_usd(opp: OssOpportunity) -> float:
    """Expected reward after pay certainty, competition odds and effort discount.

    This is a prioritisation heuristic (stated reward × odds × pay certainty ×
    effort factor), *not* net profit after monetary costs.
    """
    usd = opp.pay_usd_est
    if usd is None or usd <= 0:
        return 0.0
    odds = 1.0 / (1.0 + _effective_competition(opp) / 4.0)
    certainty = PAY_CERTAINTY.get(opp.pay_kind, 0.5)
    effort_factor = EFFORT_FACTOR.get(opp.effort or "", 1.0)
    return round(float(usd) * odds * certainty * effort_factor, 2)


WEEKLY_HOURS_RE = re.compile(r"(\d+)(?:\s*[-–]\s*(\d+))?\s*h(?:ours?|rs?)?\s*(?:/|per\s*)\s*week", re.IGNORECASE)


def _weekly_hours(opp: OssOpportunity) -> float | None:
    """Best-effort weekly hour estimate from free text; None when unknown."""
    text = f"{opp.weekly_hours} {opp.timeline}"
    m = WEEKLY_HOURS_RE.search(text or "")
    if m:
        hi = m.group(2) or m.group(1)
        try:
            return float(hi)
        except ValueError:
            return None
    if opp.intensity == "full_time":
        return 30.0
    return None


def _hours_fit(opp: OssOpportunity, cfg: Config) -> float:
    hours = _weekly_hours(opp)
    if hours is None:
        return 0.75 if opp.intensity in {"flexible", "part_time", "unknown"} else 0.5
    if hours <= cfg.paid_oss.availability_term_hours:
        return 1.0
    if hours <= cfg.paid_oss.availability_break_hours:
        return 0.45  # break-only fit: too much during term
    return 0.05  # exceeds even the break limit


def _speed_fit(opp: OssOpportunity, cfg: Config) -> float:
    pace = PACE_SCORE.get(opp.pace, 0.5)
    if not cfg.paid_oss.prefer_microtasks and opp.pace == "cohort":
        pace = max(pace, 0.65)
    intensity = INTENSITY_SCORE.get(opp.intensity, 0.6)
    avail = AVAILABILITY_SCORE.get(opp.availability, 0.6)
    hours = _hours_fit(opp, cfg)
    return _clamp(0.40 * pace + 0.25 * intensity + 0.20 * avail + 0.15 * hours)


def _access_fit(opp: OssOpportunity) -> float:
    remote = 1.0 if opp.remote else 0.3
    india = {"yes": 1.0, "check": 0.75, "conditional": 0.25}.get(opp.india_eligible, 0.65)
    student = 1.0 if opp.student_ok else 0.3
    exp = 0.35 if opp.experience_required else 1.0
    return _clamp(0.38 * remote + 0.34 * india + 0.14 * student + 0.14 * exp)


FREEDOM_TECH_MULTIPLIER = 0.75
_FREEDOM_TECH_RE = re.compile(
    r"\b(?:bitcoin|nostr|freedom[\s-]?tech|lightning\s+network|cryptocurrency)\b", re.I
)


def _is_freedom_tech(opp: OssOpportunity) -> bool:
    """Bitcoin / nostr / freedom-tech entries are kept but weighted lower."""
    blob = " ".join(
        [
            opp.title,
            opp.org,
            opp.description,
            " ".join(opp.domains),
            " ".join(opp.requirements),
        ]
    )
    return bool(_FREEDOM_TECH_RE.search(blob))


def _gates(opp: OssOpportunity, cfg: Config, today: date) -> list[str]:
    """Practical blockers that should lower the rank for *this* user's availability."""
    gates: list[str] = []
    hours = _weekly_hours(opp)
    if hours is not None and hours > cfg.paid_oss.availability_break_hours:
        gates.append(
            f"Time gate: needs ~{hours:.0f} h/week, above your "
            f"{cfg.paid_oss.availability_break_hours} h/week break limit"
        )
    if opp.india_eligible == "conditional":
        if opp.id.startswith("outreachy"):
            gates.append(
                "Eligibility gate: Outreachy is for people facing under-representation, "
                "systemic bias or discrimination in tech in their country; 18+ by cohort start; "
                "students need 42 consecutive days free from school/exams; no full-time job "
                "during the internship — confirm you qualify before applying"
            )
        else:
            gates.append("Eligibility gate: conditional criteria — confirm you qualify before investing time")
    if opp.deadline:
        try:
            days = (date.fromisoformat(opp.deadline[:10]) - today).days
        except ValueError:
            days = None
        if days is not None and days < 0:
            gates.append("Deadline has passed")
    return gates


def _gate_multiplier(gates: list[str], opp: OssOpportunity, cfg: Config) -> float:
    mult = 1.0
    for g in gates:
        if g.startswith("Time gate"):
            mult *= 0.72
        elif g.startswith("Eligibility gate"):
            mult *= 0.85
    if opp.experience_required and cfg.paid_oss.experience_level in {"", "none"}:
        # Project grants expect a track record this user does not have yet.
        mult *= 0.85
    return mult


def _reason_pay(opp: OssOpportunity) -> str:
    if opp.pay_kind == "guaranteed":
        return f"Stipend if accepted: {opp.pay_text}"
    if opp.pay_kind == "bounty":
        return f"Cash bounty: {opp.pay_text}"
    if opp.pay_kind == "prize":
        return f"Prize, not guaranteed: {opp.pay_text}"
    if opp.pay_kind == "select":
        return f"Stipend may be selective: {opp.pay_text}"
    return f"Pay varies — verify: {opp.pay_text}"


def _reason_access(opp: OssOpportunity) -> str:
    parts: list[str] = []
    parts.append("Remote" if opp.remote else "Not remote")
    if opp.india_eligible == "yes":
        parts.append("India eligible")
    elif opp.india_eligible == "conditional":
        parts.append("eligibility conditional — check criteria")
    else:
        parts.append("check India/payout eligibility")
    parts.append("student-friendly" if opp.student_ok else "student status restricted")
    if opp.experience_required:
        parts.append("proposal/project track record expected")
    else:
        parts.append("no prior paid OSS experience required")
    return "; ".join(parts)


def _compact_breakdown(breakdown: dict[str, Any]) -> dict[str, Any]:
    keep = (
        "skill",
        "learning",
        "money",
        "speed",
        "access",
        "matched_skills",
        "matched_learning",
        "matched_domains",
        "pay_certainty",
        "pay_amount",
        "weights",
        "raw_score",
        "multiplier",
        "freedom_tech",
        "gates",
    )
    return {k: breakdown.get(k) for k in keep if k in breakdown}


def _freshness_info(opp: OssOpportunity, cfg: Config, now: datetime) -> tuple[int | None, float, str]:
    """Return (days_ago, freshness_score 0..1, human label).

    Only an explicit source *update* timestamp counts as an update. Live boards
    that do not state one were observed open in this refresh (day 0); old
    creation dates are kept in ``published_at`` and not mislabelled as updates.
    """
    window = max(1, int(cfg.paid_oss.freshness_days))
    if opp.source_category == "curated" and opp.verified_on and not opp.updated_at:
        ts = parse_dt(f"{opp.verified_on}T00:00:00+00:00")
        if ts is None:
            return 0, 1.0, f"Curated facts verified {opp.verified_on}"
        days = max(0, int((now - ts).total_seconds() // 86400))
        score = _clamp(1.0 - (days / window))
        return days, round(score, 3), f"Curated facts verified {opp.verified_on}"
    ts = parse_dt(opp.updated_at)
    if ts is None:
        if opp.source == "algora_legacy":
            return 0, 1.0, "Legacy import (not live)"
        return 0, 1.0, "Observed open in this refresh"
    days = max(0, int((now - ts).total_seconds() // 86400))
    score = _clamp(1.0 - (days / window))
    if days == 0:
        label = "Updated today"
    elif days == 1:
        label = "Updated 1 day ago"
    else:
        label = f"Updated {days} days ago"
    return days, round(score, 3), label


def _prepare_opportunity(opp: OssOpportunity, cfg: Config, now: datetime) -> OssOpportunity:
    """Fill inventory metadata defaults (pure/local; no network)."""
    source = str(opp.source or "curated")
    if not opp.source_category or (opp.source_category == "curated" and source != "curated"):
        opp.source_category = SOURCE_CATEGORY_DEFAULT.get(source, "curated")
    if not opp.sources:
        opp.sources = [source]
    if not opp.source_urls:
        opp.source_urls = [u for u in (opp.apply_url, opp.url) if u][:2]
    if not opp.reward_summaries and opp.pay_text:
        opp.reward_summaries = [opp.pay_text]
    if not opp.pay_kind_label:
        if opp.source_category == "curated":
            opp.pay_kind_label = PAY_KIND_LABELS.get(opp.pay_kind, "Pay varies — verify")
        else:
            opp.pay_kind_label = PAY_KIND_DETAIL_LABELS.get(
                opp.pay_kind, PAY_KIND_LABELS.get(opp.pay_kind, "Pay varies — verify")
            )
    if not opp.pay_currency:
        opp.pay_currency = "USD" if opp.pay_usd_est else ""
    if opp.pay_original is None and opp.pay_usd_est:
        opp.pay_original = opp.pay_usd_est
    if not opp.pay_original_text:
        opp.pay_original_text = opp.pay_text
    if not opp.pay_basis:
        opp.pay_basis = "fixed"
    if not opp.effort:
        default_effort = {
            "microtask": "microtask",
            "cohort": "week",
            "project": "multi_week",
        }.get(opp.pace, "short")
        opp.effort, _ = estimate_effort(
            f"{opp.title} {opp.description} {opp.timeline} {opp.weekly_hours}",
            default=default_effort,
            start=None,
            end=None,
        )
        if default_effort in {"microtask", "multi_week", "week"} and opp.effort not in EFFORT_LABELS:
            opp.effort = default_effort
        opp.effort_estimated = True
    if not opp.effort_estimated and opp.effort in EFFORT_LABELS:
        # Curated entries rarely state a single effort bucket; label them estimated.
        opp.effort_estimated = False
    if not opp.skill_level or opp.skill_level not in SKILL_LEVEL_LABELS:
        opp.skill_level, reason = estimate_skill_level(opp.search_text(), category=opp.source_category)
        if reason:
            opp.trust_notes = list(opp.trust_notes) + [f"Skill level estimated: {reason}"]
    if opp.portfolio_value not in PORTFOLIO_LABELS:
        opp.portfolio_value = estimate_portfolio_value(opp.source_category, opp.skill_level, opp.pay_usd_est)
    if not opp.trust_level or opp.trust_level not in TRUST_LABELS:
        opp.trust_level = "verified_platform" if source in {"curated", "opire", "superteam", "cantina", "code4rena", "sherlock", "bugcrowd", "immunefi"} else "community"
    if not opp.funding_proof:
        if source == "curated":
            opp.funding_proof = f"Curated program page verified {opp.verified_on or 'recently'}"
        else:
            opp.funding_proof = "Not stated by source — verify funding/escrow before working"
    if not opp.repo_activity:
        opp.repo_activity = "n/a — program/listing page" if source != "algora_legacy" else "unknown — verify repository activity"
    if not opp.clarity:
        opp.clarity = clarity_from_text(opp.description or opp.title)
    if source == "curated" and not opp.competition and not opp.competition_text:
        opp.competition_known = False
    if not opp.competition_text:
        if not getattr(opp, "competition_known", True):
            opp.competition_text = "Competition count not published"
        elif opp.competition:
            opp.competition_text = f"{int(opp.competition)} competing/claimed"
        else:
            opp.competition_text = "0 competing/claimed listed"
    if not opp.caveats and opp.source_category not in {"curated"}:
        opp.caveats = [india_payout_caveat(opp.source_category)]
    if not getattr(opp, "competition_known", True):
        if source == "curated":
            note = (
                f"Applicant/competitor count not published — ranking uses an estimated "
                f"{UNKNOWN_COMPETITION_FLOOR} competitors as a placeholder until verified"
            )
        else:
            note = (
                f"Competition count not published — ranking assumes an estimated "
                f"{UNKNOWN_COMPETITION_FLOOR} competitors as a placeholder until verified"
            )
        if not any("estimated" in c and "competitors" in c for c in opp.caveats):
            # Put the most important ranking caveat first so compact slices never hide it.
            opp.caveats = [note] + list(opp.caveats)
    if not opp.dedupe_key:
        opp.dedupe_key = make_dedupe_key(opp.url, opp.title, opp.org)
    if not opp.source_status:
        opp.source_status = "open"
    if not opp.first_seen and opp.source == "curated":
        opp.first_seen = None  # filled from local state during build
    return opp


def score_opportunity(
    opp: OssOpportunity,
    profile: Profile,
    cfg: Config,
    now: datetime,
    *,
    allowed_skills: set[str] | None = None,
    skill_weights: dict[str, float] | None = None,
) -> dict[str, Any]:
    """Score one opportunity and return the full ranked dict."""
    if allowed_skills is None or skill_weights is None:
        allowed_skills, skill_weights = _allowed_skills(profile, cfg)
    _prepare_opportunity(opp, cfg, now)
    text = opp.search_text()
    skill_text = " ".join(
        p
        for p in (
            opp.title,
            opp.org,
            opp.description,
            " ".join(opp.skills),
            opp.pay_text,
            opp.timeline,
            opp.weekly_hours,
        )
        if p
    )

    # --- skill fit ---------------------------------------------------------
    found = find_skills(skill_text)
    matched_skill_objs = [sk for sk, _ in found if sk.name in allowed_skills]
    matched_skill_objs.sort(key=lambda sk: -(skill_weights.get(sk.name, sk.weight)))
    matched_skills = [sk.name for sk in matched_skill_objs]
    skill_total = sum(skill_weights.get(sk.name, sk.weight) for sk in matched_skill_objs)
    # ~4 weighted skills is a strong full match; one-language microtasks score lower.
    skill_fit = _clamp(skill_total / 4.0)
    gaps = sorted(
        (sk.name for sk, _ in found if sk.name not in allowed_skills),
        key=lambda n: n.lower(),
    )[:6]

    # --- learning + domain fit --------------------------------------------
    matched_learning = _matches_patterns(text, list(cfg.paid_oss.learning_goals), LEARNING_PATTERNS)
    matched_domains = _matches_patterns(text, list(cfg.paid_oss.domains), DOMAIN_PATTERNS)
    goal_score = _clamp(len(matched_learning) / 2.0)
    domain_score = _clamp(len(matched_domains) / 2.0)
    learning_fit = _clamp(0.8 * goal_score + 0.2 * domain_score)

    # --- money / speed / access -------------------------------------------
    money_fit, certainty, amount_fit = _money_fit(opp)
    speed_fit = _speed_fit(opp, cfg)
    access_fit = _access_fit(opp)

    w = {
        "skill": float(cfg.paid_oss.skill_weight),
        "learning": float(cfg.paid_oss.learning_weight),
        "money": float(cfg.paid_oss.money_weight),
        "speed": float(cfg.paid_oss.speed_weight),
        "access": float(cfg.paid_oss.access_weight),
    }
    w = {k: max(0.0, v) for k, v in w.items()}
    wsum = sum(w.values()) or 1.0
    w = {k: v / wsum for k, v in w.items()}

    raw_score = 100.0 * (
        w["skill"] * skill_fit
        + w["learning"] * learning_fit
        + w["money"] * money_fit
        + w["speed"] * speed_fit
        + w["access"] * access_fit
    )
    gates = _gates(opp, cfg, now.date())
    multiplier = _gate_multiplier(gates, opp, cfg)
    freedom_tech = _is_freedom_tech(opp)
    if freedom_tech:
        multiplier *= FREEDOM_TECH_MULTIPLIER
        gates.append(
            "Lower weight: Bitcoin/nostr/freedom-tech focus (kept per your policy — lower priority)"
        )
    score = round(_clamp(raw_score * multiplier, 0.0, 100.0), 1)

    status, days_left, expired = _status(opp, now.date())
    freshness_days, freshness_score, freshness_label = _freshness_info(opp, cfg, now)
    net_expected = _net_expected_usd(opp)
    usd = opp.pay_usd_est
    pay_inr_est = usd_to_inr(usd, cfg)

    reasons: list[str] = []
    if matched_skills:
        reasons.append(f"Matches your skills: {', '.join(matched_skills[:6])}")
    else:
        reasons.append("Limited direct overlap with your current skills")
    if matched_learning:
        reasons.append(f"Builds your learning goals: {', '.join(matched_learning)}")
    if matched_domains:
        reasons.append(f"Domains: {', '.join(matched_domains[:4])}")
    reasons.append(_reason_pay(opp))
    if opp.effort:
        reasons.append(f"Effort: {effort_label(opp.effort, bool(opp.effort_estimated))}")
    reasons.append(f"Skill level: {SKILL_LEVEL_LABELS.get(opp.skill_level, opp.skill_level)}")
    if opp.deadline_text:
        reasons.append(f"Timing: {opp.deadline_text}")
    elif opp.timeline:
        reasons.append(f"Timing: {opp.timeline}")
    reasons.append(_reason_access(opp))
    for g in gates:
        reasons.append(g)

    breakdown = {
        "skill": round(skill_fit, 3),
        "learning": round(learning_fit, 3),
        "money": round(money_fit, 3),
        "speed": round(speed_fit, 3),
        "access": round(access_fit, 3),
        "matched_skills": matched_skills[:12],
        "matched_learning": matched_learning,
        "matched_domains": matched_domains,
        "pay_certainty": certainty,
        "pay_amount": round(amount_fit, 3),
        "weights": {k: round(v, 3) for k, v in w.items()},
        "raw_score": round(raw_score, 1),
        "multiplier": round(multiplier, 3),
        "freedom_tech": freedom_tech,
        "gates": gates,
    }

    return {
        "id": opp.id,
        "kind": opp.kind,
        "kind_label": KIND_LABELS.get(opp.kind, opp.kind),
        "title": opp.title,
        "org": opp.org,
        "url": opp.url,
        "apply_url": opp.apply_url or opp.url,
        "description": opp.description,
        "score": score,
        "fit_score": score,
        "pay_text": opp.pay_text,
        "pay_kind": opp.pay_kind,
        "pay_kind_label": opp.pay_kind_label,
        "pay_usd_est": opp.pay_usd_est,
        "pay_inr_est": pay_inr_est,
        "pay_currency": opp.pay_currency,
        "pay_original": opp.pay_original,
        "pay_original_text": opp.pay_original_text,
        "pay_basis": opp.pay_basis,
        "net_expected_usd": net_expected,
        "pace": opp.pace,
        "intensity": opp.intensity,
        "weekly_hours": opp.weekly_hours,
        "remote": bool(opp.remote),
        "india_eligible": opp.india_eligible,
        "student_ok": bool(opp.student_ok),
        "experience_required": bool(opp.experience_required),
        "availability": opp.availability,
        "deadline": opp.deadline,
        "deadline_text": opp.deadline_text,
        "timeline": opp.timeline,
        "status": status,
        "days_left": days_left,
        "expired": expired,
        "skills": list(opp.skills),
        "learning": list(opp.learning),
        "domains": list(opp.domains),
        "requirements": list(opp.requirements),
        "reasons": reasons,
        "gaps": gaps,
        "source": opp.source,
        "verified_on": opp.verified_on,
        "live": bool(opp.live),
        "competition": int(opp.competition),
        "competition_known": bool(getattr(opp, "competition_known", True)),
        "competition_text": opp.competition_text,
        "linked_prs": int(opp.linked_prs),
        "claim_count": int(opp.claim_count),
        "source_category": opp.source_category,
        "source_category_label": CATEGORY_LABELS.get(opp.source_category, opp.source_category),
        "source_label": SOURCE_LABELS.get(opp.source, opp.source),
        "sources": list(opp.sources),
        "source_urls": list(opp.source_urls),
        "reward_summaries": list(opp.reward_summaries),
        "effort": opp.effort,
        "effort_label": effort_label(opp.effort, bool(opp.effort_estimated)),
        "effort_estimated": bool(opp.effort_estimated),
        "skill_level": opp.skill_level,
        "skill_level_label": SKILL_LEVEL_LABELS.get(opp.skill_level, opp.skill_level),
        "portfolio_value": opp.portfolio_value,
        "portfolio_value_label": PORTFOLIO_LABELS.get(opp.portfolio_value, opp.portfolio_value),
        "trust_level": opp.trust_level,
        "trust_level_label": TRUST_LABELS.get(opp.trust_level, opp.trust_level),
        "funding_proof": opp.funding_proof,
        "repo_activity": opp.repo_activity,
        "clarity": opp.clarity,
        "scam_signals": list(opp.scam_signals),
        "trust_notes": list(opp.trust_notes),
        "updated_at": opp.updated_at,
        "published_at": opp.published_at,
        "first_seen": opp.first_seen,
        "last_seen": opp.last_seen,
        "source_status": opp.source_status,
        "auto_status": opp.auto_status,
        "caveats": list(opp.caveats),
        "dedupe_key": opp.dedupe_key,
        "source_meta": dict(opp.source_meta or {}),
        "freshness_days_ago": freshness_days,
        "freshness_score": freshness_score,
        "freshness_label": freshness_label,
        "breakdown": breakdown,
    }


def _rank_sort_key(row: dict[str, Any]) -> tuple[Any, ...]:
    """Personal fit first, then expected-reward heuristic, then freshness."""
    return (
        -float(row.get("score") or 0.0),
        -float(row.get("net_expected_usd") or 0.0),
        int(row.get("freshness_days_ago") if row.get("freshness_days_ago") is not None else 9999),
        str(row.get("deadline") or "9999"),
        str(row.get("title") or ""),
    )


def rank_oss(
    opps: list[OssOpportunity],
    profile: Profile,
    cfg: Config,
    now: datetime | None = None,
) -> list[dict[str, Any]]:
    """Score and sort opportunities (highest personal fit first). Includes expired items flagged."""
    now = now or utc_now()
    allowed, weights = _allowed_skills(profile, cfg)
    rows = [
        score_opportunity(opp, profile, cfg, now, allowed_skills=allowed, skill_weights=weights)
        for opp in opps
    ]
    rows.sort(key=_rank_sort_key)
    return rows


_ITEM_KEEP = (
    "id",
    "kind",
    "kind_label",
    "title",
    "org",
    "url",
    "apply_url",
    "score",
    "fit_score",
    "pay_text",
    "pay_kind",
    "pay_kind_label",
    "pay_usd_est",
    "pay_inr_est",
    "pay_currency",
    "pay_original",
    "pay_original_text",
    "pay_basis",
    "net_expected_usd",
    "pace",
    "intensity",
    "weekly_hours",
    "remote",
    "india_eligible",
    "student_ok",
    "experience_required",
    "availability",
    "deadline",
    "deadline_text",
    "timeline",
    "status",
    "days_left",
    "skills",
    "requirements",
    "reasons",
    "gaps",
    "source",
    "source_label",
    "verified_on",
    "live",
    "competition",
    "competition_known",
    "competition_text",
    "linked_prs",
    "claim_count",
    "source_category",
    "source_category_label",
    "sources",
    "source_urls",
    "reward_summaries",
    "effort",
    "effort_label",
    "effort_estimated",
    "skill_level",
    "skill_level_label",
    "portfolio_value",
    "portfolio_value_label",
    "trust_level",
    "trust_level_label",
    "funding_proof",
    "repo_activity",
    "clarity",
    "scam_signals",
    "trust_notes",
    "updated_at",
    "published_at",
    "first_seen",
    "last_seen",
    "source_status",
    "auto_status",
    "caveats",
    "dedupe_key",
    "freshness_days_ago",
    "freshness_score",
    "freshness_label",
)


def compact_oss_item(item: dict[str, Any], *, keep_description: bool = False) -> dict[str, Any]:
    out = {k: item.get(k) for k in _ITEM_KEEP if k in item}
    out["breakdown"] = _compact_breakdown(item.get("breakdown") or {})
    if keep_description:
        out["description"] = item.get("description", "")
    meta = item.get("source_meta")
    if meta:
        out["source_meta"] = meta
    return out


def compact_inventory_item(item: dict[str, Any], *, for_snapshot: bool = False) -> dict[str, Any]:
    """Compact inventory row for the dashboard (or full local snapshot)."""
    out = compact_oss_item(item, keep_description=True)
    desc = str(out.get("description") or "")
    out["description"] = desc if for_snapshot else (desc[:700] + ("…" if len(desc) > 700 else ""))
    if not for_snapshot:
        for key, limit in (
            ("reasons", 8),
            ("requirements", 12),
            ("caveats", 16),
            ("trust_notes", 4),
            ("skills", 12),
            ("source_urls", 4),
            ("reward_summaries", 4),
        ):
            val = out.get(key)
            if isinstance(val, list) and len(val) > limit:
                out[key] = val[:limit]
    return out


def _is_demo_listing(opp: OssOpportunity) -> bool:
    """True for Opire's built-in ``Example:`` demo/template listings."""
    if str(getattr(opp, "source", "")) != "opire":
        return False
    meta = getattr(opp, "source_meta", None) or {}
    if meta.get("demo") is True:
        return True
    return str(getattr(opp, "title", "") or "").strip().lower().startswith("example:")


def _source_cache_items(cfg: Config, source: str) -> list[OssOpportunity]:
    out: list[OssOpportunity] = []
    for raw in load_source_cache(cfg, source):
        if isinstance(raw, dict) and source in UNKNOWN_COMPETITION_SOURCES and raw.get("competition_known") is not False:
            # Older caches predate (or defaulted) the competition_known flag;
            # these sources never publish a unique competitor count, so keep
            # the neutral ranking prior and mark the raw count as a proxy.
            raw = {**raw, "competition_known": False}
        try:
            out.append(OssOpportunity.from_dict(raw))
        except (TypeError, ValueError):
            continue
    return out


def _legacy_live_cache_items(cfg: Config) -> list[OssOpportunity]:
    cached_opps: list[OssOpportunity] = []
    for raw in load_live_cache(cfg):
        try:
            cached_opps.append(OssOpportunity.from_dict(raw))
        except (TypeError, ValueError):
            continue
    return cached_opps


def collect_opportunities(
    cfg: Config,
    now: datetime,
    *,
    offline: bool = False,
) -> tuple[list[OssOpportunity], dict[str, Any]]:
    """Curated catalog + all enabled paid-project sources (cache fallback).

    ``live_feeds`` keeps the legacy ``opire`` entry plus one entry per source.
    Source-level cache: legacy Opire uses data/oss_live.json; newer sources use
    data/paid_projects_cache.json. Algora legacy records are read locally from
    data/algora/*.json|csv.
    """
    opps = curated_catalog()
    live_info: dict[str, Any] = {}

    if not cfg.paid_oss.include_live_feeds:
        for name in LIVE_SOURCES + ("algora_legacy",):
            live_info[name] = {"status": "disabled", "count": 0}
        return opps, live_info

    # ---- Opire (existing public feed; unpaginated = every open task) -------
    if not cfg.paid_oss.opire:
        live_info["opire"] = {"status": "disabled", "count": 0}
    else:
        # Opire's board includes built-in "Example:" template tasks; keep them
        # in the parser contract but exclude them from the live opportunity set.
        cached_opps = [
            o for o in _legacy_live_cache_items(cfg) if not _is_demo_listing(o)
        ]
        if offline:
            if cached_opps:
                opps.extend(cached_opps)
                live_info["opire"] = {"status": "cached", "count": len(cached_opps)}
            else:
                live_info["opire"] = {"status": "skipped_offline", "count": 0}
        else:
            try:
                fetched = fetch_opire_bounties(cfg, now=now)
                hidden_demo = sum(1 for o in fetched if _is_demo_listing(o))
                live = [o for o in fetched if not _is_demo_listing(o)]
                save_live_cache(cfg, live, now)
                opps.extend(live)
                entry = {"status": "ok", "count": len(live)}
                if hidden_demo:
                    entry["hidden"] = {"demo": hidden_demo}
                live_info["opire"] = entry
            except Exception as exc:  # noqa: BLE001 - network failure must not break the pipeline
                log.warning("Live paid-OSS feed failed (using cache if any): %s", exc)
                if cached_opps:
                    opps.extend(cached_opps)
                    live_info["opire"] = {
                        "status": "cached",
                        "count": len(cached_opps),
                        "error": str(exc)[:200],
                    }
                else:
                    live_info["opire"] = {"status": "error", "count": 0, "error": str(exc)[:200]}

    # ---- Additional live boards -------------------------------------------
    for name in ("superteam", "cantina", "code4rena", "sherlock", "bugcrowd", "immunefi"):
        if not getattr(cfg.paid_oss, name, False):
            live_info[name] = {"status": "disabled", "count": 0}
            continue
        cached = _source_cache_items(cfg, name)
        if offline:
            if cached:
                opps.extend(cached)
                live_info[name] = {"status": "cached", "count": len(cached)}
            else:
                live_info[name] = {"status": "skipped_offline", "count": 0}
            continue
        fetcher = NEW_SOURCE_FETCHERS[name]
        try:
            result = fetcher(cfg, now=now)
            if isinstance(result, tuple) and len(result) == 2:
                fetched, hidden = result
            else:
                fetched, hidden = result, {}
            fetched = list(fetched or [])
            save_source_cache(cfg, name, fetched, now)
            opps.extend(fetched)
            info: dict[str, Any] = {"status": "ok", "count": len(fetched)}
            if hidden:
                info["hidden"] = dict(hidden)
            live_info[name] = info
        except Exception as exc:  # noqa: BLE001 - fall back to that source's cache
            log.warning("Paid-project source %s failed (using cache if any): %s", name, exc)
            if cached:
                opps.extend(cached)
                live_info[name] = {
                    "status": "cached",
                    "count": len(cached),
                    "error": str(exc)[:200],
                }
            else:
                live_info[name] = {"status": "error", "count": 0, "error": str(exc)[:200]}

    # ---- Optional local Algora legacy import ------------------------------
    if not cfg.paid_oss.algora_legacy:
        live_info["algora_legacy"] = {"status": "disabled", "count": 0}
    else:
        try:
            legacy_opps, info = load_algora_legacy_imports(cfg, now=now)
            files = int(info.get("files") or 0)
            errors = int(info.get("errors") or 0)
            if files == 0:
                status = "empty"
            elif errors and not legacy_opps:
                status = "error"
            else:
                status = "ok"
            entry: dict[str, Any] = {
                "status": status,
                "count": len(legacy_opps),
                "files": files,
                "records": int(info.get("records") or 0),
                "errors": errors,
            }
            if info.get("hidden"):
                entry["hidden"] = info["hidden"]
            if status == "error":
                entry["error"] = "Local Algora import files could not be parsed"
            live_info["algora_legacy"] = entry
            opps.extend(legacy_opps)
        except Exception as exc:  # noqa: BLE001 - local import must never break the run
            log.warning("Algora legacy local import failed: %s", exc)
            live_info["algora_legacy"] = {
                "status": "error",
                "count": 0,
                "error": str(exc)[:200],
            }

    # Prepare metadata defaults, drop duplicate ids, then merge cross-source
    # duplicates by repo issue / URL into one card with all sources/rewards.
    prepared = [_prepare_opportunity(o, cfg, now) for o in opps]
    deduped: list[OssOpportunity] = []
    seen: set[str] = set()
    for opp in prepared:
        if opp.id in seen:
            continue
        seen.add(opp.id)
        deduped.append(opp)
    merged = merge_duplicate_opportunities(deduped)
    return merged, live_info


def _is_stale_live(opp_row: dict[str, Any], cfg: Config, now: datetime) -> bool:
    """Freshness policy: live projects must have a recent source update (30 days).

    Only the source's *updated* timestamp counts. Boards that do not state an
    update (Opire, Bugcrowd, Code4rena, Sherlock) are live listings observed in
    this refresh, so their creation date is not treated as staleness. Curated
    programmes and optional legacy Algora imports are labelled separately and
    kept with caveats (legacy records carry a stale warning instead of hiding).
    """
    source = str(opp_row.get("source") or "")
    category = str(opp_row.get("source_category") or "")
    if source in {"curated", "algora_legacy"} or category in {"curated", "legacy_algora"}:
        return False
    ts = parse_dt(opp_row.get("updated_at"))
    if ts is None:
        return False
    return (now - ts).days > max(1, int(cfg.paid_oss.freshness_days))


def write_paid_inventory_snapshot(
    cfg: Config,
    rows: list[dict[str, Any]],
    *,
    meta: dict[str, Any] | None = None,
) -> Path:
    """Write the complete open inventory locally (gitignored; never published)."""
    path = Path(cfg.paid_projects_inventory_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    payload: dict[str, Any] = {
        "generated_at": (meta or {}).get("generated_at"),
        "total": len(rows),
        "catalog_verified_on": VERIFIED_ON,
        "settings": (meta or {}).get("settings") or {},
        "live_feeds": (meta or {}).get("live_feeds") or {},
        "summary": (meta or {}).get("summary") or {},
        "items": [compact_inventory_item(r, for_snapshot=True) for r in rows],
    }
    path.write_text(json.dumps(payload, indent=1, ensure_ascii=False), encoding="utf-8")
    return path


def build_oss_results(
    cfg: Config,
    profile: Profile,
    now: datetime | None = None,
    *,
    offline: bool = False,
) -> dict[str, Any]:
    """Collect, rank and summarize paid open-source opportunities + inventory."""
    now = now or utc_now()
    if not cfg.paid_oss.enabled:
        return {
            "generated_at": now.isoformat(),
            "enabled": False,
            "catalog_verified_on": VERIFIED_ON,
            "live_feeds": {},
            "summary": {"active": 0, "shown": 0, "expired": 0, "by_kind": {}, "live_active": 0},
            "items": [],
            "inventory": [],
            "inventory_total": 0,
        }
    opps, live_info = collect_opportunities(cfg, now, offline=offline)
    ranked = rank_oss(opps, profile, cfg, now=now)
    stale_hidden = sum(1 for r in ranked if _is_stale_live(r, cfg, now) and not r.get("expired"))
    ranked = [r for r in ranked if not _is_stale_live(r, cfg, now)]
    active = [
        r
        for r in ranked
        if not r.get("expired") and str(r.get("source_status") or "open") == "open"
    ]
    expired_count = sum(1 for r in ranked if r.get("expired"))

    # Update local first_seen/last_seen/digest/status state. Only sources that
    # answered successfully this run may auto-close previously open projects.
    authoritative: set[str] = {"curated"}
    for name in LIVE_SOURCES:
        if (live_info.get(name) or {}).get("status") == "ok":
            authoritative.add(name)
    legacy_info = live_info.get("algora_legacy") or {}
    if legacy_info.get("status") in {"ok", "empty"}:
        authoritative.add("algora_legacy")
    state = load_state(cfg)
    update_state_with_items(state, active, now, authoritative_sources=authoritative)
    save_state(cfg, state, now)
    apply_state_to_rows(active, state)
    active.sort(key=_rank_sort_key)

    eligible = [r for r in active if float(r["score"]) >= float(cfg.paid_oss.min_score)]
    limit = max(
        int(cfg.paid_oss.max_dashboard_items),
        int(cfg.paid_oss.digest_items),
        int(cfg.paid_oss.cli_items),
    )
    shown_rows = eligible[:limit]
    items = [compact_oss_item(r) for r in shown_rows]

    inv_cap = max(0, int(cfg.paid_oss.max_inventory_items))
    inventory_all = active
    inventory = [compact_inventory_item(r) for r in inventory_all[:inv_cap]]

    by_kind: dict[str, int] = {}
    by_category: dict[str, int] = {}
    by_source: dict[str, int] = {}
    for r in active:
        by_kind[r["kind"]] = by_kind.get(r["kind"], 0) + 1
        by_category[r["source_category"]] = by_category.get(r["source_category"], 0) + 1
        by_source[r["source"]] = by_source.get(r["source"], 0) + 1

    weights = shown_rows[0]["breakdown"]["weights"] if shown_rows else {}
    settings = {
        "min_score": cfg.paid_oss.min_score,
        "focus_skills": list(cfg.paid_oss.focus_skills),
        "learning_goals": list(cfg.paid_oss.learning_goals),
        "domains": list(cfg.paid_oss.domains),
        "availability_term_hours": cfg.paid_oss.availability_term_hours,
        "availability_break_hours": cfg.paid_oss.availability_break_hours,
        "preferred_start": cfg.paid_oss.preferred_start,
        "experience_level": cfg.paid_oss.experience_level,
        "weights": weights,
        "inventory_page_size": int(cfg.paid_oss.inventory_page_size),
        "max_inventory_items": inv_cap,
        "freshness_days": int(cfg.paid_oss.freshness_days),
        "usd_inr_rate": float(cfg.paid_oss.usd_inr_rate),
        "fx_rate_date": cfg.paid_oss.fx_rate_date,
        "fx_rate_note": cfg.paid_oss.fx_rate_note,
        "sources_enabled": {
            name: bool(getattr(cfg.paid_oss, name, False))
            for name in LIVE_SOURCES + ("algora_legacy",)
        },
    }
    summary = {
        "active": len(active),
        "eligible": len(eligible),
        "shown": len(items),
        "expired": expired_count,
        "stale_hidden": stale_hidden,
        "live_active": sum(1 for r in active if r.get("live")),
        "by_kind": by_kind,
        "by_category": by_category,
        "by_source": by_source,
        "inventory_total": len(active),
        "inventory_shown": len(inventory),
    }
    results: dict[str, Any] = {
        "generated_at": now.isoformat(),
        "enabled": True,
        "catalog_verified_on": VERIFIED_ON,
        "live_feeds": live_info,
        "settings": settings,
        "summary": summary,
        "items": items,
        "inventory": inventory,
        "inventory_total": len(active),
    }
    # Complete local snapshot (gitignored; not embedded in the dashboard).
    write_paid_inventory_snapshot(
        cfg,
        inventory_all,
        meta={
            "generated_at": results["generated_at"],
            "settings": settings,
            "live_feeds": live_info,
            "summary": summary,
        },
    )
    return results


def write_oss_results(cfg: Config, results: dict[str, Any]) -> Path:
    path = Path(cfg.oss_matches_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(results, indent=1, ensure_ascii=False), encoding="utf-8")
    return path


def load_oss_results(cfg: Config) -> dict[str, Any] | None:
    path = Path(cfg.oss_matches_path)
    if not path.exists():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    return data if isinstance(data, dict) and isinstance(data.get("items"), list) else None
