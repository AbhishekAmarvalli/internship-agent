"""Skill matching and role helpers for scoring."""
from __future__ import annotations

from collections.abc import Iterable

from ..taxonomy import CORE_CATEGORIES, Skill, find_skills


def match_skills(
    job_text: str,
    profile_skills: Iterable[str],
    profile_weights: dict[str, float],
) -> tuple[float, list[str], list[str]]:
    """Return (skill_score 0..1, matched skill names, gap skill names).

    The score is the weighted sum of your skills that appear in the job text,
    divided by a fixed-ish denominator so jobs hitting *more* of your skills
    score higher.
    """
    profile_set = set(profile_skills)
    found = find_skills(job_text)
    matched: list[tuple[Skill, int]] = []
    missing: list[tuple[Skill, int]] = []
    for sk, count in found:
        if sk.name in profile_set:
            matched.append((sk, count))
        elif sk.category in CORE_CATEGORIES:
            missing.append((sk, count))
    matched.sort(key=lambda p: (-p[0].weight, p[0].name))
    missing.sort(key=lambda p: (-p[0].weight, p[0].name))

    total_weight = sum(profile_weights.values()) if profile_weights else 8.0
    denominator = max(5.0, min(total_weight, 9.0))
    matched_weight = sum(sk.weight for sk, _ in matched)
    score = min(1.0, matched_weight / denominator) if denominator > 0 else 0.0

    matched_names = [sk.name for sk, _ in matched]
    gap_names = [sk.name for sk, _ in missing][:6]
    return round(score, 4), matched_names, gap_names


def job_skills(text: str, limit: int = 20) -> list[str]:
    """Return canonical skill names found in *text*, strongest first."""
    found = find_skills(text)
    found.sort(key=lambda p: (-p[0].weight, p[0].name))
    return [sk.name for sk, _ in found][:limit]
