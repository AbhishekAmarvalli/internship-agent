"""Enrichment helpers for the paid-project inventory.

These functions are pure/local (no network): currency estimates, pay labels,
effort/skill/trust estimates, eligibility checks, dedupe keys and stats.
"""
from __future__ import annotations

import re
from datetime import date, datetime, timezone
from typing import Any
from urllib.parse import urlparse

from ..config import Config

# --------------------------------------------------------------------------- #
# Labels
# --------------------------------------------------------------------------- #
SOURCE_LABELS: dict[str, str] = {
    "curated": "Curated program",
    "opire": "Opire",
    "superteam": "Superteam Earn",
    "cantina": "Cantina",
    "code4rena": "Code4rena",
    "sherlock": "Sherlock",
    "bugcrowd": "Bugcrowd",
    "immunefi": "Immunefi",
    "algora_legacy": "Algora legacy import",
}
LIVE_SOURCE_ORDER: tuple[str, ...] = (
    "opire",
    "superteam",
    "cantina",
    "code4rena",
    "sherlock",
    "bugcrowd",
    "immunefi",
    "algora_legacy",
)

CATEGORY_LABELS: dict[str, str] = {
    "curated": "Curated program",
    "open_source_bounties": "Open-source dev bounties",
    "web3_tasks": "Web3 / crypto task board",
    "security_bounties": "Security bug bounty",
    "audit_contests": "Smart-contract audit contest",
    "legacy_algora": "Legacy Algora import",
}

PAY_KIND_LABELS: dict[str, str] = {
    # "guaranteed" means the stated stipend is paid once selected/completed;
    # selection itself is competitive and modelled separately via crowding.
    "guaranteed": "Stipend if accepted",
    "bounty": "Cash bounty",
    "varies": "Pay varies / verify",
    "select": "Grant / selective",
    "prize": "Prize pool",
}

# More specific labels used by the new paid-project boards.
PAY_KIND_DETAIL_LABELS: dict[str, str] = {
    "bounty": "Cash bounty",
    "contract": "Paid contract",
    "paid_trial": "Paid trial",
    "grant": "Grant",
    "prize": "Prize",
    "swag": "Swag / kudos",
    "points": "Points / kudos",
    "audit_pool": "Audit contest prize pool",
    "bug_bounty": "Security bug bounty",
}

SKILL_LEVEL_LABELS: dict[str, str] = {
    "beginner": "Beginner-friendly",
    "intermediate": "Intermediate",
    "advanced": "Advanced",
}

PORTFOLIO_LABELS: dict[str, str] = {
    "low": "Low portfolio value",
    "medium": "Medium portfolio value",
    "high": "High portfolio value",
}

TRUST_LABELS: dict[str, str] = {
    "verified_platform": "Verified platform",
    "community": "Community / imported",
    "unverified": "Unverified — verify before work",
}

EFFORT_LABELS: dict[str, str] = {
    "microtask": "Microtask (<2h)",
    "short": "Short (a few hours)",
    "day": "About a day",
    "days": "A few days",
    "week": "About a week",
    "multi_week": "Multi-week",
}
EFFORT_ORDER: tuple[str, ...] = ("microtask", "short", "day", "days", "week", "multi_week")
EFFORT_FACTOR: dict[str, float] = {
    "microtask": 1.0,
    "short": 0.9,
    "day": 0.8,
    "days": 0.65,
    "week": 0.5,
    "multi_week": 0.3,
}

# Offline static conversion estimates to USD. Stablecoins are valued at ~$1.
STABLE_TOKENS = {
    "USDC", "USDT", "DAI", "RLUSD", "PYUSD", "FDUSD", "USDS", "TUSD", "USDE", "USDG",
}
_FIAT_TO_USD = {"USD": 1.0, "EUR": 1.08, "GBP": 1.27}

# Spam / scam patterns (used to hide obvious junk from live boards and imports).
SPAM_RE = re.compile(
    r"\b(?:captcha|capcha|hcaptcha|hcapcha|recaptcha|"
    r"bypass\s+(?:login|captcha|verification|paywall)|"
    r"crack(?:ed|ing)?\s+(?:account|software|license)|"
    r"casino|betting|adult|porn|loan\s+shark|recover\s+stolen|"
    r"hack\s+(?:account|instagram|whatsapp))\b",
    re.IGNORECASE,
)
SCAM_RE = re.compile(
    r"(?:pay|send)\s+(?:a\s+)?(?:registration|processing|activation|joining)\s+fee|"
    r"registration\s+fee|processing\s+fee|"
    r"guaranteed\s+(?:profit|returns?|income)|"
    r"double\s+your\s+(?:money|crypto)|"
    r"seed\s+phrase|private\s+key|connect\s+wallet\s+to\s+claim|"
    r"dm\s+(?:me\s+)?on\s+telegram|whatsapp\s+me|"
    r"recover\s+(?:stolen|hacked)|"
    r"no\s+risk\s+(?:profit|income)",
    re.IGNORECASE,
)

_ROMAN_COUNTRIES = (
    "united states", "u.s.a", "u.s.", "usa", "uk", "united kingdom",
    "canada", "australia", "europe", "european union", "eu", "eea",
    "germany", "france", "spain", "italy", "netherlands", "singapore",
    "nigeria", "pakistan", "bangladesh", "sri lanka", "china", "japan",
    "south korea", "russia", "brazil", "south africa", "uae",
)
_COUNTRY_ALT = "|".join(re.escape(c) for c in _ROMAN_COUNTRIES)
_RESTRICT_ONLY_RE = re.compile(
    rf"\b(?:{_COUNTRY_ALT})\s*(?:residents?|citizens?|based)?\s*only\b",
    re.IGNORECASE,
)
_RESTRICT_OPEN_RE = re.compile(
    rf"\bonly\s+(?:for|open\s+to|available\s+to|eligible)\s+"
    rf"(?:residents?|citizens?|people|users|developers?)?\s*"
    rf"(?:in|of|from)?\s*(?:the\s+)?(?:{_COUNTRY_ALT})\b",
    re.IGNORECASE,
)
_RESTRICT_MUST_RE = re.compile(
    rf"\bmust\s+(?:be\s+)?(?:a\s+)?(?:resident|citizen|based)\s+(?:in|of)\s+"
    rf"(?:the\s+)?(?:{_COUNTRY_ALT})\b",
    re.IGNORECASE,
)

_ALLOWED_REGIONS = {
    "", "global", "worldwide", "world", "anywhere", "remote", "india", "all",
    "international", "online", "global remote",
}


# --------------------------------------------------------------------------- #
# Dates and money
# --------------------------------------------------------------------------- #
def parse_dt(value: Any) -> datetime | None:
    """Best-effort parse of ISO strings, epoch seconds or epoch milliseconds."""
    if value is None or value == "":
        return None
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        ts = float(value)
        if ts > 1e11:  # milliseconds
            ts /= 1000.0
        try:
            return datetime.fromtimestamp(ts, tz=timezone.utc)
        except (OverflowError, OSError, ValueError):
            return None
    text = str(value).strip()
    if not text:
        return None
    if re.fullmatch(r"\d{10,13}", text):
        return parse_dt(int(text))
    try:
        iso = text.replace("Z", "+00:00")
        dt = datetime.fromisoformat(iso)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc)
    except ValueError:
        pass
    try:
        d = date.fromisoformat(text[:10])
        return datetime(d.year, d.month, d.day, tzinfo=timezone.utc)
    except ValueError:
        return None


def iso_or_none(value: Any) -> str | None:
    dt = parse_dt(value)
    return dt.isoformat() if dt else None


def date_or_none(value: Any) -> str | None:
    dt = parse_dt(value)
    return dt.date().isoformat() if dt else None


def _fmt_money(amount: float) -> str:
    if amount >= 100 or float(amount).is_integer():
        return f"${amount:,.0f}"
    return f"${amount:,.2f}"


def to_usd(amount: float | None, currency: str, cfg: Config) -> tuple[float | None, str]:
    """Convert an amount in *currency* to an offline USD estimate."""
    if amount is None or amount <= 0:
        return None, ""
    cur = (currency or "USD").strip().upper()
    if cur in STABLE_TOKENS:
        return float(amount), ""
    if cur in _FIAT_TO_USD:
        usd = float(amount) * _FIAT_TO_USD[cur]
        note = "" if cur == "USD" else f"{cur}->USD static offline rate ({_FIAT_TO_USD[cur]:g})"
        return usd, note
    if cur == "INR":
        rate = float(cfg.paid_oss.usd_inr_rate) or 88.0
        return float(amount) / rate, f"INR->USD using offline rate {rate:g}"
    return None, f"{cur} has no offline USD rate — original currency shown; estimate not provided"


def usd_to_inr(usd: float | None, cfg: Config) -> float | None:
    if usd is None or usd <= 0:
        return None
    return round(float(usd) * float(cfg.paid_oss.usd_inr_rate), 2)


def inr_note(usd: float | None, cfg: Config) -> str:
    inr = usd_to_inr(usd, cfg)
    if inr is None:
        return ""
    return (
        f"≈ ₹{inr:,.0f} INR est. "
        f"(offline rate {float(cfg.paid_oss.usd_inr_rate):g}, {cfg.paid_oss.fx_rate_date})"
    )


def with_inr(text: str, usd: float | None, cfg: Config) -> str:
    text = (text or "").strip()
    if not text or usd is None or usd <= 0 or "INR" in text:
        return text
    return f"{text} · {inr_note(usd, cfg)}"


def money_label(amount: float | None, currency: str) -> str:
    if amount is None:
        return currency or ""
    cur = (currency or "USD").upper()
    if cur == "USD":
        return _fmt_money(amount)
    # Never put a dollar sign in front of a non-USD currency (e.g. "100 EUR",
    # "25,000 USDC"): the original currency must stay unambiguous.
    num = f"{amount:,.0f}" if amount >= 100 or float(amount).is_integer() else f"{amount:,.2f}"
    return f"{num} {cur}"


def format_pay_line(
    amount: float | None,
    currency: str,
    cfg: Config,
    *,
    basis: str = "fixed",
    label: str = "",
) -> str:
    """Human pay line with original currency, USD estimate and INR estimate."""
    cur = (currency or "USD").strip().upper() or "USD"
    parts: list[str] = []
    if amount is not None and amount > 0:
        orig = money_label(amount, cur)
        if basis == "pool":
            parts.append(f"{orig} prize pool")
        elif basis == "max":
            parts.append(f"Up to {orig}")
        elif basis == "range":
            parts.append(f"{orig} (range/max)")
        elif basis == "points":
            parts.append(f"{orig} in points/rewards")
        else:
            parts.append(orig)
    if label and label not in parts:
        parts.append(label)
    if parts:
        base = " · ".join(parts)
    else:
        base = "Reward not stated — verify on platform"
    usd, note = to_usd(amount, cur, cfg)
    if usd and usd > 0:
        # Stablecoins and USD are already dollar-denominated: don't repeat a USD estimate.
        if cur not in (STABLE_TOKENS | {"USD"}):
            base += f" (≈ {_fmt_money(usd)} USD est.)"
        base = with_inr(base, usd, cfg)
    elif note:
        base += f" · {note}"
    return base


# --------------------------------------------------------------------------- #
# Effort / skill / portfolio estimates
# --------------------------------------------------------------------------- #
def effort_from_timeframe(start: Any, end: Any) -> str | None:
    s, e = parse_dt(start), parse_dt(end)
    if not s or not e or e <= s:
        return None
    days = (e - s).total_seconds() / 86400.0
    if days <= 1:
        return "day"
    if days <= 3:
        return "days"
    if days <= 10:
        return "week"
    return "multi_week"


def estimate_effort(
    text: str,
    *,
    default: str = "short",
    start: Any = None,
    end: Any = None,
) -> tuple[str, bool]:
    """Infer an effort bucket from free text or a stated timeframe.

    Returns ``(bucket, estimated)``. ``estimated`` is always True here because
    the bucket is inferred, not stated by the platform.
    """
    bucket = effort_from_timeframe(start, end)
    if bucket:
        return bucket, True
    low = (text or "").lower()
    rules: tuple[tuple[str, str], ...] = (
        (
            "multi_week",
            r"multi[\s-]?week|several weeks?|month|long[\s-]?term|comprehensive|full program|ongoing|"
            r"\b(?:[4-9]|\d{2,})[\s-]?weeks?\b|\b12\s+weeks?\b",
        ),
        ("week", r"\b(?:one|1|a)\s+week\b|\bweek(?:s|ly)?\b|7 days"),
        ("days", r"\b(?:a few|couple|2|3|4|5)\s+days?\b|\bdays\b|\b48\s*h"),
        ("day", r"\b(?:one|1|a)\s+day\b|\b24\s*h|\b8\s*h(?:ours?)?\b"),
        ("short", r"\b(?:few|couple|2|3|4)\s+hours?\b|\bhours?\b|afternoon|evening"),
        ("microtask", r"micro[\s-]?task|typo|one[\s-]?line|small\s+(?:fix|bug|change)|good\s+first\s+issue|quick\s+fix|easy"),
    )
    for name, pattern in rules:
        if re.search(pattern, low, re.IGNORECASE):
            return name, True
    return (default if default in EFFORT_ORDER else "short"), True


def effort_label(effort: str, estimated: bool = True) -> str:
    base = EFFORT_LABELS.get(effort or "short", "Effort not stated")
    return f"{base} (estimated)" if estimated else base


def estimate_skill_level(
    text: str,
    *,
    category: str = "",
    default: str = "intermediate",
) -> tuple[str, str]:
    """Return (beginner|intermediate|advanced, short reason)."""
    low = (text or "").lower()
    if re.search(
        r"beginner|good\s+first\s+issue|no\s+experience|entry[\s-]?level|"
        r"first[\s-]?time|easy\s+(?:task|issue|bounty)|students?\s+welcome",
        low,
    ):
        return "beginner", "beginner-friendly wording/labels"
    if category == "audit_contests" or re.search(
        r"smart\s+contract|solidity|vyper|evm|bytecode|exploit|vulnerabilit|"
        r"security\s+research|pentest|fuzzing|zero[\s-]?knowledge|\bzk\b|"
        r"cryptograph|kernel|compiler|protocol|audit\s+contest|high[\s-]?severity",
        low,
    ):
        return "advanced", "security/protocol-level wording"
    if re.search(r"\b(?:advanced|expert|deep|complex|senior)\b", low):
        return "advanced", "advanced wording"
    return (default if default in SKILL_LEVEL_LABELS else "intermediate"), "default estimate"


def estimate_portfolio_value(category: str, skill_level: str, usd: float | None) -> str:
    if category in {"audit_contests", "security_bounties"}:
        return "high"
    if skill_level == "advanced" or (usd and usd >= 1000):
        return "high"
    if skill_level == "beginner" and (usd is None or usd < 100):
        return "low"
    return "medium"


def clarity_from_text(text: str) -> str:
    clean = re.sub(r"<[^>]+>", " ", text or "")
    words = len(clean.split())
    if words >= 80:
        return "detailed"
    if words >= 20:
        return "brief"
    return "minimal"


def scam_signals_for(text: str, url: str = "") -> list[str]:
    blob = f"{text or ''} {url or ''}"
    signals: list[str] = []
    if SPAM_RE.search(blob):
        signals.append("Spam/scam wording matched (captcha/bypass/casino/hack terms)")
    if SCAM_RE.search(blob):
        signals.append("Unsafe payment/fee or wallet-secret wording matched")
    return signals


# --------------------------------------------------------------------------- #
# Eligibility
# --------------------------------------------------------------------------- #
def region_mismatch(region: Any) -> str | None:
    """Return a mismatch note when a listing explicitly targets a non-India region."""
    if region is None:
        return None
    if isinstance(region, (list, tuple)):
        vals = [str(r).strip() for r in region if str(r).strip()]
        if not vals:
            return None
        if any(v.lower() in _ALLOWED_REGIONS for v in vals):
            return None
        region = ", ".join(vals)
    text = str(region).strip()
    if not text or text.lower() in _ALLOWED_REGIONS:
        return None
    if "india" in text.lower():
        return None
    if len(text) > 60:
        return None
    return f"Regional eligibility: {text} (outside India)"


def eligibility_mismatch(text: str, *, region: Any = None) -> str | None:
    """Conservative check for explicit country/region restrictions.

    Ambiguous wording is kept with a caveat; only explicit non-India
    restrictions return a mismatch reason.
    """
    rm = region_mismatch(region)
    if rm:
        return rm
    body = (text or "")
    for rx in (_RESTRICT_ONLY_RE, _RESTRICT_OPEN_RE, _RESTRICT_MUST_RE):
        m = rx.search(body)
        if m:
            return f"Explicit region restriction: “{m.group(0).strip()[:80]}”"
    return None


def india_payout_caveat(category: str) -> str:
    if category == "open_source_bounties":
        return "Check payout availability to India before starting — platforms may require KYC or specific payout rails."
    if category == "security_bounties":
        return (
            "India payout/eligibility depends on the program — verify KYC, tax and payment methods "
            "before reporting."
        )
    if category == "audit_contests":
        return (
            "Payout in stablecoin/crypto — payouts to India are not guaranteed; verify KYC, "
            "platform availability and Indian crypto tax/TDS rules."
        )
    if category == "web3_tasks":
        return (
            "Payout in crypto/stablecoin or platform wallet — verify India payout/KYC availability "
            "and crypto tax rules; USD/INR values are offline estimates."
        )
    if category == "legacy_algora":
        return "Legacy Algora import — verify reward, funding and India payout directly before any work."
    return "Confirm India eligibility and payout before investing time."


# --------------------------------------------------------------------------- #
# Dedupe / merge
# --------------------------------------------------------------------------- #
_GH_ISSUE_RE = re.compile(
    r"github\.com/([^/?#]+)/([^/?#]+)/(?:issues|pull)/(\d+)", re.IGNORECASE
)


def make_dedupe_key(url: str, title: str = "", org: str = "") -> str:
    url = (url or "").strip()
    if url:
        m = _GH_ISSUE_RE.search(url)
        if m:
            return f"github:{m.group(1).lower()}/{m.group(2).lower()}#{m.group(3)}"
        try:
            p = urlparse(url if "://" in url else "https://" + url)
        except ValueError:
            p = None
        if p and p.netloc:
            host = p.netloc.lower()
            if host.startswith("www."):
                host = host[4:]
            path = re.sub(r"/+$", "", p.path or "").lower()
            return f"url:{host}{path}"
    norm_title = re.sub(r"[^a-z0-9]+", "-", (title or "").lower()).strip("-")
    norm_org = re.sub(r"[^a-z0-9]+", "-", (org or "").lower()).strip("-")
    return f"text:{norm_org}:{norm_title}" if (norm_title or norm_org) else ""


_TRUST_PRIORITY = {"curated": 0, "verified_platform": 1, "community": 2, "unverified": 3}


def _uniq(values: list[Any]) -> list[Any]:
    out: list[Any] = []
    for v in values:
        if v in (None, ""):
            continue
        if v not in out:
            out.append(v)
    return out


def merge_duplicate_opportunities(opps: list[Any]) -> list[Any]:
    """Merge entries that point at the same repo issue / URL across sources.

    The best-trust record keeps the card/ID; other sources are attached in
    ``sources``/``source_urls``/``reward_summaries`` so one card shows them all.
    """
    groups: dict[str, list[Any]] = {}
    order: list[str] = []
    for idx, opp in enumerate(opps):
        key = getattr(opp, "dedupe_key", "") or make_dedupe_key(
            getattr(opp, "url", ""), getattr(opp, "title", ""), getattr(opp, "org", "")
        )
        if not key:
            key = f"id:{getattr(opp, 'source', '')}:{getattr(opp, 'id', idx)}"
        if key not in groups:
            groups[key] = []
            order.append(key)
        groups[key].append(opp)

    merged: list[Any] = []
    for key in order:
        group = groups[key]
        if len(group) == 1:
            only = group[0]
            only.dedupe_key = key
            if not only.sources:
                only.sources = [only.source]
            if not only.source_urls and only.url:
                only.source_urls = [only.url]
            merged.append(only)
            continue

        def _prio(item: Any) -> tuple[int, int]:
            if getattr(item, "source_category", "") == "curated" or getattr(item, "source", "") == "curated":
                cat_rank = 0
            else:
                cat_rank = _TRUST_PRIORITY.get(getattr(item, "trust_level", ""), 3)
            return (cat_rank, 0 if getattr(item, "live", False) else 1)

        group_sorted = sorted(group, key=_prio)
        primary = group_sorted[0]
        others = group_sorted[1:]
        primary.dedupe_key = key
        primary.sources = _uniq(
            list(getattr(primary, "sources", []) or [primary.source])
            + [s for o in others for s in ([o.source] + list(getattr(o, "sources", []) or []))]
        )
        primary.source_urls = _uniq(
            list(getattr(primary, "source_urls", []) or [primary.url])
            + [u for o in others for u in ([o.url, o.apply_url] + list(getattr(o, "source_urls", []) or []))]
        )
        primary.reward_summaries = _uniq(
            list(getattr(primary, "reward_summaries", []) or [primary.pay_text])
            + [p for o in others for p in ([o.pay_text] + list(getattr(o, "reward_summaries", []) or []))]
        )
        primary.caveats = _uniq(list(primary.caveats) + [c for o in others for c in o.caveats])
        primary.trust_notes = _uniq(list(primary.trust_notes) + [c for o in others for c in o.trust_notes])
        primary.scam_signals = _uniq(list(primary.scam_signals) + [c for o in others for c in o.scam_signals])
        primary.requirements = _uniq(list(primary.requirements) + [r for o in others for r in o.requirements])
        primary.skills = _uniq(list(primary.skills) + [s for o in others for s in o.skills])
        # If any merged listing publishes a real competitor count, keep that
        # count instead of letting an unknown-source proxy (submissions/findings)
        # overwrite it during the merge. Capture the flags before mutating the
        # primary record, which may itself be the proxy record.
        known_flags = [bool(getattr(o, "competition_known", True)) for o in group]
        primary.competition = max([int(primary.competition or 0)] + [int(o.competition or 0) for o in others])
        primary.competition_known = any(known_flags)
        known_group = [o for o, known in zip(group, known_flags) if known]
        if known_group:
            primary.competition = max(int(o.competition or 0) for o in known_group)
            # Drop the unknown-competition ranking caveat from the merged row:
            # a verified solver count now exists, so it would contradict it.
            primary.caveats = [
                c for c in primary.caveats
                if not ("estimated" in c and "competitors" in c)
                and not c.startswith("Competition count not published")
                and not c.startswith("Applicant/competitor count not published")
            ]
            known_texts = _uniq([o.competition_text for o in known_group if o.competition_text])
            if known_texts:
                primary.competition_text = known_texts[0]
        primary.linked_prs = max([int(primary.linked_prs or 0)] + [int(o.linked_prs or 0) for o in others])
        primary.claim_count = max([int(primary.claim_count or 0)] + [int(o.claim_count or 0) for o in others])
        text_group = known_group if known_group else [primary] + list(others)
        comp_texts = _uniq([o.competition_text for o in text_group if o.competition_text])
        primary.competition_text = "; ".join(str(x) for x in comp_texts)
        # Keep the highest stated reward estimate across duplicate listings.
        best = primary
        best_usd = float(primary.pay_usd_est or 0)
        for o in others:
            if float(o.pay_usd_est or 0) > best_usd:
                best = o
                best_usd = float(o.pay_usd_est or 0)
        if best is not primary and best_usd > 0:
            primary.pay_usd_est = best.pay_usd_est
            primary.pay_original = best.pay_original
            primary.pay_currency = best.pay_currency
            primary.pay_original_text = best.pay_original_text
            primary.pay_basis = best.pay_basis
            primary.pay_kind = best.pay_kind
            primary.pay_kind_label = best.pay_kind_label
            primary.pay_text = _uniq([primary.pay_text, best.pay_text])[0]
        if not primary.first_seen:
            seen = [o.first_seen for o in group if o.first_seen]
            primary.first_seen = min(seen) if seen else None
        if not primary.updated_at:
            upd = [o.updated_at for o in group if o.updated_at]
            primary.updated_at = max(upd) if upd else None
        primary.source_meta = dict(primary.source_meta or {})
        primary.source_meta["merged_sources"] = [
            s for s in primary.sources if s != primary.source
        ]
        merged.append(primary)
    return merged


# --------------------------------------------------------------------------- #
# Proposal draft (never auto-posted; the user copies/edits it themselves)
# --------------------------------------------------------------------------- #
def build_proposal_draft(item: dict[str, Any]) -> str:
    title = str(item.get("title") or "this task").strip()
    org = str(item.get("org") or "the maintainers").strip()
    matched = [str(s) for s in (item.get("skills") or item.get("breakdown", {}).get("matched_skills") or [])][:4]
    effort = EFFORT_LABELS.get(str(item.get("effort") or "short"), "a few hours")
    est = " (estimated)" if item.get("effort_estimated", True) else ""
    skills_line = ", ".join(matched) if matched else "the stack used in this repo"
    problem = str(item.get("title") or "the issue").strip()
    return (
        f"Hi {org} team, I'd like to work on “{problem}”.\n"
        f"Problem understanding: I understand this as delivering the requested change/fix with tests and a clear PR, "
        f"using my experience in {skills_line}.\n"
        f"Proposed approach: reproduce/inspect the current behaviour, make a focused change, keep it scoped to the "
        f"issue, and document any trade-offs in the PR.\n"
        f"Test plan: add or update automated tests for the changed path, run the existing test suite/linters, "
        f"and verify edge cases before opening the PR.\n"
        f"Time estimate: {effort}{est} for a first complete draft.\n"
        f"Verification questions: Is the reward still funded/escrowed and open? Which branch or acceptance tests "
        f"should I target? Are there payout/KYC constraints for contributors in India?\n"
        f"— Send manually after reviewing the platform terms; this is only a draft. ({title})"
    )
