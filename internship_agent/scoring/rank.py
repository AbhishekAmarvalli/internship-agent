"""Ranking: gates + composite score + human-readable reasons."""
from __future__ import annotations

import logging
from datetime import datetime

from ..config import Config
from ..models import Job, Match, Profile
from ..taxonomy import is_graduate_only_title, is_internship_title, is_tech_role
from ..textutil import days_since, parse_datetime_any, utc_now
from .keywords import match_skills
from .llm import LlmExplainer
from .location_fit import classify_location
from .similarity import SimilarityEngine
from .verify import pay_confidence, verify_job

log = logging.getLogger(__name__)

# Freshness: full score within the grace period from config (default 14 days),
# then gentle decay (-0.004/day) with a floor of 0.65 (reached around 100 days).
FRESH_DECAY_PER_DAY = 0.004
FRESH_FLOOR = 0.65


def _clamp(value: float, lo: float = 0.0, hi: float = 100.0) -> float:
    return max(lo, min(hi, value))


def _freshness(posted_at: str | None, now: datetime, grace_days: int = 14) -> float:
    if not posted_at:
        return 1.0
    dt = parse_datetime_any(posted_at)
    age = days_since(dt, now)
    if age is None:
        return 1.0
    grace = max(0, int(grace_days))
    if age <= grace:
        return 1.0
    return max(FRESH_FLOOR, 1.0 - (age - grace) * FRESH_DECAY_PER_DAY)


def _source_reason(source: str, tier: str) -> str:
    base = source.split(":", 1)[0]
    if tier == "official":
        return f"Official career board ({base}) — trustworthy source"
    if tier == "curated":
        return f"Listed on {base} (curated board) — verify on the company site"
    return f"Listed on {base} (aggregator) — extra scam checks applied"


def score_jobs(
    profile: Profile,
    jobs: list[Job],
    cfg: Config,
    *,
    now: datetime | None = None,
    engine: SimilarityEngine | None = None,
) -> list[Match]:
    """Score all *jobs* against *profile*. Returns one Match per job."""
    now = now or utc_now()
    sc = cfg.scoring
    weights = profile.skill_weights or {sk: 1.0 for sk in profile.skills}
    profile_skills = set(profile.skills)

    w_skill, w_sem, w_role = sc.skill_weight, sc.semantic_weight, sc.role_weight
    w_sum = (w_skill + w_sem + w_role) or 1.0
    w_skill, w_sem, w_role = w_skill / w_sum, w_sem / w_sum, w_role / w_sum

    matches: dict[str, Match] = {}
    candidates: list[tuple[Job, bool]] = []  # (job, strong_title_match)

    # ---- hard gates before any expensive work -------------------------------
    for job in jobs:
        if not is_internship_title(job.title):
            matches[job.uid] = Match(
                job_uid=job.uid, score=0.0, eligible=False,
                reject_reason="Not an internship title",
                breakdown={"gate": "internship_title"},
                updated_at=now.isoformat(),
            )
            continue
        if is_graduate_only_title(job.title):
            matches[job.uid] = Match(
                job_uid=job.uid, score=0.0, eligible=False,
                reject_reason="Graduate-only role (PhD/Master's/MBA) — not aimed at a 2nd-year B.Tech",
                breakdown={"gate": "graduate_only"},
                updated_at=now.isoformat(),
            )
            continue
        tech, strong = is_tech_role(job.title, job.description)
        if not tech:
            matches[job.uid] = Match(
                job_uid=job.uid, score=0.0, eligible=False,
                reject_reason="Not a tech internship",
                breakdown={"gate": "tech_role"},
                updated_at=now.isoformat(),
            )
            continue
        candidates.append((job, strong))

    # ---- semantic engine fitted on the candidate corpus ----------------------
    if engine is None:
        engine = SimilarityEngine(
            profile.text,
            mode=cfg.embeddings.mode,
            model_name=cfg.embeddings.model,
        )
    docs = [
        f"{job.title} {' '.join(job.tags)}\n{job.description[:4500]}"
        for job, _ in candidates
    ]
    if docs:
        engine.prepare(docs)

    explainer: LlmExplainer | None = None
    if cfg.llm.enabled:
        explainer = LlmExplainer(cfg)
        if not explainer.available:
            log.info("LLM disabled for this run: %s", explainer.error)
            explainer = None

    for idx, (job, strong) in enumerate(candidates):
        text = docs[idx]
        verify = verify_job(job, cfg)
        skill_score, matched, gaps = match_skills(text, profile_skills, weights)
        semantic = engine.score(text, index=idx)
        role_score = 1.0 if strong else 0.7

        relevance = w_skill * skill_score + w_sem * semantic + w_role * role_score
        quality = (
            0.50 * verify.trust
            + 0.35 * verify.reputation
            + 0.15 * pay_confidence(verify.pay_status)
        )
        base = 0.70 * relevance + 0.30 * quality  # 0..1

        loc_fit = classify_location(job, cfg.preferences)
        location_adj = loc_fit.adjustment

        freshness = _freshness(job.posted_at, now, sc.freshness_grace_days)
        score = _clamp((100.0 * base + location_adj) * freshness)

        reasons: list[str] = []
        if matched:
            extra = f" (+{len(matched) - 5} more)" if len(matched) > 5 else ""
            reasons.append(f"Matches {len(matched)} of your skills: {', '.join(matched[:5])}{extra}")
        else:
            reasons.append("Few direct skill overlaps with your profile")
        reasons.append(_source_reason(job.source, job.source_tier))
        if verify.reputation >= 0.8:
            reasons.append(f"Reputable company: {verify.canonical_company} ({verify.reputation_label})")
        else:
            reasons.append("Company not on the reputable list — verify its legitimacy")
        if verify.pay_status == "paid":
            reasons.append(f"Pay signal: {verify.pay_evidence}" if verify.pay_evidence else "Paid (as stated)")
        elif verify.pay_status == "unpaid":
            if verify.eligible:
                reasons.append("Unpaid — allowed only because the company is reputable")
            else:
                reasons.append("Unpaid at a non-reputable company — filtered out")
        else:
            reasons.append("Pay not stated — verify before applying")
        if loc_fit.note:
            reasons.append(loc_fit.note)
        for soft in verify.flags_soft:
            reasons.append(f"⚠ {soft}")

        prefs = cfg.preferences
        location_blocked = False
        location_block_reason = ""
        if loc_fit.restricted and not prefs.allow_jobs_outside_india:
            location_blocked = True
            location_block_reason = (
                f"{loc_fit.note} (enable allow_jobs_outside_india in config.toml to include roles abroad)"
            )
        elif loc_fit.kind == "onsite_abroad" and not prefs.allow_onsite_outside_india:
            location_blocked = True
            location_block_reason = (
                f"{loc_fit.note} (on-site roles abroad are disabled by allow_onsite_outside_india = false; "
                "only remote roles outside India are included)"
            )
        eligible = bool(verify.eligible and not location_blocked)

        if not verify.eligible:
            reject_reason = verify.reject_reason
        elif location_blocked:
            reject_reason = location_block_reason
        elif score < sc.min_match_score:
            reject_reason = f"Below minimum match score ({sc.min_match_score:g})"
        else:
            reject_reason = ""

        breakdown = {
            "skill": round(skill_score, 3),
            "semantic": round(semantic, 3),
            "role": round(role_score, 3),
            "relevance": round(relevance, 3),
            "trust": round(verify.trust, 2),
            "reputation": round(verify.reputation, 2),
            "pay_confidence": pay_confidence(verify.pay_status),
            "quality": round(quality, 3),
            "freshness": round(freshness, 3),
            "location_adjust": location_adj,
            "location_fit": loc_fit.kind,
            "location_note": loc_fit.note,
            "location_blocked": location_blocked,
            "matched_skills": matched[:15],
            "semantic_backend": engine.backend,
            "source_trust_label": verify.trust_label,
            "reputation_label": verify.reputation_label,
            "canonical_company": verify.canonical_company,
            "soft_flags": verify.flags_soft,
            "hard_flags": verify.flags_hard,
            "pay_evidence": verify.pay_evidence,
        }

        match = Match(
            job_uid=job.uid,
            score=round(score, 1),
            eligible=eligible,
            reject_reason=reject_reason,
            breakdown=breakdown,
            reasons=reasons,
            gaps=gaps,
            pay_status=verify.pay_status,
            updated_at=now.isoformat(),
        )
        matches[job.uid] = match

    # ---- optional LLM explanations for the best matches ---------------------
    if explainer is not None:
        ranked = sorted(
            (m for m in matches.values() if m.eligible),
            key=lambda m: -m.score,
        )[:10]
        by_uid = {job.uid: job for job, _ in candidates}
        for m in ranked:
            note = explainer.explain(profile, by_uid[m.job_uid], m)
            if note:
                m.breakdown["llm_note"] = note

    return list(matches.values())
