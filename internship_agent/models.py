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
