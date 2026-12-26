"""Ranking for paid open-source opportunities.

Score (0–100) = 100 * (
    skill_weight    * skill_fit       +  # overlap with profile + recorded focus skills
    learning_weight * learning_fit    +  # learning goals + preferred domains
    money_weight    * money_fit       +  # pay certainty + pay amount
    speed_weight    * speed_fit       +  # pace (microtask/cohort/project), hours, timing
    access_weight   * access_fit         # remote, India-eligible, student-friendly, no exp needed
)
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
from .feeds import fetch_opire_bounties, load_live_cache, save_live_cache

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

PACE_SCORE: dict[str, float] = {"microtask": 1.0, "cohort": 0.55, "project": 0.35}
INTENSITY_SCORE: dict[str, float] = {
    "flexible": 1.0,
    "part_time": 0.8,
    "full_time": 0.3,
    "unknown": 0.6,
}
AVAILABILITY_SCORE: dict[str, float] = {"open": 1.0, "upcoming": 0.85, "tba": 0.45}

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
    odds = 1.0 / (1.0 + max(0, int(opp.competition)) / 4.0)
    expected = amount * odds
    return _clamp(0.55 * certainty + 0.45 * expected), certainty, amount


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
        return f"Paid: {opp.pay_text}"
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
        "pay_text": opp.pay_text,
        "pay_kind": opp.pay_kind,
        "pay_usd_est": opp.pay_usd_est,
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
        "breakdown": breakdown,
    }


def rank_oss(
    opps: list[OssOpportunity],
    profile: Profile,
    cfg: Config,
    now: datetime | None = None,
) -> list[dict[str, Any]]:
    """Score and sort opportunities (highest score first). Includes expired items flagged."""
    now = now or utc_now()
    allowed, weights = _allowed_skills(profile, cfg)
    rows = [
        score_opportunity(opp, profile, cfg, now, allowed_skills=allowed, skill_weights=weights)
        for opp in opps
    ]
    rows.sort(key=lambda r: (-float(r["score"]), str(r.get("deadline") or "9999"), r["title"]))
    return rows


def compact_oss_item(item: dict[str, Any], *, keep_description: bool = False) -> dict[str, Any]:
    keep = (
        "id",
        "kind",
        "kind_label",
        "title",
        "org",
        "url",
        "apply_url",
        "score",
        "pay_text",
        "pay_kind",
        "pay_usd_est",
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
        "verified_on",
        "live",
        "competition",
    )
    out = {k: item.get(k) for k in keep}
    out["breakdown"] = _compact_breakdown(item.get("breakdown") or {})
    if keep_description:
        out["description"] = item.get("description", "")
    return out


def collect_opportunities(
    cfg: Config,
    now: datetime,
    *,
    offline: bool = False,
) -> tuple[list[OssOpportunity], dict[str, Any]]:
    """Curated catalog + live Opire bounties (with cache fallback)."""
    opps = curated_catalog()
    live_info: dict[str, Any] = {}
    if not cfg.paid_oss.include_live_feeds:
        live_info["opire"] = {"status": "disabled", "count": 0}
        return opps, live_info

    cached = load_live_cache(cfg)
    cached_opps = []
    for raw in cached:
        try:
            cached_opps.append(OssOpportunity.from_dict(raw))
        except (TypeError, ValueError):
            continue

    if offline:
        if cached_opps:
            opps.extend(cached_opps)
            live_info["opire"] = {"status": "cached", "count": len(cached_opps)}
        else:
            live_info["opire"] = {"status": "skipped_offline", "count": 0}
        return opps, live_info

    try:
        live = fetch_opire_bounties(cfg, now=now)
        save_live_cache(cfg, live, now)
        opps.extend(live)
        live_info["opire"] = {"status": "ok", "count": len(live)}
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

    # Drop duplicate ids if a curated entry and a cached live item collide.
    deduped: list[OssOpportunity] = []
    seen: set[str] = set()
    for opp in opps:
        if opp.id in seen:
            continue
        seen.add(opp.id)
        deduped.append(opp)
    return deduped, live_info


def build_oss_results(
    cfg: Config,
    profile: Profile,
    now: datetime | None = None,
    *,
    offline: bool = False,
) -> dict[str, Any]:
    """Collect, rank and summarize paid open-source opportunities."""
    now = now or utc_now()
    if not cfg.paid_oss.enabled:
        return {
            "generated_at": now.isoformat(),
            "enabled": False,
            "catalog_verified_on": VERIFIED_ON,
            "live_feeds": {},
            "summary": {"active": 0, "shown": 0, "expired": 0, "by_kind": {}, "live_active": 0},
            "items": [],
        }
    opps, live_info = collect_opportunities(cfg, now, offline=offline)
    ranked = rank_oss(opps, profile, cfg, now=now)
    active = [r for r in ranked if not r.get("expired")]
    expired_count = sum(1 for r in ranked if r.get("expired"))
    eligible = [r for r in active if float(r["score"]) >= float(cfg.paid_oss.min_score)]
    limit = max(
        int(cfg.paid_oss.max_dashboard_items),
        int(cfg.paid_oss.digest_items),
        int(cfg.paid_oss.cli_items),
    )
    shown_rows = eligible[:limit]
    items = [compact_oss_item(r) for r in shown_rows]
    by_kind: dict[str, int] = {}
    for r in eligible:
        by_kind[r["kind"]] = by_kind.get(r["kind"], 0) + 1
    weights = shown_rows[0]["breakdown"]["weights"] if shown_rows else {}
    return {
        "generated_at": now.isoformat(),
        "enabled": True,
        "catalog_verified_on": VERIFIED_ON,
        "live_feeds": live_info,
        "settings": {
            "min_score": cfg.paid_oss.min_score,
            "focus_skills": list(cfg.paid_oss.focus_skills),
            "learning_goals": list(cfg.paid_oss.learning_goals),
            "domains": list(cfg.paid_oss.domains),
            "availability_term_hours": cfg.paid_oss.availability_term_hours,
            "availability_break_hours": cfg.paid_oss.availability_break_hours,
            "preferred_start": cfg.paid_oss.preferred_start,
            "experience_level": cfg.paid_oss.experience_level,
            "weights": weights,
        },
        "summary": {
            "active": len(active),
            "eligible": len(eligible),
            "shown": len(items),
            "expired": expired_count,
            "live_active": sum(1 for r in active if r.get("live")),
            "by_kind": by_kind,
        },
        "items": items,
    }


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
