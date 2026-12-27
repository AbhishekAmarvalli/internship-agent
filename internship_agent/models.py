"""Data models shared across the package."""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any


@dataclass
class Job:
    uid: str
    source: str
    source_tier: str  # official | curated | aggregator
    company: str
    title: str
    location: str = ""
    remote: bool = False
    url: str = ""
    apply_url: str = ""
    description: str = ""
    tags: list[str] = field(default_factory=list)
    salary: str = ""
    posted_at: str | None = None
    first_seen: str | None = None
    last_seen: str | None = None
    active: bool = True

    def search_text(self) -> str:
        """Text used for matching: title + tags + description."""
        return " ".join(p for p in (self.title, " ".join(self.tags), self.description) if p)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class Match:
    job_uid: str
    score: float
    eligible: bool
    reject_reason: str = ""
    breakdown: dict[str, Any] = field(default_factory=dict)
    reasons: list[str] = field(default_factory=list)
    gaps: list[str] = field(default_factory=list)
    pay_status: str = "unknown"
    notified_at: str | None = None
    updated_at: str = ""

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class SourceReport:
    source: str
    tier: str
    ok: bool = False
    fetched: int = 0
    kept: int = 0
    error: str = ""
    duration_ms: int = 0

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class OssOpportunity:
    """A paid open-source opportunity: bounty, microtask, mentorship, fellowship, grant or hackathon."""
    id: str
    kind: str  # mentorship | bounty | fellowship | sponsored_project | hackathon
    title: str
    org: str
    url: str
    apply_url: str = ""
    description: str = ""
    pay_text: str = ""
    pay_kind: str = "varies"  # guaranteed | bounty | varies | select | prize
    pay_usd_est: float | None = None
    pace: str = "cohort"  # microtask | cohort | project
    intensity: str = "unknown"  # flexible | part_time | full_time | unknown
    weekly_hours: str = ""
    remote: bool = True
    india_eligible: str = "yes"  # yes | conditional | check
    student_ok: bool = True
    experience_required: bool = False
    availability: str = "upcoming"  # open | upcoming | tba
    deadline: str | None = None
    deadline_text: str = ""
    timeline: str = ""
    skills: list[str] = field(default_factory=list)
    learning: list[str] = field(default_factory=list)
    domains: list[str] = field(default_factory=list)
    requirements: list[str] = field(default_factory=list)
    source: str = "curated"
    verified_on: str = ""
    live: bool = False
    competition: int = 0  # raw count the source publishes: solvers/claimers, submissions or findings (see competition_known/text)
    competition_known: bool = True  # False when raw competition is absent or not a competitor count

    # ---- paid-project inventory metadata (all optional for curated entries) ----
    source_category: str = "curated"  # curated|open_source_bounties|web3_tasks|security_bounties|audit_contests|legacy_algora
    sources: list[str] = field(default_factory=list)
    source_urls: list[str] = field(default_factory=list)
    reward_summaries: list[str] = field(default_factory=list)
    pay_currency: str = ""
    pay_original: float | None = None
    pay_original_text: str = ""
    pay_basis: str = "fixed"  # fixed|range|max|pool|points|varies
    pay_kind_label: str = ""
    effort: str = ""  # microtask|short|day|days|week|multi_week
    effort_estimated: bool = False
    skill_level: str = "intermediate"  # beginner|intermediate|advanced
    portfolio_value: str = "medium"  # low|medium|high
    trust_level: str = "verified_platform"  # verified_platform|community|unverified
    funding_proof: str = ""
    repo_activity: str = ""
    clarity: str = ""
    scam_signals: list[str] = field(default_factory=list)
    trust_notes: list[str] = field(default_factory=list)
    updated_at: str | None = None
    published_at: str | None = None
    first_seen: str | None = None
    last_seen: str | None = None
    source_status: str = "open"
    competition_text: str = ""
    linked_prs: int = 0
    claim_count: int = 0
    caveats: list[str] = field(default_factory=list)
    dedupe_key: str = ""
    auto_status: str = ""
    source_meta: dict[str, Any] = field(default_factory=dict)

    def search_text(self) -> str:
        return " ".join(
            p
            for p in (
                self.title,
                self.org,
                self.description,
                " ".join(self.skills),
                " ".join(self.learning),
                " ".join(self.domains),
                self.pay_text,
                self.timeline,
                self.weekly_hours,
                self.effort,
                " ".join(self.caveats),
                " ".join(self.trust_notes),
            )
            if p
        )

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "OssOpportunity":
        allowed = {f for f in cls.__dataclass_fields__}  # type: ignore[attr-defined]
        return cls(**{k: v for k, v in (data or {}).items() if k in allowed})


@dataclass
class Hackathon:
    """A hackathon listing from a trusted public source (facts only, caveats kept)."""
    id: str
    source: str  # devpost | devfolio | mlh | unstop | dorahacks
    title: str
    org: str = ""
    url: str = ""
    apply_url: str = ""
    mode: str = "unknown"  # online | offline | hybrid | unknown
    location: str = ""
    city: str = ""
    region: str = ""
    country: str = ""
    venue: str = ""
    starts_at: str | None = None  # YYYY-MM-DD
    ends_at: str | None = None
    reg_deadline: str | None = None
    date_text: str = ""
    cost: str = "unknown"  # free | paid | unknown
    cost_text: str = "Fee not stated — verify on the official page"
    cost_evidence: str = ""
    fee_amount: float | None = None
    fee_currency: str = ""
    prize_text: str = ""
    themes: list[str] = field(default_factory=list)
    skills: list[str] = field(default_factory=list)
    team_text: str = ""
    team_min: int | None = None
    team_max: int | None = None
    eligibility_text: str = ""
    description: str = ""
    invite_only: bool = False
    also_on: list[str] = field(default_factory=list)
    caveats: list[str] = field(default_factory=list)
    fetched_at: str = ""

    def search_text(self) -> str:
        return " ".join(
            p
            for p in (
                self.title,
                self.org,
                self.location,
                self.venue,
                self.cost_text,
                self.prize_text,
                self.eligibility_text,
                self.description,
                " ".join(self.themes),
                " ".join(self.skills),
            )
            if p
        )

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Hackathon":
        allowed = {f for f in cls.__dataclass_fields__}  # type: ignore[attr-defined]
        return cls(**{k: v for k, v in (data or {}).items() if k in allowed})


@dataclass
class Profile:
    name: str = ""
    headline: str = ""
    location: str = ""
    summary: str = ""
    skills: list[str] = field(default_factory=list)
    skill_weights: dict[str, float] = field(default_factory=dict)
    projects: list[dict[str, Any]] = field(default_factory=list)
    experience: list[str] = field(default_factory=list)
    education: list[str] = field(default_factory=list)
    certifications: list[str] = field(default_factory=list)
    languages: dict[str, int] = field(default_factory=dict)
    links: dict[str, str] = field(default_factory=dict)
    sources: dict[str, Any] = field(default_factory=dict)
    updated_at: str = ""
    text: str = ""

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Profile":
        allowed = {f for f in cls.__dataclass_fields__}  # type: ignore[attr-defined]
        return cls(**{k: v for k, v in (data or {}).items() if k in allowed})
