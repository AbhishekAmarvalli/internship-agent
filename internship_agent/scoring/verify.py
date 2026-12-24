"""Verification engine: trust tier, scam/fee checks, pay status, reputation."""
from __future__ import annotations

from dataclasses import dataclass, field
from urllib.parse import urlparse

from ..config import Config
from ..models import Job
from ..sources.base import SOURCE_TIER_LABEL, SOURCE_TRUST
from ..taxonomy import (
    URL_SHORTENERS,
    detect_pay,
    find_scam_flags,
    lookup_reputation,
    reputation_label,
)


@dataclass
class VerifyResult:
    eligible: bool = True
    reject_reason: str = ""
    trust: float = 0.5
    trust_label: str = "Unknown source"
    reputation: float = 0.4
    reputation_label: str = "Unverified company"
    canonical_company: str = ""
    flags_hard: list[str] = field(default_factory=list)
    flags_soft: list[str] = field(default_factory=list)
    pay_status: str = "unknown"
    pay_evidence: str = ""
    remote: bool = False


def _url_issues(job: Job) -> list[str]:
    issues: list[str] = []
    for raw in (job.url, job.apply_url):
        if not raw:
            continue
        try:
            parsed = urlparse(raw)
        except ValueError:
            issues.append("Malformed application URL")
            continue
        host = (parsed.netloc or "").lower().split(":")[0]
        if not host or parsed.scheme not in {"http", "https"}:
            issues.append("Application URL is not a valid http(s) link")
        elif host in URL_SHORTENERS:
            issues.append("Uses a link shortener instead of a company/ATS link")
        elif host.replace(".", "").isdigit():
            issues.append("Application URL points to a raw IP address")
    return issues


def _priority_match(company: str, priority: list[str]) -> str | None:
    low = (company or "").lower()
    for p in priority:
        p = (p or "").strip()
        if p and p.lower() in low:
            return p
    return None


def verify_job(job: Job, cfg: Config) -> VerifyResult:
    """Decide whether a job is genuine/eligible and score trust & reputation."""
    prefs = cfg.preferences
    res = VerifyResult()

    # --- trust in the source ------------------------------------------------
    res.trust = float(SOURCE_TRUST.get(job.source_tier, 0.5))
    res.trust_label = SOURCE_TIER_LABEL.get(job.source_tier, "Unknown source")

    # --- reputation ---------------------------------------------------------
    rep = lookup_reputation(job.company)
    if rep:
        canonical, rep_score, rep_label = rep
        res.canonical_company = canonical
        res.reputation = rep_score
        res.reputation_label = rep_label
    else:
        res.canonical_company = job.company
        if job.source_tier == "official":
            res.reputation = 0.55
            res.reputation_label = "Established company (official ATS)"
        elif job.source_tier == "curated":
            res.reputation = 0.45
            res.reputation_label = "Unverified company (curated board)"
        else:
            res.reputation = 0.4
            res.reputation_label = "Unverified company"
    priority = _priority_match(job.company, prefs.priority_companies)
    if priority:
        res.reputation = max(res.reputation, 0.95)
        res.reputation_label = f"Priority company: {priority}"

    # --- scam / fee flags (includes rules from your existing auto-intern flow)
    text_all = f"{job.title}\n{job.description}"
    for label, hard in find_scam_flags(text_all):
        (res.flags_hard if hard else res.flags_soft).append(label)
    for issue in _url_issues(job):
        if issue not in res.flags_hard:
            res.flags_hard.append(issue)
    if not job.company or job.company.strip().lower() in {"unknown", "confidential", "n/a"}:
        res.flags_soft.append("Company name not stated")

    # --- pay status ---------------------------------------------------------
    res.pay_status, res.pay_evidence = detect_pay(job.salary, job.description)

    # --- remote -------------------------------------------------------------
    res.remote = job.remote

    # --- eligibility gates --------------------------------------------------
    low_company = (job.company or "").lower()
    for excluded in prefs.excluded_companies:
        ex = (excluded or "").strip().lower()
        if ex and ex in low_company:
            res.eligible = False
            res.reject_reason = f"Excluded company (config): {excluded}"
            return res

    if res.flags_hard:
        res.eligible = False
        res.reject_reason = "Scam / fee red flag: " + res.flags_hard[0]
        return res

    if not prefs.allow_paid_anywhere and res.reputation < 0.8:
        res.eligible = False
        res.reject_reason = "Paid internships are limited to reputable companies (config)"
        return res

    if res.pay_status == "unpaid" and prefs.unpaid_only_reputable:
        if res.reputation < prefs.min_reputation_for_unpaid:
            res.eligible = False
            res.reject_reason = (
                "Unpaid internship at a company that is not on the reputable list"
            )
            return res

    return res


def pay_confidence(status: str) -> float:
    return {"paid": 1.0, "unknown": 0.7, "unpaid": 0.25}.get(status, 0.7)
