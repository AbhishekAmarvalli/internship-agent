"""Configuration loading: config.toml + .env + environment overrides."""
from __future__ import annotations

import os
import tomllib
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


# --------------------------------------------------------------------------- #
# .env loader (tiny, no dependency)
# --------------------------------------------------------------------------- #
def load_dotenv(path: Path) -> None:
    """Load KEY=VALUE lines from *path* into os.environ without overriding."""
    if not path.exists():
        return
    try:
        lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return
    for raw in lines:
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("export "):
            line = line[7:].strip()
        if "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in {"'", '"'}:
            value = value[1:-1]
        if key and key not in os.environ:
            os.environ[key] = value


# --------------------------------------------------------------------------- #
# Config dataclasses
# --------------------------------------------------------------------------- #
@dataclass
class ProfileConfig:
    github_username: str = ""
    linkedin_url: str = ""
    inbox_dir: str = "data/inbox"


@dataclass
class Preferences:
    prefer_remote: bool = True
    # Location-fit adjustments (score points). Assumes the candidate is in India;
    # edit the country markers in scoring/location_fit.py to target elsewhere.
    remote_boost: float = 5.0
    onsite_abroad_penalty: float = 25.0
    remote_restricted_penalty: float = 20.0
    # Master switch for roles abroad. Default only roles open in India (on-site/
    # hybrid in India or remote without a foreign restriction) are eligible.
    # When true, remote roles restricted to another region are eligible with
    # remote_restricted_penalty; on-site roles need allow_onsite_outside_india.
    allow_jobs_outside_india: bool = False
    # When allow_jobs_outside_india is true: true = also include on-site/hybrid
    # roles abroad (penalised); false = remote-only outside India (on-site/hybrid
    # roles abroad are rejected because they would require relocating).
    allow_onsite_outside_india: bool = True
    allow_paid_anywhere: bool = True
    unpaid_only_reputable: bool = True
    min_reputation_for_unpaid: float = 0.8
    excluded_companies: list[str] = field(default_factory=list)
    priority_companies: list[str] = field(default_factory=list)


@dataclass
class EligibilityConfig:
    """Who the candidate is, so postings that exclude them are gated out."""
    degree: str = ""
    year_of_study: int = 0  # 0 = year-of-study gate disabled
    graduation_year: int = 0  # 0 = graduation-year matching disabled
    year_gate: str = "reject_explicit"  # reject_explicit | warn | off
    degree_gate: str = "off"  # related | off
    flag_prior_experience: bool = False
    flag_cgpa_cutoff: bool = False

    @property
    def year_gate_active(self) -> bool:
        return self.year_of_study > 0 and self.year_gate != "off"

    @property
    def degree_gate_active(self) -> bool:
        return self.degree_gate == "related"


@dataclass
class ScoringConfig:
    min_match_score: float = 40.0
    notify_min_score: float = 45.0
    max_digest_items: int = 20
    max_dashboard_items: int = 150
    freshness_grace_days: int = 14
    skill_weight: float = 0.55
    semantic_weight: float = 0.25
    role_weight: float = 0.20


@dataclass
class SourcesConfig:
    greenhouse: list[str] = field(default_factory=list)
    lever: list[str] = field(default_factory=list)
    ashby: list[str] = field(default_factory=list)
    amazon: bool = True
    remotive: bool = True
    arbeitnow: bool = True
    remoteok: bool = True
    weworkremotely: bool = True
    himalayas: bool = True
    jobicy: bool = True
    workingnomads: bool = True
    useastra: bool = True
    useastra_pages: list[str] = field(
        default_factory=lambda: ["/data/internships", "/internships/region/india"]
    )
    timeout_seconds: int = 25
    max_jobs_per_feed: int = 500
    max_details_per_board: int = 60
    arbeitnow_pages: int = 2


@dataclass
class EmbeddingsConfig:
    mode: str = "auto"  # auto | off
    model: str = "sentence-transformers/all-MiniLM-L6-v2"


@dataclass
class LlmConfig:
    enabled: bool = False
    model_path: str = "models/tinyllama-1.1b-chat-v1.0.Q4_K_M.gguf"


@dataclass
class NotifyConfig:
    enabled: bool = True
    send_empty: bool = False
    timezone: str = "Asia/Kolkata"


@dataclass
class WebConfig:
    host: str = "127.0.0.1"
    port: int = 8765


@dataclass
class PaidOssConfig:
    enabled: bool = True
    include_in_digest: bool = True
    include_live_feeds: bool = True
    min_score: float = 35.0
    max_dashboard_items: int = 24
    digest_items: int = 3
    cli_items: int = 15
    timeout_seconds: float = 20.0
    focus_skills: list[str] = field(
        default_factory=lambda: ["Python", "ML/AI", "SQL/pandas", "Java", "C/C++"]
    )
    learning_goals: list[str] = field(
        default_factory=lambda: [
            "ML/AI research",
            "backend/APIs",
            "data engineering",
            "cloud/DevOps",
            "security/privacy",
            "systems/C++",
        ]
    )
    domains: list[str] = field(
        default_factory=lambda: [
            "AI/ML tools",
            "developer tools",
            "data & analytics",
            "databases/infra",
            "security/privacy",
            "science/health/social good",
            "web/full-stack",
        ]
    )
    location: str = "India"
    experience_level: str = "none"
    preferred_start: str = "immediate"
    availability_term_hours: int = 10
    availability_break_hours: int = 20
    prefer_microtasks: bool = True
    skill_weight: float = 0.35
    learning_weight: float = 0.25
    money_weight: float = 0.20
    speed_weight: float = 0.12
    access_weight: float = 0.08
    # ---- paid-project inventory (new live boards + local Algora import) ----
    # Shipped config.toml enables every source explicitly. These dataclass
    # defaults stay conservative for minimal/legacy test configs.
    opire: bool = True
    superteam: bool = False
    cantina: bool = False
    code4rena: bool = False
    sherlock: bool = False
    bugcrowd: bool = False
    immunefi: bool = False
    algora_legacy: bool = True  # optional local import: data/algora/*.json|csv
    max_inventory_items: int = 500  # embedded dashboard inventory cap; local snapshot is complete
    inventory_page_size: int = 30
    freshness_days: int = 30
    usd_inr_rate: float = 88.0
    fx_rate_date: str = "2026-12-25"
    fx_rate_note: str = "Offline configurable estimate from [paid_oss] usd_inr_rate / fx_rate_date; not a live FX quote."
    bugcrowd_pages: int = 15
    superteam_limit: int = 100
    superteam_detail_limit: int = 40
    cantina_limit: int = 100
    code4rena_pages: int = 3
    sherlock_pages: int = 2


@dataclass
class HackathonsConfig:
    """Upcoming hackathons from keyless public listings (dashboard section)."""
    enabled: bool = True
    min_score: float = 25.0
    max_dashboard_items: int = 60
    cli_items: int = 15
    # "Near me" home base. No city is recorded by default, so near-me = home country.
    home_country: str = "India"
    home_city: str = ""
    home_region: str = ""
    timeout_seconds: float = 20.0
    # Recorded preferences:
    # - free_only = only events explicitly labelled Free in the listing/source;
    #   paid and fee-not-stated events stay hidden. show_all disables the filter.
    fee_policy: str = "free_only"
    # - hide_mismatches = hide listings whose stated eligibility explicitly
    #   excludes a B.Tech student (high-school-only, PhD/doctoral-only,
    #   postgraduate-only, professionals-only, startups-only,
    #   foreign-residency-only). warn keeps them visible with a caveat.
    #   Softer restrictions (women-only, 18+, India-residency, invite-only)
    #   are always kept with a caveat, never hidden.
    eligibility_policy: str = "hide_mismatches"
    # Team preference: solo_or_small boosts events that allow solo or small teams;
    # any treats team size as neutral.
    team_preference: str = "solo_or_small"
    # Beginner preference: no_preference lowers the beginner-friendliness weight;
    # beginner_friendly restores it.
    beginner_preference: str = "no_preference"
    # Digest: include the current top hackathon picks whenever a digest is sent.
    include_in_digest: bool = True
    digest_items: int = 3
    # Network refresh cadence (days). Hackathon sources are re-fetched only when
    # a source's cached copy is older than this; other runs reuse the cache.
    refresh_days: int = 7
    devpost: bool = True
    devpost_pages: int = 6
    devfolio: bool = True
    devfolio_detail_limit: int = 24
    mlh: bool = True
    mlh_season: str = ""  # empty = auto (Aug-Dec uses next year's season)
    mlh_detail_limit: int = 60
    unstop: bool = True
    unstop_pages: int = 2
    dorahacks: bool = True
    dorahacks_pages: int = 2
    hackerearth: bool = True
    hack2skill: bool = True
    hack2skill_records: int = 100
    kaggle: bool = True
    kaggle_limit: int = 50
    university_techfests: bool = True


@dataclass
class Config:
    base_dir: Path
    data_dir: Path
    docs_dir: Path
    config_path: Path
    profile: ProfileConfig
    preferences: Preferences
    scoring: ScoringConfig
    eligibility: EligibilityConfig
    sources: SourcesConfig
    embeddings: EmbeddingsConfig
    llm: LlmConfig
    notify: NotifyConfig
    web: WebConfig
    paid_oss: PaidOssConfig = field(default_factory=PaidOssConfig)
    hackathons: HackathonsConfig = field(default_factory=HackathonsConfig)

    # -- derived paths ------------------------------------------------------
    @property
    def raw_dir(self) -> Path:
        return self.data_dir / "raw"

    @property
    def inbox_dir(self) -> Path:
        p = Path(self.profile.inbox_dir)
        return p if p.is_absolute() else self.base_dir / p

    @property
    def outbox_dir(self) -> Path:
        return self.data_dir / "outbox"

    @property
    def logs_dir(self) -> Path:
        return self.base_dir / "logs"

    @property
    def db_path(self) -> Path:
        return self.data_dir / "agent.db"

    @property
    def profile_path(self) -> Path:
        return self.data_dir / "profile.json"

    @property
    def oss_matches_path(self) -> Path:
        return self.data_dir / "oss_matches.json"

    @property
    def oss_live_path(self) -> Path:
        return self.data_dir / "oss_live.json"

    @property
    def paid_projects_cache_path(self) -> Path:
        return self.data_dir / "paid_projects_cache.json"

    @property
    def paid_projects_inventory_path(self) -> Path:
        return self.data_dir / "paid_projects_inventory.json"

    @property
    def paid_projects_state_path(self) -> Path:
        return self.data_dir / "paid_projects_state.json"

    @property
    def algora_import_dir(self) -> Path:
        return self.data_dir / "algora"

    @property
    def hackathons_matches_path(self) -> Path:
        return self.data_dir / "hackathons_matches.json"

    @property
    def hackathons_cache_path(self) -> Path:
        return self.data_dir / "hackathons_cache.json"

    @property
    def llm_model_path(self) -> Path:
        p = Path(self.llm.model_path)
        return p if p.is_absolute() else self.base_dir / p

    def ensure_dirs(self) -> None:
        for d in (
            self.data_dir,
            self.raw_dir,
            self.inbox_dir,
            self.outbox_dir,
            self.logs_dir,
            self.docs_dir,
        ):
            d.mkdir(parents=True, exist_ok=True)


def _sec(raw: dict[str, Any], name: str) -> dict[str, Any]:
    val = raw.get(name, {})
    return val if isinstance(val, dict) else {}


def _list_str(value: Any) -> list[str]:
    if not isinstance(value, list):
        return []
    return [str(x).strip() for x in value if str(x).strip()]


def load_config(
    config_path: str | Path | None = None,
    base_dir: str | Path | None = None,
) -> Config:
    """Load config.toml (relative to the project root by default)."""
    base = Path(base_dir or os.environ.get("INTERN_AGENT_HOME") or Path(__file__).resolve().parent.parent)
    base = base.resolve()
    load_dotenv(base / ".env")

    cfg_path = Path(config_path) if config_path else base / "config.toml"
    if not cfg_path.is_absolute():
        cfg_path = (base / cfg_path).resolve()
    raw: dict[str, Any] = {}
    if cfg_path.exists():
        with cfg_path.open("rb") as fh:
            raw = tomllib.load(fh)

    p = _sec(raw, "profile")
    profile = ProfileConfig(
        github_username=str(p.get("github_username", "")).strip(),
        linkedin_url=str(p.get("linkedin_url", "")).strip(),
        inbox_dir=str(p.get("inbox_dir", "data/inbox")),
    )

    pr = _sec(raw, "preferences")
    preferences = Preferences(
        prefer_remote=bool(pr.get("prefer_remote", True)),
        remote_boost=float(pr.get("remote_boost", 5.0)),
        onsite_abroad_penalty=float(pr.get("onsite_abroad_penalty", 25.0)),
        remote_restricted_penalty=float(pr.get("remote_restricted_penalty", 20.0)),
        allow_jobs_outside_india=bool(pr.get("allow_jobs_outside_india", False)),
        allow_onsite_outside_india=bool(pr.get("allow_onsite_outside_india", True)),
        allow_paid_anywhere=bool(pr.get("allow_paid_anywhere", True)),
        unpaid_only_reputable=bool(pr.get("unpaid_only_reputable", True)),
        min_reputation_for_unpaid=float(pr.get("min_reputation_for_unpaid", 0.8)),
        excluded_companies=_list_str(pr.get("excluded_companies", [])),
        priority_companies=_list_str(pr.get("priority_companies", [])),
    )

    el = _sec(raw, "eligibility")
    el_defaults = EligibilityConfig()
    eligibility = EligibilityConfig(
        degree=str(el.get("degree", "")).strip(),
        year_of_study=int(el.get("year_of_study", 0) or 0),
        graduation_year=int(el.get("graduation_year", 0) or 0),
        year_gate=str(el.get("year_gate", el_defaults.year_gate)).strip().lower() or el_defaults.year_gate,
        degree_gate=str(el.get("degree_gate", el_defaults.degree_gate)).strip().lower() or el_defaults.degree_gate,
        flag_prior_experience=bool(el.get("flag_prior_experience", el_defaults.flag_prior_experience)),
        flag_cgpa_cutoff=bool(el.get("flag_cgpa_cutoff", el_defaults.flag_cgpa_cutoff)),
    )

    sc = _sec(raw, "scoring")
    scoring = ScoringConfig(
        min_match_score=float(sc.get("min_match_score", 40.0)),
        notify_min_score=float(sc.get("notify_min_score", 45.0)),
        max_digest_items=int(sc.get("max_digest_items", 20)),
        max_dashboard_items=int(sc.get("max_dashboard_items", 150)),
        freshness_grace_days=int(sc.get("freshness_grace_days", 14)),
        skill_weight=float(sc.get("skill_weight", 0.55)),
        semantic_weight=float(sc.get("semantic_weight", 0.25)),
        role_weight=float(sc.get("role_weight", 0.20)),
    )

    so = _sec(raw, "sources")
    sources = SourcesConfig(
        greenhouse=_list_str(so.get("greenhouse", [])),
        lever=_list_str(so.get("lever", [])),
        ashby=_list_str(so.get("ashby", [])),
        amazon=bool(so.get("amazon", True)),
        remotive=bool(so.get("remotive", True)),
        arbeitnow=bool(so.get("arbeitnow", True)),
        remoteok=bool(so.get("remoteok", True)),
        weworkremotely=bool(so.get("weworkremotely", True)),
        himalayas=bool(so.get("himalayas", True)),
        jobicy=bool(so.get("jobicy", True)),
        workingnomads=bool(so.get("workingnomads", True)),
        useastra=bool(so.get("useastra", True)),
        useastra_pages=_list_str(so.get("useastra_pages", [])) or SourcesConfig().useastra_pages,
        timeout_seconds=int(so.get("timeout_seconds", 25)),
        max_jobs_per_feed=int(so.get("max_jobs_per_feed", 500)),
        max_details_per_board=int(so.get("max_details_per_board", 60)),
        arbeitnow_pages=int(so.get("arbeitnow_pages", 2)),
    )

    em = _sec(raw, "embeddings")
    embeddings = EmbeddingsConfig(
        mode=str(em.get("mode", "auto")).lower(),
        model=str(em.get("model", "sentence-transformers/all-MiniLM-L6-v2")),
    )

    ll = _sec(raw, "llm")
    llm = LlmConfig(
        enabled=bool(ll.get("enabled", False)),
        model_path=str(ll.get("model_path", "models/tinyllama-1.1b-chat-v1.0.Q4_K_M.gguf")),
    )

    no = _sec(raw, "notify")
    notify = NotifyConfig(
        enabled=bool(no.get("enabled", True)),
        send_empty=bool(no.get("send_empty", False)),
        timezone=str(no.get("timezone", "Asia/Kolkata")),
    )

    we = _sec(raw, "web")
    web = WebConfig(
        host=str(we.get("host", "127.0.0.1")),
        port=int(we.get("port", 8765)),
    )

    po = _sec(raw, "paid_oss")
    po_defaults = PaidOssConfig()
    paid_oss = PaidOssConfig(
        enabled=bool(po.get("enabled", True)),
        include_in_digest=bool(po.get("include_in_digest", True)),
        include_live_feeds=bool(po.get("include_live_feeds", True)),
        min_score=float(po.get("min_score", 35.0)),
        max_dashboard_items=int(po.get("max_dashboard_items", 24)),
        digest_items=int(po.get("digest_items", 3)),
        cli_items=int(po.get("cli_items", 15)),
        timeout_seconds=float(po.get("timeout_seconds", 20.0)),
        focus_skills=_list_str(po.get("focus_skills", po_defaults.focus_skills)) or po_defaults.focus_skills,
        learning_goals=_list_str(po.get("learning_goals", po_defaults.learning_goals)) or po_defaults.learning_goals,
        domains=_list_str(po.get("domains", po_defaults.domains)) or po_defaults.domains,
        location=str(po.get("location", "India")),
        experience_level=str(po.get("experience_level", "none")),
        preferred_start=str(po.get("preferred_start", "immediate")),
        availability_term_hours=int(po.get("availability_term_hours", 10)),
        availability_break_hours=int(po.get("availability_break_hours", 20)),
        prefer_microtasks=bool(po.get("prefer_microtasks", True)),
        skill_weight=float(po.get("skill_weight", 0.35)),
        learning_weight=float(po.get("learning_weight", 0.25)),
        money_weight=float(po.get("money_weight", 0.20)),
        speed_weight=float(po.get("speed_weight", 0.12)),
        access_weight=float(po.get("access_weight", 0.08)),
        opire=bool(po.get("opire", po_defaults.opire)),
        superteam=bool(po.get("superteam", po_defaults.superteam)),
        cantina=bool(po.get("cantina", po_defaults.cantina)),
        code4rena=bool(po.get("code4rena", po_defaults.code4rena)),
        sherlock=bool(po.get("sherlock", po_defaults.sherlock)),
        bugcrowd=bool(po.get("bugcrowd", po_defaults.bugcrowd)),
        immunefi=bool(po.get("immunefi", po_defaults.immunefi)),
        algora_legacy=bool(po.get("algora_legacy", po_defaults.algora_legacy)),
        max_inventory_items=int(po.get("max_inventory_items", po_defaults.max_inventory_items)),
        inventory_page_size=max(10, int(po.get("inventory_page_size", po_defaults.inventory_page_size))),
        freshness_days=max(1, int(po.get("freshness_days", po_defaults.freshness_days))),
        usd_inr_rate=float(po.get("usd_inr_rate", po_defaults.usd_inr_rate)),
        fx_rate_date=str(po.get("fx_rate_date", po_defaults.fx_rate_date)).strip(),
        fx_rate_note=str(po.get("fx_rate_note", po_defaults.fx_rate_note)).strip(),
        bugcrowd_pages=max(1, int(po.get("bugcrowd_pages", po_defaults.bugcrowd_pages))),
        superteam_limit=max(1, int(po.get("superteam_limit", po_defaults.superteam_limit))),
        superteam_detail_limit=max(0, int(po.get("superteam_detail_limit", po_defaults.superteam_detail_limit))),
        cantina_limit=max(1, int(po.get("cantina_limit", po_defaults.cantina_limit))),
        code4rena_pages=max(0, int(po.get("code4rena_pages", po_defaults.code4rena_pages))),
        sherlock_pages=max(1, int(po.get("sherlock_pages", po_defaults.sherlock_pages))),
    )

    ha = _sec(raw, "hackathons")
    ha_defaults = HackathonsConfig()
    _fee = str(ha.get("fee_policy", ha_defaults.fee_policy)).strip().lower()
    _elig = str(ha.get("eligibility_policy", ha_defaults.eligibility_policy)).strip().lower()
    _team = str(ha.get("team_preference", ha_defaults.team_preference)).strip().lower()
    _beginner = str(ha.get("beginner_preference", ha_defaults.beginner_preference)).strip().lower()
    hackathons = HackathonsConfig(
        enabled=bool(ha.get("enabled", ha_defaults.enabled)),
        min_score=float(ha.get("min_score", ha_defaults.min_score)),
        max_dashboard_items=int(ha.get("max_dashboard_items", ha_defaults.max_dashboard_items)),
        cli_items=int(ha.get("cli_items", ha_defaults.cli_items)),
        home_country=str(ha.get("home_country", ha_defaults.home_country)).strip() or ha_defaults.home_country,
        home_city=str(ha.get("home_city", ha_defaults.home_city)).strip(),
        home_region=str(ha.get("home_region", ha_defaults.home_region)).strip(),
        timeout_seconds=float(ha.get("timeout_seconds", ha_defaults.timeout_seconds)),
        fee_policy=_fee if _fee in {"free_only", "show_all"} else ha_defaults.fee_policy,
        eligibility_policy=(
            _elig if _elig in {"hide_mismatches", "warn"} else ha_defaults.eligibility_policy
        ),
        team_preference=(
            _team if _team in {"solo_or_small", "any"} else ha_defaults.team_preference
        ),
        beginner_preference=(
            _beginner
            if _beginner in {"no_preference", "beginner_friendly"}
            else ha_defaults.beginner_preference
        ),
        include_in_digest=bool(ha.get("include_in_digest", ha_defaults.include_in_digest)),
        digest_items=int(ha.get("digest_items", ha_defaults.digest_items)),
        refresh_days=int(ha.get("refresh_days", ha_defaults.refresh_days)),
        devpost=bool(ha.get("devpost", ha_defaults.devpost)),
        devpost_pages=int(ha.get("devpost_pages", ha_defaults.devpost_pages)),
        devfolio=bool(ha.get("devfolio", ha_defaults.devfolio)),
        devfolio_detail_limit=int(ha.get("devfolio_detail_limit", ha_defaults.devfolio_detail_limit)),
        mlh=bool(ha.get("mlh", ha_defaults.mlh)),
        mlh_season=str(ha.get("mlh_season", ha_defaults.mlh_season)).strip(),
        mlh_detail_limit=int(ha.get("mlh_detail_limit", ha_defaults.mlh_detail_limit)),
        unstop=bool(ha.get("unstop", ha_defaults.unstop)),
        unstop_pages=int(ha.get("unstop_pages", ha_defaults.unstop_pages)),
        dorahacks=bool(ha.get("dorahacks", ha_defaults.dorahacks)),
        dorahacks_pages=int(ha.get("dorahacks_pages", ha_defaults.dorahacks_pages)),
        hackerearth=bool(ha.get("hackerearth", ha_defaults.hackerearth)),
        hack2skill=bool(ha.get("hack2skill", ha_defaults.hack2skill)),
        hack2skill_records=int(ha.get("hack2skill_records", ha_defaults.hack2skill_records)),
        kaggle=bool(ha.get("kaggle", ha_defaults.kaggle)),
        kaggle_limit=int(ha.get("kaggle_limit", ha_defaults.kaggle_limit)),
        university_techfests=bool(ha.get("university_techfests", ha_defaults.university_techfests)),
    )

    data_env = os.environ.get("INTERN_AGENT_DATA_DIR", "").strip()
    data_dir = Path(data_env).expanduser() if data_env else base / "data"
    if not data_dir.is_absolute():
        data_dir = (base / data_dir).resolve()

    docs_env = os.environ.get("INTERN_AGENT_DOCS_DIR", "").strip()
    docs_dir = Path(docs_env).expanduser() if docs_env else base / "docs"
    if not docs_dir.is_absolute():
        docs_dir = (base / docs_dir).resolve()

    cfg = Config(
        base_dir=base,
        data_dir=data_dir,
        docs_dir=docs_dir,
        config_path=cfg_path,
        profile=profile,
        preferences=preferences,
        scoring=scoring,
        eligibility=eligibility,
        sources=sources,
        embeddings=embeddings,
        llm=llm,
        notify=notify,
        web=web,
        paid_oss=paid_oss,
        hackathons=hackathons,
    )
    cfg.ensure_dirs()
    return cfg
