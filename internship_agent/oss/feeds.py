"""Live paid-project feeds (public, keyless) + optional local Algora import.

Sources:
  * Opire (existing public rewards endpoint, unpaginated; returns all open tasks)
  * Superteam Earn listings + optional detail enrichment
  * Cantina bug bounties / audit contests
  * Code4rena audits
  * Sherlock audit contests
  * Bugcrowd public bug bounty engagements
  * Immunefi bug bounty directory (embedded Next.js payload)
  * Legacy Algora records imported locally from data/algora/*.json|csv
"""
from __future__ import annotations

import csv
import hashlib
import html as html_lib
import json
import logging
import os
import re
from datetime import date, datetime
from pathlib import Path
from typing import Any

from ..config import Config
from ..http import fetch_json, fetch_text
from ..models import OssOpportunity
from ..taxonomy import find_skill_names
from ..textutil import utc_now
from .enrich import (
    SPAM_RE,
    clarity_from_text,
    date_or_none,
    eligibility_mismatch,
    estimate_effort,
    estimate_portfolio_value,
    estimate_skill_level,
    format_pay_line,
    india_payout_caveat,
    inr_note,
    iso_or_none,
    make_dedupe_key,
    parse_dt,
    scam_signals_for,
    to_usd,
    with_inr,
)

log = logging.getLogger(__name__)

OPIRE_REWARDS_URL = "https://app.opire.dev/api/backend/rewards"
SUPERTEAM_LISTINGS_URL = "https://earn.superteam.fun/api/listings?limit={limit}"
SUPERTEAM_DETAIL_URL = "https://superteam.fun/earn/listing/{slug}"
CANTINA_URL = (
    "https://api.cantina.xyz/api/v0/opportunities"
    "?limit={limit}&kind=public_bounty,public_contest&status=live"
)
CODE4RENA_URL = "https://code4rena.com/api/v1/audits?perPage=100&page={page}"
SHERLOCK_URL = "https://audits.sherlock.xyz/api/contests?page={page}"
SHERLOCK_RUNNING_URL = "https://audits.sherlock.xyz/api/contests?status=RUNNING&page=1"

# Superteam tags winner-share contests / prize pools as ordinary "bounty"
# listings; detect pool/winner wording in the listing text.
_SUPERTEAM_PRIZE_RE = re.compile(
    r"\bprize\s+pool\b|\bwinners?\b|\brevenue\s+share\b|\bup\s+to\s+\$",
    re.IGNORECASE,
)
BUGCROWD_URL = (
    "https://bugcrowd.com/engagement_listings.json"
    "?category=bug_bounty&page={page}&sort_by=promoted&sort_direction=desc"
)
IMMUNEFI_URL = "https://immunefi.com/bug-bounty/"

# Backwards-compatible alias (tests import this regex indirectly via behaviour).
_SPAM_RE = SPAM_RE


def _new_hidden() -> dict[str, int]:
    return {}


def _bump(hidden: dict[str, int], key: str, n: int = 1) -> None:
    hidden[key] = hidden.get(key, 0) + n


def _clean(text: Any, limit: int = 4000) -> str:
    raw = str(text or "")
    raw = re.sub(r"<[^>]+>", " ", raw)
    raw = html_lib.unescape(raw)
    raw = re.sub(r"\s+", " ", raw).strip()
    return raw[:limit]


def _as_float(value: Any) -> float | None:
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return float(value)
    text = str(value).replace(",", "").strip()
    m = re.search(r"-?\d+(?:\.\d+)?", text)
    if not m:
        return None
    try:
        return float(m.group(0))
    except ValueError:
        return None


def _parse_amount(text: Any) -> tuple[float | None, str]:
    raw = str(text or "")
    m = re.search(r"(?:\$|USD\s*)([\d,]+(?:\.\d+)?)", raw, re.IGNORECASE)
    if m:
        try:
            return float(m.group(1).replace(",", "")), "USD"
        except ValueError:
            return None, ""
    m = re.search(r"([\d,]+(?:\.\d+)?)\s*(USD|USDC|USDT|DAI|EUR|GBP|INR)\b", raw, re.IGNORECASE)
    if m:
        try:
            return float(m.group(1).replace(",", "")), m.group(2).upper()
        except ValueError:
            return None, ""
    return None, ""


def _skills_from(text: str, extra: list[str] | None = None) -> list[str]:
    out: list[str] = []
    for item in extra or []:
        name = str(item or "").strip()
        if name and name not in out:
            out.append(name)
    for name in find_skill_names(text or ""):
        if name not in out:
            out.append(name)
    return out[:10]


def _days_since(dt: datetime | None, now: datetime) -> int | None:
    if dt is None:
        return None
    return max(0, int((now - dt).days))


# --------------------------------------------------------------------------- #
# Opire (existing public feed, kept API-compatible)
# --------------------------------------------------------------------------- #
def _as_usd(price: Any) -> float | None:
    if not isinstance(price, dict):
        return None
    try:
        value = float(price.get("value"))
    except (TypeError, ValueError):
        return None
    if value <= 0:
        return None
    unit = str(price.get("unit") or "").upper()
    if "CENT" in unit:
        return value / 100.0
    return value


def _fmt_money(amount: float) -> str:
    if amount >= 100 or float(amount).is_integer():
        return f"${amount:,.0f}" if amount >= 100 else f"${amount:g}"
    return f"${amount:,.2f}"


def parse_opire_rewards(
    payload: Any,
    now: datetime | None = None,
    cfg: Config | None = None,
) -> list[OssOpportunity]:
    """Convert the Opire rewards JSON response into OssOpportunity objects."""
    now = now or utc_now()
    if isinstance(payload, dict):
        payload = payload.get("data") or payload.get("rewards") or []
    if not isinstance(payload, list):
        return []
    out: list[OssOpportunity] = []
    seen: set[str] = set()
    for item in payload:
        if not isinstance(item, dict):
            continue
        rid = str(item.get("id") or "").strip()
        title = re.sub(r"\s+", " ", str(item.get("title") or "")).strip()
        url = str(item.get("url") or "").strip()
        if not (rid and title and url.startswith("https://github.com/")):
            continue
        if _SPAM_RE.search(title) or _SPAM_RE.search(url):
            log.info("Skipping questionable paid task %s: %s", rid, title[:80])
            continue
        amount = _as_usd(item.get("pendingPrice"))
        if amount is None:
            continue
        if rid in seen:
            continue
        seen.add(rid)
        project = item.get("project") if isinstance(item.get("project"), dict) else {}
        org = item.get("organization") if isinstance(item.get("organization"), dict) else {}
        repo_name = str(project.get("name") or "").strip()
        org_name = str(org.get("name") or "").strip()
        langs = [
            str(x).strip()
            for x in (item.get("programmingLanguages") or [])
            if str(x).strip()
        ]
        skills: list[str] = []
        for lang in langs:
            low = lang.lower()
            if low == "typescript":
                skills.append("TypeScript")
            elif low == "javascript":
                skills.append("JavaScript")
            elif low == "python":
                skills.append("Python")
            else:
                skills.append(lang)
        for sk in _skills_from(f"{title} {repo_name}"):
            if sk not in skills:
                skills.append(sk)
        def _ids(key: str) -> tuple[bool, list[str]]:
            raw = item.get(key)
            if not isinstance(raw, list):
                return False, []
            ids: list[str] = []
            for entry in raw:
                if isinstance(entry, dict):
                    val = str(entry.get("id") or "").strip()
                else:
                    val = str(entry or "").strip()
                if val and val not in ids:
                    ids.append(val)
            return True, ids

        has_tries, try_ids = _ids("tryingUsers")
        has_claimers, claimer_ids = _ids("claimerUsers")
        tries = len(item.get("tryingUsers") or []) if isinstance(item.get("tryingUsers"), list) else 0
        claimers = len(item.get("claimerUsers") or []) if isinstance(item.get("claimerUsers"), list) else 0
        lists_published = has_tries or has_claimers
        if lists_published:
            distinct = list(dict.fromkeys(try_ids + claimer_ids))
            competition = len(distinct) if distinct else max(tries, claimers)
            competition_known = True
        else:
            competition = 0
            competition_known = False
        is_demo = title.lower().startswith("example:")
        requirements = [
            "Confirm the GitHub issue is still open and the reward is funded before starting",
            "Check Opire payout availability for India before doing the work",
            "Reward is paid when the creator accepts your solution — scope the issue first",
        ]
        if competition:
            requirements.append(f"{competition} solver(s) already claiming/trying this issue")
        caveats: list[str] = [india_payout_caveat("open_source_bounties")]
        if is_demo:
            requirements.append("Title starts with 'Example:' — confirm this is a real funded task, not a demo")
            caveats.append("Demo/example reward — verify this is a real funded task before working")
        text = f"{title} {repo_name} {' '.join(skills)}"
        effort, _ = estimate_effort(text, default="short")
        skill_level, skill_reason = estimate_skill_level(text, category="open_source_bounties")
        created = parse_dt(item.get("createdAt"))
        updated = parse_dt(item.get("updatedAt"))
        pay_text = f"{_fmt_money(amount)} USD bounty (paid when the solution is accepted)"
        if cfg is not None:
            pay_text = with_inr(pay_text, amount, cfg)
        out.append(
            OssOpportunity(
                id=f"opire:{rid}",
                kind="bounty",
                title=title,
                org=org_name or repo_name or "Opire",
                url=url,
                apply_url=url,
                description=(
                    f"Opire cash bounty on a GitHub issue in {org_name}/{repo_name or 'repository'}. "
                    + (f"Issue: {title}. " if title else "")
                    + ("Languages: " + ", ".join(skills) + "." if skills else "")
                ).strip(),
                pay_text=pay_text,
                pay_kind="bounty",
                pay_usd_est=amount,
                pace="microtask",
                intensity="flexible",
                weekly_hours="Flexible; microtask typically days",
                remote=True,
                india_eligible="check",
                student_ok=True,
                experience_required=False,
                availability="open",
                deadline=None,
                deadline_text="Open now — verify issue is still open and funded",
                timeline="Microtask: claim issue, submit PR, get paid when accepted",
                skills=skills,
                learning=[],
                domains=[],
                requirements=requirements,
                source="opire",
                verified_on=now.date().isoformat(),
                live=True,
                competition=competition,
                competition_known=competition_known,
                source_category="open_source_bounties",
                sources=["opire"],
                source_urls=[url],
                reward_summaries=[pay_text],
                pay_currency="USD",
                pay_original=amount,
                pay_original_text=_fmt_money(amount),
                pay_basis="fixed",
                pay_kind_label="Cash bounty",
                effort=effort,
                effort_estimated=True,
                skill_level=skill_level,
                portfolio_value=estimate_portfolio_value("open_source_bounties", skill_level, amount),
                trust_level="verified_platform",
                funding_proof="Opire rewards board (platform-managed pending reward — verify escrow before starting)",
                repo_activity="unknown — verify repository activity",
                clarity=clarity_from_text(title) if len(title) > 60 else "brief",
                trust_notes=[f"Skill level estimated: {skill_reason}"],
                updated_at=updated.isoformat() if updated else None,
                published_at=created.isoformat() if created else None,
                source_status="open",
                competition_text=(
                    f"{competition} solver(s) trying/claiming"
                    if lists_published and competition
                    else (
                        "No solvers/claimers shown yet"
                        if lists_published
                        else "Solver count not published on Opire board"
                    )
                ),
                linked_prs=0,
                claim_count=claimers,
                caveats=caveats,
                dedupe_key=make_dedupe_key(url, title, org_name or repo_name),
                source_meta={
                    "platform": "Opire",
                    "trying": tries,
                    "claimers": claimers,
                    "distinct_solvers": competition if lists_published else None,
                    "competition_published": lists_published,
                    "demo": is_demo,
                    "unit": (item.get("pendingPrice") or {}).get("unit")
                    if isinstance(item.get("pendingPrice"), dict) else None,
                },
            )
        )
    return out


def fetch_opire_bounties(cfg: Config, now: datetime | None = None) -> list[OssOpportunity]:
    # Verified 2026-12: this endpoint is unpaginated and returns every open task
    # (page/offset/limit query params do not change the payload).
    payload = fetch_json(OPIRE_REWARDS_URL, timeout=float(cfg.paid_oss.timeout_seconds))
    return parse_opire_rewards(payload, now=now or utc_now(), cfg=cfg)


# --------------------------------------------------------------------------- #
# Caches
# --------------------------------------------------------------------------- #
def load_live_cache(cfg: Config) -> list[dict[str, Any]]:
    """Legacy Opire cache (data/oss_live.json) — kept for compatibility."""
    path = Path(cfg.oss_live_path)
    if not path.exists():
        return []
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return []
    if isinstance(data, dict):
        items = data.get("items") or []
        return items if isinstance(items, list) else []
    return data if isinstance(data, list) else []


def save_live_cache(cfg: Config, items: list[OssOpportunity], now: datetime | None = None) -> None:
    now = now or utc_now()
    path = Path(cfg.oss_live_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "fetched_at": now.isoformat(),
        "source": OPIRE_REWARDS_URL,
        "items": [o.to_dict() for o in items],
    }
    path.write_text(json.dumps(payload, indent=1, ensure_ascii=False), encoding="utf-8")


def _read_source_cache(cfg: Config) -> dict[str, Any]:
    path = Path(cfg.paid_projects_cache_path)
    if not path.exists():
        return {"sources": {}}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {"sources": {}}
    if not isinstance(data, dict):
        return {"sources": {}}
    sources = data.get("sources")
    if not isinstance(sources, dict):
        # Support flat {source: {...}} format.
        sources = {k: v for k, v in data.items() if isinstance(v, dict) and "items" in v}
    return {"sources": sources}


def load_source_cache(cfg: Config, source: str) -> list[dict[str, Any]]:
    data = _read_source_cache(cfg)
    entry = (data.get("sources") or {}).get(source)
    if isinstance(entry, dict):
        items = entry.get("items") or []
        return items if isinstance(items, list) else []
    if isinstance(entry, list):
        return entry
    return []


def save_source_cache(
    cfg: Config, source: str, items: list[OssOpportunity], now: datetime | None = None
) -> None:
    now = now or utc_now()
    data = _read_source_cache(cfg)
    data.setdefault("sources", {})[source] = {
        "fetched_at": now.isoformat(),
        "source": source,
        "items": [o.to_dict() for o in items],
    }
    path = Path(cfg.paid_projects_cache_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=1, ensure_ascii=False), encoding="utf-8")


# --------------------------------------------------------------------------- #
# Superteam Earn
# --------------------------------------------------------------------------- #
def extract_superteam_detail(html_text: str) -> dict[str, Any]:
    """Extract the Next.js listing object embedded in a Superteam detail page."""
    for m in re.finditer(r"<script[^>]*>(.*?)</script>", html_text or "", re.S):
        raw = m.group(1).strip()
        if not raw.startswith("{") or '"pageProps"' not in raw or '"listing"' not in raw:
            continue
        try:
            data = json.loads(raw)
        except (json.JSONDecodeError, TypeError):
            continue
        try:
            listing = data["props"]["pageProps"]["listing"]
        except (KeyError, TypeError):
            continue
        if isinstance(listing, dict):
            return listing
    return {}


def _superteam_eligibility_text(detail: dict[str, Any], item: dict[str, Any]) -> str:
    parts: list[str] = []
    for key in ("eligibility", "requirements"):
        val = detail.get(key) if detail else item.get(key)
        if isinstance(val, list):
            for entry in val:
                if isinstance(entry, dict):
                    parts.append(" ".join(str(v) for v in entry.values() if isinstance(v, (str, int, float))))
                else:
                    parts.append(str(entry))
        elif val:
            parts.append(str(val))
    return " ".join(parts)


def _superteam_skill_names(detail: dict[str, Any]) -> list[str]:
    out: list[str] = []
    skills = detail.get("skills") if isinstance(detail, dict) else None
    if isinstance(skills, list):
        for entry in skills:
            if isinstance(entry, dict):
                for key in ("skills", "subskills"):
                    val = entry.get(key)
                    if isinstance(val, list):
                        for x in val:
                            if str(x).strip() and str(x).strip() not in out:
                                out.append(str(x).strip())
                    elif val and str(val).strip() not in out:
                        out.append(str(val).strip())
            elif str(entry).strip() and str(entry).strip() not in out:
                out.append(str(entry).strip())
    return out


def parse_superteam_listings(
    listings: Any,
    cfg: Config,
    now: datetime | None = None,
    *,
    details: dict[str, dict[str, Any]] | None = None,
) -> tuple[list[OssOpportunity], dict[str, int]]:
    now = now or utc_now()
    if isinstance(listings, dict):
        listings = listings.get("data") or listings.get("listings") or []
    if not isinstance(listings, list):
        return [], {}
    details = details or {}
    out: list[OssOpportunity] = []
    hidden: dict[str, int] = {}
    for item in listings:
        if not isinstance(item, dict):
            continue
        status = str(item.get("status") or "OPEN").upper()
        if status not in {"OPEN", "LIVE", "ACTIVE"}:
            _bump(hidden, "closed")
            continue
        lid = str(item.get("id") or "").strip()
        slug = str(item.get("slug") or "").strip()
        title = _clean(item.get("title"), 240)
        if not title or not (lid or slug):
            _bump(hidden, "junk")
            continue
        detail = details.get(lid) or details.get(slug) or {}
        desc = _clean(detail.get("description") or item.get("description"), 3000)
        type_l = str(item.get("type") or "bounty").strip().lower()
        region = detail.get("region") or item.get("region") or ""
        elig_text = _superteam_eligibility_text(detail, item)
        blob = f"{title} {desc} {elig_text}"
        if scam_signals_for(blob):
            _bump(hidden, "scam")
            continue
        mismatch = eligibility_mismatch(blob, region=region)
        if mismatch:
            _bump(hidden, "eligibility")
            continue
        deadline = date_or_none(item.get("deadline") or detail.get("deadline"))
        if deadline:
            try:
                if date.fromisoformat(deadline) < now.date():
                    _bump(hidden, "expired")
                    continue
            except ValueError:
                deadline = None

        token = str(item.get("token") or detail.get("token") or "USDC").strip().upper() or "USDC"
        comp = str(item.get("compensationType") or detail.get("compensationType") or "fixed").strip().lower()
        amount = _as_float(item.get("rewardAmount"))
        if not amount:
            amount = _as_float(detail.get("rewardAmount"))
        min_ask = _as_float(item.get("minRewardAsk") or detail.get("minRewardAsk"))
        max_ask = _as_float(item.get("maxRewardAsk") or detail.get("maxRewardAsk"))
        basis = "fixed"
        amount_use = amount or 0.0
        if comp in {"range", "variable", "reward"} or (min_ask and max_ask and max_ask > amount_use):
            basis = "range"
            amount_use = max([x for x in (amount_use, max_ask or 0.0, min_ask or 0.0)] or [0.0])
        usd, usd_note = to_usd(amount_use if amount_use > 0 else None, token, cfg)
        # Superteam "bounty" listings are often winner-share contests/prize pools
        # rather than a fixed payout; detect that from the listing text so they
        # are not mislabelled as guaranteed cash bounties.
        prize_like = type_l == "bounty" and bool(
            _SUPERTEAM_PRIZE_RE.search(f"{title} {desc}")
        )
        if type_l == "grant":
            kind, pay_kind, detail_label = "sponsored_project", "select", "Grant"
        elif type_l in {"project", "bounty_project"}:
            kind, pay_kind, detail_label = "sponsored_project", "select", "Paid project"
        elif type_l == "hackathon":
            kind, pay_kind, detail_label = "hackathon", "prize", "Prize"
        elif prize_like:
            kind, pay_kind, detail_label = "bounty", "prize", "Prize (winners selected)"
            basis = "pool"
        else:
            kind, pay_kind, detail_label = "bounty", "bounty", "Cash bounty"
        pay_text = format_pay_line(
            amount_use if amount_use > 0 else None, token, cfg, basis=basis, label=detail_label
        )
        if usd_note and usd:
            pay_text = f"{pay_text} · {usd_note}"
        sponsor = item.get("sponsor") if isinstance(item.get("sponsor"), dict) else {}
        sponsor_name = _clean(sponsor.get("name") or detail.get("sponsor", {}).get("name") if isinstance(detail.get("sponsor"), dict) else sponsor.get("name"), 120)
        sponsor_verified = bool(sponsor.get("isVerified"))
        url = f"https://superteam.fun/earn/listing/{slug}" if slug else str(item.get("url") or "https://earn.superteam.fun/")
        sub_count = 0
        counts = item.get("_count")
        if isinstance(counts, dict):
            try:
                sub_count = int(counts.get("Submission") or counts.get("submissions") or 0)
            except (TypeError, ValueError):
                sub_count = 0
        default_effort = "days" if type_l in {"project", "grant"} else "short"
        effort, _ = estimate_effort(blob, default=default_effort)
        skill_level, skill_reason = estimate_skill_level(blob, category="web3_tasks")
        skills = _skills_from(blob, _superteam_skill_names(detail))
        caveats: list[str] = [india_payout_caveat("web3_tasks")]
        if not sponsor_verified:
            caveats.append("Sponsor is not marked verified on Superteam Earn — verify before starting")
        if usd_note:
            caveats.append(usd_note)
        if prize_like:
            caveats.append(
                "Prize/pool listing shared among selected winners — not a fixed or guaranteed payout"
            )
            if re.search(r"\bup\s+to\b", title, re.IGNORECASE):
                caveats.append(
                    "Title says 'up to' a larger amount than the stated rewardAmount — verify the actual pool/funding cap"
                )
        if detail.get("isPrivate") or item.get("isPrivate"):
            caveats.append("Private/hidden listing — verify access before starting")
        if item.get("isPro"):
            caveats.append("Marked Pro on Superteam Earn — check any extra eligibility")
        if region and not mismatch:
            caveats.append(f"Region stated: {region}")
        if sub_count:
            caveats.append(
                "Submission count is entries received, not unique competing solvers — ranking uses a placeholder competition estimate"
            )
        requirements = [
            "Confirm the listing is still open and the reward is funded on Superteam Earn",
            "Check India payout/KYC eligibility and crypto tax rules before starting",
            "Read the full submission requirements and judging criteria",
        ]
        if sub_count:
            requirements.append(f"{sub_count} submission(s) already received")
        if mismatch:
            requirements.append(mismatch)
        pay_basis_text = basis
        out.append(
            OssOpportunity(
                id=f"superteam:{lid or slug}",
                kind=kind,
                title=title,
                org=sponsor_name or "Superteam Earn",
                url=url,
                apply_url=url,
                description=desc or f"{title} — {detail_label} on Superteam Earn.",
                pay_text=pay_text,
                pay_kind=pay_kind,
                pay_usd_est=usd,
                pace="microtask" if kind == "bounty" else "project",
                intensity="flexible",
                weekly_hours="Flexible",
                remote=True,
                india_eligible="check",
                student_ok=True,
                experience_required=False,
                availability="open",
                deadline=deadline,
                deadline_text=f"Closes {deadline} (UTC)" if deadline else "Open — no deadline listed",
                timeline=f"{detail_label} — submit before the deadline" if deadline else f"{detail_label} — open now",
                skills=skills,
                learning=[],
                domains=[],
                requirements=requirements,
                source="superteam",
                verified_on=now.date().isoformat(),
                live=True,
                competition=sub_count,
                competition_known=False,  # submissions received, never a unique solver count
                source_category="web3_tasks",
                sources=["superteam"],
                source_urls=[url],
                reward_summaries=[pay_text],
                pay_currency=token,
                pay_original=amount_use if amount_use > 0 else None,
                pay_original_text=f"{amount_use:,.0f} {token}" if amount_use > 0 else "",
                pay_basis=pay_basis_text,
                pay_kind_label=detail_label,
                effort=effort,
                effort_estimated=True,
                skill_level=skill_level,
                portfolio_value=estimate_portfolio_value("web3_tasks", skill_level, usd),
                trust_level="verified_platform",
                funding_proof=(
                    f"Superteam Earn listing · sponsor {sponsor_name or 'unknown'}"
                    + (" (verified)" if sponsor_verified else " (not verified)")
                ),
                repo_activity="n/a — task board listing",
                clarity=clarity_from_text(desc),
                trust_notes=[f"Skill level estimated: {skill_reason}"],
                updated_at=iso_or_none(detail.get("updatedAt") or item.get("updatedAt")),
                published_at=iso_or_none(
                    detail.get("publishedAt") or item.get("publishedAt") or item.get("createdAt")
                ),
                source_status="open",
                competition_text=(
                    f"{sub_count} submission(s) so far" if sub_count else "No submissions shown yet"
                ),
                linked_prs=0,
                claim_count=0,
                caveats=caveats,
                dedupe_key=make_dedupe_key(url, title, sponsor_name),
                source_meta={
                    "platform": "Superteam Earn",
                    "slug": slug,
                    "type": type_l,
                    "token": token,
                    "region": str(region or ""),
                    "sponsor_verified": sponsor_verified,
                    "compensation_type": comp,
                    "prize_like": prize_like,
                    "submissions": sub_count,
                },
            )
        )
    return out, hidden


def fetch_superteam(cfg: Config, now: datetime | None = None) -> tuple[list[OssOpportunity], dict[str, int]]:
    now = now or utc_now()
    timeout = float(cfg.paid_oss.timeout_seconds)
    payload = fetch_json(
        SUPERTEAM_LISTINGS_URL.format(limit=int(cfg.paid_oss.superteam_limit)), timeout=timeout
    )
    listings = payload.get("data") if isinstance(payload, dict) else payload
    if not isinstance(listings, list):
        listings = []
    details: dict[str, dict[str, Any]] = {}
    if cfg.paid_oss.superteam_detail_limit > 0:
        fetched = 0
        for item in listings:
            if fetched >= cfg.paid_oss.superteam_detail_limit:
                break
            if not isinstance(item, dict) or not item.get("slug"):
                continue
            if str(item.get("status") or "OPEN").upper() not in {"OPEN", "LIVE", "ACTIVE"}:
                continue
            fetched += 1
            slug = str(item["slug"])
            try:
                html_text = fetch_text(
                    SUPERTEAM_DETAIL_URL.format(slug=slug),
                    timeout=timeout,
                    retries=1,
                )
                detail = extract_superteam_detail(html_text)
                if detail:
                    key = str(item.get("id") or slug)
                    details[key] = detail
                    details[slug] = detail
            except Exception as exc:  # noqa: BLE001 - detail enrichment is optional
                log.info("Superteam detail fetch failed for %s: %s", slug, str(exc)[:120])
    return parse_superteam_listings(listings, cfg, now, details=details)


# --------------------------------------------------------------------------- #
# Cantina
# --------------------------------------------------------------------------- #
def _cantina_scope_text(item: dict[str, Any]) -> str:
    bits: list[str] = []
    groups = item.get("assetGroups")
    if isinstance(groups, list):
        names: list[str] = []
        for g in groups:
            if not isinstance(g, dict) or g.get("outOfScope"):
                continue
            name = _clean(g.get("name"), 120)
            if name:
                names.append(name)
            desc = _clean(g.get("description"), 500)
            if desc and len(bits) < 2:
                bits.append(desc)
        if names:
            bits.insert(0, "Scope: " + "; ".join(names[:8]))
    instructions = _clean(item.get("instructions"), 800)
    if instructions:
        bits.append(instructions)
    return " ".join(bits)


def parse_cantina_opportunities(
    payload: Any, cfg: Config, now: datetime | None = None
) -> tuple[list[OssOpportunity], dict[str, int]]:
    now = now or utc_now()
    items = payload.get("items") if isinstance(payload, dict) else payload
    if not isinstance(items, list):
        return [], {}
    out: list[OssOpportunity] = []
    hidden: dict[str, int] = {}
    for item in items:
        if not isinstance(item, dict):
            continue
        kind_raw = str(item.get("kind") or "public_bounty").strip().lower()
        if kind_raw not in {"public_bounty", "public_contest"}:
            _bump(hidden, "junk")
            continue
        status = str(item.get("status") or "").strip().lower()
        if status not in {"live", "active", "open"}:
            _bump(hidden, "closed")
            continue
        item_id = str(item.get("id") or "").strip()
        name = _clean(item.get("name"), 240)
        if not item_id or not name:
            _bump(hidden, "junk")
            continue
        timeframe = item.get("timeframe") if isinstance(item.get("timeframe"), dict) else {}
        end_dt = parse_dt(timeframe.get("end"))
        start_dt = parse_dt(timeframe.get("start"))
        if end_dt is not None and end_dt.date() < now.date():
            _bump(hidden, "expired")
            continue
        company = item.get("company") if isinstance(item.get("company"), dict) else {}
        org_name = _clean(company.get("name"), 140)
        is_contest = kind_raw == "public_contest"
        category = "audit_contests" if is_contest else "security_bounties"
        desc = _clean(item.get("description"), 1000)
        scope_text = _cantina_scope_text(item)
        blob = f"{name} {desc} {scope_text}"
        if scam_signals_for(blob):
            _bump(hidden, "scam")
            continue
        # Skip obvious empty placeholders.
        if not org_name and not scope_text:
            _bump(hidden, "junk")
            continue
        token = str(item.get("currencyCode") or "USDC").strip().upper() or "USDC"
        pot = _as_float(item.get("totalRewardPot"))
        if pot is not None and pot <= 0:
            pot = None
        if pot is None:
            _bump(hidden, "unfunded")
            continue
        usd, usd_note = to_usd(pot, token, cfg)
        basis = "pool" if is_contest else "max"
        pay_kind = "prize" if is_contest else "bounty"
        detail_label = "Audit contest prize pool" if is_contest else "Security bug bounty"
        pay_text = format_pay_line(pot, token, cfg, basis=basis, label=detail_label)
        if usd_note and usd:
            pay_text = f"{pay_text} · {usd_note}"
        findings = item.get("totalFindings")
        try:
            findings_n = int(findings or 0)
        except (TypeError, ValueError):
            findings_n = 0
        kg = float(cfg.paid_oss.usd_inr_rate)  # noqa: F841 - keep config touched for future use
        effort, _ = estimate_effort(blob, default="multi_week", start=timeframe.get("start"), end=timeframe.get("end"))
        skill_level, skill_reason = estimate_skill_level(blob, category=category)
        skills = _skills_from(blob)
        kyc = bool(item.get("kycRequired"))
        fee = _as_float(item.get("submissionFee"))
        joined = str(item.get("joined") or "").strip().lower()
        severities = item.get("allowedSeverities")
        sev_text = ", ".join(str(s) for s in severities if s) if isinstance(severities, list) else ""
        caveats: list[str] = [india_payout_caveat(category)]
        if kyc:
            caveats.append("KYC required by Cantina — verify India support and tax/KYC requirements")
        if fee and fee > 0:
            caveats.append(f"Submission fee: {fee:g} {token} per report — verify terms")
        if joined and joined not in {"open", "public"}:
            caveats.append(f"Participation access: {joined} — verify eligibility")
        if usd_note:
            caveats.append(usd_note)
        if severities and not is_contest:
            caveats.append("In-scope severities: " + sev_text)
        if item.get("cantinaTriaged"):
            caveats.append("Cantina-triaged program")
        requirements = [
            "Read the full scope/assets and out-of-scope list on Cantina before starting",
            "Confirm payout/KYC and India eligibility; never share wallet secrets",
        ]
        if kyc:
            requirements.append("KYC required by platform — verify India support")
        if fee and fee > 0:
            requirements.append(f"Paid submission fee applies ({fee:g} {token})")
        if findings_n:
            requirements.append(f"{findings_n} finding(s) submitted so far")
            caveats.append(
                "Findings count is submitted reports, not unique competing researchers — ranking uses a placeholder competition estimate"
            )
        url = str(item.get("url") or f"https://cantina.xyz/bounties/{item_id}")
        deadline = end_dt.date().isoformat() if end_dt else None
        if is_contest:
            deadline_text = f"Contest ends {deadline}" if deadline else "Contest open — no end date listed"
            timeline = "Audit contest: review scope, submit findings before the deadline"
        else:
            deadline_text = f"Ends {deadline}" if deadline else "Ongoing bug bounty — no deadline listed"
            timeline = "Bug bounty: review scope, submit a report, get paid when accepted"
        out.append(
            OssOpportunity(
                id=f"cantina:{item_id}",
                kind="bounty" if not is_contest else "sponsored_project",
                title=name,
                org=org_name or "Cantina",
                url=url,
                apply_url=url,
                description=(
                    (desc + " " if desc else "")
                    + ("Audit contest" if is_contest else "Bug bounty")
                    + " on Cantina."
                    + (f" {scope_text}" if scope_text else "")
                ).strip()[:4000],
                pay_text=pay_text,
                pay_kind=pay_kind,
                pay_usd_est=usd,
                pace="project" if is_contest else "cohort",
                intensity="flexible",
                weekly_hours="Flexible",
                remote=True,
                india_eligible="check",
                student_ok=True,
                experience_required=is_contest,
                availability="open",
                deadline=deadline,
                deadline_text=deadline_text,
                timeline=timeline,
                skills=skills,
                learning=[],
                domains=["security/privacy"],
                requirements=requirements,
                source="cantina",
                verified_on=now.date().isoformat(),
                live=True,
                competition=findings_n,
                competition_known=False,  # findings submitted, never a unique researcher count
                source_category=category,
                sources=["cantina"],
                source_urls=[url],
                reward_summaries=[pay_text],
                pay_currency=token,
                pay_original=pot,
                pay_original_text=f"{pot:,.0f} {token}",
                pay_basis=basis,
                pay_kind_label=detail_label,
                effort=effort,
                effort_estimated=True,
                skill_level=skill_level,
                portfolio_value=estimate_portfolio_value(category, skill_level, usd),
                trust_level="verified_platform",
                funding_proof=f"Cantina-managed reward pool ({pot:,.0f} {token} listed)",
                repo_activity="n/a — platform-scoped program (review GitHub/scope links)",
                clarity=clarity_from_text(blob),
                trust_notes=[f"Skill level estimated: {skill_reason}"],
                # The live opportunities payload does not state an updatedAt; do
                # not treat the original createdAt as an update (that would hide
                # long-running live programs in the 30-day freshness filter).
                updated_at=iso_or_none(item.get("updatedAt") or item.get("updated_at")),
                published_at=iso_or_none(item.get("createdAt") or timeframe.get("start")),
                source_status="open",
                competition_text=(
                    f"{findings_n} finding(s) submitted so far"
                    if findings_n else "No findings submitted yet"
                ),
                linked_prs=0,
                claim_count=0,
                caveats=caveats,
                dedupe_key=make_dedupe_key(url, name, org_name),
                source_meta={
                    "platform": "Cantina",
                    "kind": kind_raw,
                    "status": status,
                    "kyc_required": kyc,
                    "submission_fee": fee,
                    "joined": joined,
                    "allowed_severities": sev_text,
                    "total_findings": findings_n,
                },
            )
        )
    return out, hidden


def fetch_cantina(cfg: Config, now: datetime | None = None) -> tuple[list[OssOpportunity], dict[str, int]]:
    now = now or utc_now()
    url = CANTINA_URL.format(limit=int(cfg.paid_oss.cantina_limit))
    payload = fetch_json(url, timeout=float(cfg.paid_oss.timeout_seconds))
    return parse_cantina_opportunities(payload, cfg, now)


# --------------------------------------------------------------------------- #
# Code4rena
# --------------------------------------------------------------------------- #
def parse_code4rena_audits(
    audits: Any, cfg: Config, now: datetime | None = None
) -> tuple[list[OssOpportunity], dict[str, int]]:
    now = now or utc_now()
    if isinstance(audits, dict):
        audits = audits.get("audits") or []
    if not isinstance(audits, list):
        return [], {}
    out: list[OssOpportunity] = []
    hidden: dict[str, int] = {}
    open_states = {"active", "live", "open", "upcoming", "scheduled", "judging"}
    for item in audits:
        if not isinstance(item, dict):
            continue
        status = str(item.get("status") or "").strip().lower()
        if status not in open_states:
            _bump(hidden, "closed")
            continue
        end_dt = parse_dt(item.get("endTime"))
        start_dt = parse_dt(item.get("startTime"))
        if end_dt is not None and end_dt.date() < now.date():
            _bump(hidden, "expired")
            continue
        uid = str(item.get("uid") or item.get("contestId") or item.get("slug") or "").strip()
        slug = str(item.get("slug") or "").strip()
        raw_title = _clean(item.get("title"), 200)
        if not (uid or slug) or not raw_title:
            _bump(hidden, "junk")
            continue
        org = item.get("org") if isinstance(item.get("org"), dict) else {}
        org_name = _clean(org.get("name"), 140)
        details = _clean(item.get("details"), 2000)
        repo = str(item.get("repo") or "").strip()
        blob = f"{raw_title} {org_name} {details} {repo} audit contest"
        if scam_signals_for(blob):
            _bump(hidden, "scam")
            continue
        amount_text = str(item.get("formattedAmount") or "").strip()
        amount, currency = _parse_amount(amount_text)
        if amount is None:
            amount = _as_float(item.get("amount") or item.get("reward"))
            currency = str(item.get("currency") or "USD").upper()
        if not amount or amount <= 0:
            _bump(hidden, "unfunded")
            continue
        currency = currency or "USD"
        usd, usd_note = to_usd(amount, currency, cfg)
        pay_text = format_pay_line(amount, currency, cfg, basis="pool", label="Audit contest prize pool")
        if usd_note and usd:
            pay_text = f"{pay_text} · {usd_note}"
        deadline = end_dt.date().isoformat() if end_dt else None
        effort, _ = estimate_effort(
            blob, default="multi_week", start=item.get("startTime"), end=item.get("endTime")
        )
        skill_level, skill_reason = estimate_skill_level(blob, category="audit_contests")
        caveats: list[str] = [india_payout_caveat("audit_contests")]
        if usd_note:
            caveats.append(usd_note)
        if item.get("hasMandatoryProofOfConcept"):
            caveats.append("Proof of concept may be mandatory for findings")
        if item.get("knownFindingsRepo"):
            caveats.append("Known findings/issues repo published — review before auditing")
        if item.get("codeAccess") and str(item.get("codeAccess")).lower() not in {"public", "open"}:
            caveats.append(f"Code access: {item.get('codeAccess')} — verify access")
        requirements = [
            "Read the audit scope, README, known issues and judging rules on Code4rena",
            "Confirm payout/KYC, India eligibility and crypto tax implications",
            "Do not submit known/low-quality findings — quality and duplicates matter",
        ]
        url = f"https://code4rena.com/audits/{slug}" if slug else f"https://code4rena.com/audits/{uid}"
        out.append(
            OssOpportunity(
                id=f"code4rena:{uid or slug}",
                kind="sponsored_project",
                title=f"{raw_title} audit contest",
                org=org_name or "Code4rena",
                url=url,
                apply_url=url,
                description=(
                    f"{raw_title} audit contest on Code4rena."
                    + (f" {details}" if details else "")
                    + (f" Repo: {repo}." if repo else "")
                ).strip()[:4000],
                pay_text=pay_text,
                pay_kind="prize",
                pay_usd_est=usd,
                pace="project",
                intensity="flexible",
                weekly_hours="Flexible; contests run for a fixed window",
                remote=True,
                india_eligible="check",
                student_ok=True,
                experience_required=True,
                availability="open" if start_dt and start_dt.date() <= now.date() else "upcoming",
                deadline=deadline,
                deadline_text=f"Contest ends {deadline}" if deadline else "Contest dates not listed — verify",
                timeline=(
                    f"Audit contest {start_dt.date().isoformat() if start_dt else 'TBA'} → "
                    f"{deadline or 'TBA'}"
                ),
                skills=_skills_from(blob),
                learning=[],
                domains=["security/privacy"],
                requirements=requirements,
                source="code4rena",
                verified_on=now.date().isoformat(),
                live=True,
                competition=0,
                competition_known=False,
                source_category="audit_contests",
                sources=["code4rena"],
                source_urls=[url],
                reward_summaries=[pay_text],
                pay_currency=currency,
                pay_original=amount,
                pay_original_text=amount_text or f"{amount:,.0f} {currency}",
                pay_basis="pool",
                pay_kind_label="Audit contest prize pool",
                effort=effort,
                effort_estimated=True,
                skill_level=skill_level,
                portfolio_value="high",
                trust_level="verified_platform",
                funding_proof="Code4rena-managed audit prize pool",
                repo_activity=f"Audit repo: {repo}" if repo else "Audit repo linked on contest page",
                clarity=clarity_from_text(blob),
                trust_notes=[f"Skill level estimated: {skill_reason}"],
                updated_at=None,
                published_at=iso_or_none(item.get("startTime")),
                source_status="open",
                competition_text="Participant count not listed on the audits endpoint",
                linked_prs=0,
                claim_count=0,
                caveats=caveats,
                dedupe_key=make_dedupe_key(url, raw_title, org_name),
                source_meta={
                    "platform": "Code4rena",
                    "status": item.get("status"),
                    "audit_type": item.get("auditType"),
                    "slug": slug,
                    "repo": repo,
                },
            )
        )
    return out, hidden


def fetch_code4rena(cfg: Config, now: datetime | None = None) -> tuple[list[OssOpportunity], dict[str, int]]:
    now = now or utc_now()
    timeout = float(cfg.paid_oss.timeout_seconds)
    out: list[OssOpportunity] = []
    hidden: dict[str, int] = {}
    seen: set[str] = set()
    for page in range(1, int(cfg.paid_oss.code4rena_pages) + 1):
        payload = fetch_json(CODE4RENA_URL.format(page=page), timeout=timeout)
        data = payload.get("data") if isinstance(payload, dict) else {}
        audits = (data or {}).get("audits") if isinstance(data, dict) else None
        if not isinstance(audits, list) or not audits:
            break
        page_opps, page_hidden = parse_code4rena_audits(audits, cfg, now)
        for key, n in page_hidden.items():
            _bump(hidden, key, n)
        for opp in page_opps:
            if opp.id in seen:
                continue
            seen.add(opp.id)
            out.append(opp)
        pagination = payload.get("pagination") if isinstance(payload, dict) else None
        if not isinstance(pagination, dict) and isinstance(data, dict):
            pagination = data.get("pagination") if isinstance(data.get("pagination"), dict) else None
        last_page = None
        if isinstance(pagination, dict):
            try:
                last_page = int(pagination.get("lastPage") or pagination.get("last_page") or 0)
            except (TypeError, ValueError):
                last_page = None
        if last_page is not None and page >= last_page:
            break
    return out, hidden


# --------------------------------------------------------------------------- #
# Sherlock
# --------------------------------------------------------------------------- #
def parse_sherlock_contests(
    contests: Any, cfg: Config, now: datetime | None = None
) -> tuple[list[OssOpportunity], dict[str, int]]:
    now = now or utc_now()
    if isinstance(contests, dict):
        contests = contests.get("items") or []
    if not isinstance(contests, list):
        return [], {}
    out: list[OssOpportunity] = []
    hidden: dict[str, int] = {}
    open_states = {"running", "active", "open", "upcoming", "scheduled", "created"}
    for item in contests:
        if not isinstance(item, dict):
            continue
        status = str(item.get("status") or "").strip().lower()
        if status not in open_states:
            _bump(hidden, "closed")
            continue
        starts = item.get("starts_at")
        ends = item.get("ends_at")
        end_dt = parse_dt(ends)
        start_dt = parse_dt(starts)
        if end_dt is not None and end_dt.date() < now.date():
            _bump(hidden, "expired")
            continue
        cid = str(item.get("id") or "").strip()
        raw_title = _clean(item.get("title"), 200)
        if not cid or not raw_title:
            _bump(hidden, "junk")
            continue
        desc = _clean(item.get("short_description") or item.get("description"), 1500)
        blob = f"{raw_title} {desc} audit contest"
        if scam_signals_for(blob):
            _bump(hidden, "scam")
            continue
        token = str(item.get("token") or "USDC").strip().upper() or "USDC"
        prize = _as_float(item.get("prize_pool"))
        rewards = _as_float(item.get("rewards"))
        amount = prize if prize and prize > 0 else rewards
        if not amount or amount <= 0:
            _bump(hidden, "unfunded")
            continue
        usd, usd_note = to_usd(amount, token, cfg)
        pay_text = format_pay_line(amount, token, cfg, basis="pool", label="Audit contest prize pool")
        if usd_note and usd:
            pay_text = f"{pay_text} · {usd_note}"
        deadline = end_dt.date().isoformat() if end_dt else None
        effort, _ = estimate_effort(blob, default="multi_week", start=starts, end=ends)
        skill_level, skill_reason = estimate_skill_level(blob, category="audit_contests")
        caveats: list[str] = [india_payout_caveat("audit_contests")]
        if usd_note:
            caveats.append(usd_note)
        if item.get("private"):
            caveats.append("Private contest — verify access before planning work")
        if item.get("is_best_efforts"):
            caveats.append("Best-efforts contest — judging/payout rules may differ")
        caveats.append("KYC may be required — check the contest page")
        requirements = [
            "Read the contest scope, repos and judging rules on Sherlock",
            "Confirm KYC, India eligibility and crypto payout/tax rules",
            "Do not submit known or duplicate issues; quality findings only",
        ]
        url = f"https://audits.sherlock.xyz/contests/{cid}"
        out.append(
            OssOpportunity(
                id=f"sherlock:{cid}",
                kind="sponsored_project",
                title=f"{raw_title} audit contest",
                org="Sherlock",
                url=url,
                apply_url=url,
                description=(
                    f"{raw_title} audit contest on Sherlock."
                    + (f" {desc}" if desc else "")
                ).strip()[:4000],
                pay_text=pay_text,
                pay_kind="prize",
                pay_usd_est=usd,
                pace="project",
                intensity="flexible",
                weekly_hours="Flexible; contest runs for a fixed window",
                remote=True,
                india_eligible="check",
                student_ok=True,
                experience_required=True,
                availability="open" if start_dt and start_dt.date() <= now.date() else "upcoming",
                deadline=deadline,
                deadline_text=f"Contest ends {deadline}" if deadline else "Contest dates not listed — verify",
                timeline=(
                    f"Audit contest {start_dt.date().isoformat() if start_dt else 'TBA'} → "
                    f"{deadline or 'TBA'}"
                ),
                skills=_skills_from(blob),
                learning=[],
                domains=["security/privacy"],
                requirements=requirements,
                source="sherlock",
                verified_on=now.date().isoformat(),
                live=True,
                competition=0,
                competition_known=False,
                source_category="audit_contests",
                sources=["sherlock"],
                source_urls=[url],
                reward_summaries=[pay_text],
                pay_currency=token,
                pay_original=amount,
                pay_original_text=f"{amount:,.0f} {token}",
                pay_basis="pool",
                pay_kind_label="Audit contest prize pool",
                effort=effort,
                effort_estimated=True,
                skill_level=skill_level,
                portfolio_value="high",
                trust_level="verified_platform",
                funding_proof="Sherlock-managed audit prize pool",
                repo_activity="Audit scope/repos linked on the contest page",
                clarity=clarity_from_text(blob),
                trust_notes=[f"Skill level estimated: {skill_reason}"],
                updated_at=None,
                published_at=iso_or_none(starts),
                source_status="open",
                competition_text="Participant count not listed on the contests endpoint",
                linked_prs=0,
                claim_count=0,
                caveats=caveats,
                dedupe_key=make_dedupe_key(url, raw_title, "Sherlock"),
                source_meta={
                    "platform": "Sherlock",
                    "status": item.get("status"),
                    "type_label": item.get("type_label"),
                    "private": bool(item.get("private")),
                },
            )
        )
    return out, hidden


def fetch_sherlock(cfg: Config, now: datetime | None = None) -> tuple[list[OssOpportunity], dict[str, int]]:
    now = now or utc_now()
    timeout = float(cfg.paid_oss.timeout_seconds)
    seen: dict[str, dict[str, Any]] = {}
    for page in range(1, int(cfg.paid_oss.sherlock_pages) + 1):
        payload = fetch_json(SHERLOCK_URL.format(page=page), timeout=timeout)
        items = payload.get("items") if isinstance(payload, dict) else payload
        if not isinstance(items, list) or not items:
            break
        for it in items:
            if isinstance(it, dict) and it.get("id") is not None:
                seen[str(it["id"])] = it
        if not isinstance(payload, dict) or not payload.get("has_next"):
            break
    try:
        running = fetch_json(SHERLOCK_RUNNING_URL, timeout=timeout)
        for it in (running.get("items") if isinstance(running, dict) else running) or []:
            if isinstance(it, dict) and it.get("id") is not None:
                seen[str(it["id"])] = it
    except Exception as exc:  # noqa: BLE001 - optional extra query
        log.info("Sherlock RUNNING query failed (ok): %s", str(exc)[:120])
    return parse_sherlock_contests(list(seen.values()), cfg, now)


# --------------------------------------------------------------------------- #
# Bugcrowd
# --------------------------------------------------------------------------- #
def parse_bugcrowd_engagements(
    engagements: Any, cfg: Config, now: datetime | None = None
) -> tuple[list[OssOpportunity], dict[str, int]]:
    now = now or utc_now()
    if isinstance(engagements, dict):
        engagements = engagements.get("engagements") or []
    if not isinstance(engagements, list):
        return [], {}
    out: list[OssOpportunity] = []
    hidden: dict[str, int] = {}
    for item in engagements:
        if not isinstance(item, dict):
            continue
        if item.get("isDemo") or item.get("isBanned"):
            _bump(hidden, "junk")
            continue
        name = _clean(item.get("name"), 160)
        tagline = _clean(item.get("tagline"), 400)
        if not name:
            _bump(hidden, "junk")
            continue
        brief = str(item.get("briefUrl") or "").strip()
        if not brief:
            _bump(hidden, "junk")
            continue
        # Bugcrowd occasionally exposes internal QA/test engagements publicly
        # (e.g. "Test-PE-5969-Engagement") even when isDemo is false.
        if re.search(r"\btest[-_ ]?pe[-_ ]?\d+\b", f"{name} {brief}", re.IGNORECASE):
            _bump(hidden, "junk")
            continue
        ends = date_or_none(item.get("endsAt"))
        if ends:
            try:
                if date.fromisoformat(ends) < now.date():
                    _bump(hidden, "expired")
                    continue
            except ValueError:
                ends = None
        blob = f"{name} {tagline} {item.get('industryName') or ''}"
        if scam_signals_for(blob, brief):
            _bump(hidden, "scam")
            continue
        mismatch = eligibility_mismatch(blob)
        if mismatch:
            _bump(hidden, "eligibility")
            continue
        rs = item.get("rewardSummary") if isinstance(item.get("rewardSummary"), dict) else {}
        summary = _clean(rs.get("summary"), 160)
        min_s = str(rs.get("minReward") or "")
        max_s = str(rs.get("maxReward") or "")
        min_amt, min_cur = _parse_amount(min_s)
        max_amt, max_cur = _parse_amount(max_s)
        if max_amt is None:
            max_amt, max_cur = _parse_amount(summary)
        currency = (max_cur or min_cur or "USD").upper()
        cash = max_amt is not None and max_amt > 0
        # Some Bugcrowd programs publish "Points - $3,000": the lower band is
        # points/non-cash and only the maximum is a cash reward.
        min_non_cash = bool(cash and str(min_s or "").strip() and min_amt is None)
        if cash:
            usd, usd_note = to_usd(max_amt, currency, cfg)
            basis = "range" if (min_amt and min_amt > 0 and max_amt > min_amt) else "max"
            pay_kind = "bounty"
            if min_non_cash:
                pay_kind_label = "Bug bounty (max cash)"
            else:
                pay_kind_label = "Bug bounty (range)" if basis == "range" else "Bug bounty (max)"
            pay_text = with_inr(summary or f"Up to {max_amt:,.0f} {currency}", usd, cfg)
            if usd is None and usd_note:
                pay_text += f" · {usd_note}"
        else:
            usd = None
            usd_note = ""
            basis = "points"
            pay_kind = "varies"
            pay_kind_label = "Points / kudos"
            pay_text = f"{summary or 'Points / swag reward'} — non-cash reward; verify value"
        category = "security_bounties"
        effort, _ = estimate_effort(blob, default="days")
        skill_level, skill_reason = estimate_skill_level(blob, category=category)
        access = str(item.get("accessStatus") or "").strip()
        private = bool(item.get("isPrivate"))
        service = str(item.get("serviceLevel") or "").strip()
        caveats: list[str] = [india_payout_caveat(category)]
        if not cash:
            caveats.append("Reward is points/swag (non-cash) — confirm value before starting")
        if min_non_cash:
            caveats.append(
                "Lower reward band is points/non-cash — USD/INR estimate covers only the maximum cash reward"
            )
        if usd_note:
            caveats.append(usd_note)
        if private:
            caveats.append("Private program — access may require invitation")
        if access and access.lower() not in {"open", "public"}:
            caveats.append(f"Access status: {access}")
        if item.get("isExternalListing"):
            caveats.append("External listing — verify program terms on Bugcrowd")
        if service:
            caveats.append(f"{service} program — payout terms set by the program/platform")
        requirements = [
            "Read the program brief, scope and safe-harbour terms on Bugcrowd before testing",
            "Confirm payout/KYC and India eligibility; never test out-of-scope systems",
            "Verify the reward range/points on the program page",
        ]
        if ends:
            requirements.append(f"Program ends {ends}")
        org = _clean(item.get("industryName"), 80)
        lower_name = name.lower().strip()
        is_vdp = "vulnerability disclosure" in lower_name
        if (
            is_vdp
            or re.search(r"\b(bug bounty( program)?|bounty program|program|engagement|vdp)$", lower_name)
        ):
            display_title = name
        else:
            display_title = f"{name} bug bounty program"
        if is_vdp and cash:
            pay_kind_label = "VDP reward (max cash)"
        program_label = "vulnerability disclosure program" if is_vdp else "bug bounty program"
        out.append(
            OssOpportunity(
                id=f"bugcrowd:{name.lower().replace(' ', '-')}:{hashlib.sha1(brief.encode('utf-8')).hexdigest()[:8]}",
                kind="bounty",
                title=display_title,
                org=org or "Bugcrowd",
                url=brief,
                apply_url=brief,
                description=(
                    f"{tagline or name} — Bugcrowd {program_label}."
                    + (f" Industry: {org}." if org else "")
                ).strip(),
                pay_text=pay_text,
                pay_kind=pay_kind,
                pay_usd_est=usd,
                pace="cohort",
                intensity="flexible",
                weekly_hours="Flexible; bug bounties are ongoing",
                remote=True,
                india_eligible="check",
                student_ok=True,
                experience_required=False,
                availability="open",
                deadline=ends,
                deadline_text=f"Program ends {ends}" if ends else "Ongoing program — no end date listed",
                timeline=(
                    "Vulnerability disclosure: review scope, report, get credit/reward if accepted"
                    if is_vdp
                    else "Bug bounty: review scope, test, submit a report, get paid when accepted"
                ),
                skills=_skills_from(blob),
                learning=[],
                domains=["security/privacy"],
                requirements=requirements,
                source="bugcrowd",
                verified_on=now.date().isoformat(),
                live=True,
                competition=0,
                competition_known=False,
                source_category=category,
                sources=["bugcrowd"],
                source_urls=[brief],
                reward_summaries=[pay_text],
                pay_currency=currency if cash else "",
                pay_original=max_amt if cash else None,
                pay_original_text=summary or (f"{max_amt:,.0f} {currency}" if cash else "Points / swag"),
                pay_basis=basis,
                pay_kind_label=pay_kind_label,
                effort=effort,
                effort_estimated=True,
                skill_level=skill_level,
                portfolio_value=estimate_portfolio_value(category, skill_level, usd),
                trust_level="verified_platform",
                funding_proof=(
                    f"Bugcrowd-managed listing ({service or 'program'})"
                    + (f" · reward summary: {summary}" if summary else "")
                ),
                repo_activity="n/a — bug bounty program (review targets/scope)",
                clarity=clarity_from_text(blob),
                trust_notes=[f"Skill level estimated: {skill_reason}"],
                updated_at=None,
                published_at=None,
                source_status="open",
                competition_text="Researcher count not listed on the directory endpoint",
                linked_prs=0,
                claim_count=0,
                caveats=caveats,
                dedupe_key=make_dedupe_key(brief, name, org),
                source_meta={
                    "platform": "Bugcrowd",
                    "access_status": access,
                    "private": private,
                    "service_level": service,
                    "industry": org,
                    "reward_summary": summary,
                },
            )
        )
    return out, hidden


def fetch_bugcrowd(cfg: Config, now: datetime | None = None) -> tuple[list[OssOpportunity], dict[str, int]]:
    now = now or utc_now()
    timeout = float(cfg.paid_oss.timeout_seconds)
    out: list[OssOpportunity] = []
    hidden: dict[str, int] = {}
    seen: set[str] = set()
    total = None
    limit = 24
    for page in range(1, int(cfg.paid_oss.bugcrowd_pages) + 1):
        payload = fetch_json(BUGCROWD_URL.format(page=page), timeout=timeout)
        engagements = payload.get("engagements") if isinstance(payload, dict) else payload
        if not isinstance(engagements, list) or not engagements:
            break
        page_opps, page_hidden = parse_bugcrowd_engagements(engagements, cfg, now)
        for key, n in page_hidden.items():
            _bump(hidden, key, n)
        for opp in page_opps:
            if opp.id in seen:
                continue
            seen.add(opp.id)
            out.append(opp)
        meta = payload.get("paginationMeta") if isinstance(payload, dict) else None
        if isinstance(meta, dict):
            try:
                total = int(meta.get("totalCount") or total or 0)
                limit = int(meta.get("limit") or limit or 24)
            except (TypeError, ValueError):
                pass
        if total is not None and page * limit >= total:
            break
    return out, hidden


# --------------------------------------------------------------------------- #
# Immunefi
# --------------------------------------------------------------------------- #
def _decode_next_flight(html_text: str) -> str:
    parts: list[str] = []
    for m in re.finditer(r'self\.__next_f\.push\(\[1,"(.*?)"\]\)', html_text or "", re.S):
        chunk = m.group(1)
        try:
            parts.append(json.loads('"' + chunk + '"'))
        except (json.JSONDecodeError, TypeError):
            try:
                parts.append(chunk.encode("utf-8").decode("unicode_escape"))
            except Exception:
                continue
    return "".join(parts)


def _extract_json_array(text: str, marker: str = '[{"contentfulId"') -> list[dict[str, Any]]:
    decoder = json.JSONDecoder()
    start = 0
    while True:
        idx = text.find(marker, start)
        if idx < 0:
            return []
        try:
            obj, _ = decoder.raw_decode(text, idx)
        except json.JSONDecodeError:
            obj = None
        if isinstance(obj, list) and obj and isinstance(obj[0], dict) and "slug" in obj[0]:
            return [x for x in obj if isinstance(x, dict)]
        start = idx + 1


def _immunefi_tag_values(tags: Any, key: str) -> list[str]:
    if not isinstance(tags, dict):
        return []
    val = tags.get(key)
    if isinstance(val, list):
        out: list[str] = []
        for x in val:
            if isinstance(x, dict):
                name = x.get("name") or x.get("value") or x.get("label")
                if name and str(name) not in out:
                    out.append(str(name))
            elif x and str(x) not in out:
                out.append(str(x))
        return out
    if val and isinstance(val, str):
        return [val]
    return []


def parse_immunefi_html(
    html_text: str, cfg: Config, now: datetime | None = None
) -> tuple[list[OssOpportunity], dict[str, int]]:
    now = now or utc_now()
    raw = _decode_next_flight(html_text)
    programs = _extract_json_array(raw)
    out: list[OssOpportunity] = []
    hidden: dict[str, int] = {}
    if not programs:
        return out, hidden
    freshness_days = int(cfg.paid_oss.freshness_days)
    for item in programs:
        slug = str(item.get("slug") or "").strip()
        project = _clean(item.get("project"), 160)
        if not slug or not project:
            _bump(hidden, "junk")
            continue
        if item.get("pausedAt"):
            _bump(hidden, "closed")
            continue
        updated_dt = parse_dt(item.get("updatedDate"))
        if updated_dt is not None:
            age = (now - updated_dt).days
            if age > freshness_days:
                _bump(hidden, "stale")
                continue
        tags = item.get("tags") if isinstance(item.get("tags"), dict) else {}
        languages = _immunefi_tag_values(tags, "language")
        ecosystems = _immunefi_tag_values(tags, "ecosystem")
        product_types = _immunefi_tag_values(tags, "productType")
        program_types = _immunefi_tag_values(tags, "programType")
        project_types = _immunefi_tag_values(tags, "projectType")
        blob = " ".join(
            [project, " ".join(languages), " ".join(ecosystems), " ".join(product_types), " ".join(program_types)]
        )
        if scam_signals_for(blob):
            _bump(hidden, "scam")
            continue
        max_bounty = _as_float(item.get("maxBounty"))
        if max_bounty is not None and max_bounty > 0:
            amount = max_bounty / 100.0  # API cents
        else:
            _bump(hidden, "unfunded")
            continue
        currency = "USD"
        usd = amount
        usd_note = ""
        pay_text = format_pay_line(amount, currency, cfg, basis="max", label="Security bug bounty")
        deadline = None
        deadline_text = "Ongoing bug bounty — no deadline listed"
        skills: list[str] = list(languages[:4])
        for name in find_skill_names(blob):
            if name not in skills:
                skills.append(name)
        skills = skills[:10]
        effort, _ = estimate_effort(blob, default="days")
        is_smart = any("smart contract" in p.lower() for p in product_types) or any(
            l.lower() in {"solidity", "rust", "c++", "move", "cairo"} for l in languages
        )
        skill_level, skill_reason = estimate_skill_level(
            blob + (" smart contract" if is_smart else ""), category="security_bounties",
            default="advanced" if is_smart else "intermediate",
        )
        caveats: list[str] = [india_payout_caveat("security_bounties")]
        if item.get("kyc"):
            caveats.append("KYC required by Immunefi — verify India support")
        if item.get("inviteOnly"):
            caveats.append("Invite-only program — access is not guaranteed")
        if item.get("isPayToSubmit"):
            fee_usdc = _as_float(item.get("payToSubmitFeeUsdc"))
            caveats.append(
                f"Paid submission fee applies ({fee_usdc:g} USDC)" if fee_usdc else "Paid submission fee applies"
            )
        poc_type = str(item.get("proofOfConceptType") or "").strip()
        if poc_type:
            caveats.append(f"Proof of concept type: {poc_type}")
        perf = item.get("performanceMetrics") if isinstance(item.get("performanceMetrics"), dict) else {}
        total_paid = _as_float(perf.get("totalPaidAmount")) if perf.get("totalPaidMetricEnabled") else None
        response_min = _as_float(perf.get("medianResponseTimeInMinutes")) if perf.get("responseTimeMetricEnabled") else None
        if total_paid:
            caveats.append(f"Platform-reported total paid: ${total_paid:,.0f}")
        vault = _as_float(item.get("vaultBalance"))
        funding_proof = f"Immunefi-listed program · max bounty ${amount:,.0f}"
        if vault and vault > 0:
            funding_proof += f" · vault balance reported: {vault:,.0f}"
        url_path = str(item.get("url") or f"/bug-bounty/{slug}/information/")
        url = url_path if url_path.startswith("http") else "https://immunefi.com" + url_path
        reqs = [
            "Read the program's assets, impacts and out-of-scope rules on Immunefi",
            "Confirm KYC, India eligibility, payout method and crypto tax rules",
            "Never test out-of-scope assets or disclose without coordinating",
        ]
        if item.get("isPayToSubmit"):
            reqs.append("Paid submission fee applies — verify before submitting")
        if item.get("inviteOnly"):
            reqs.append("Invite-only program — request access/invite")
        desc_bits = [
            f"{project} bug bounty program on Immunefi.",
            ("Ecosystems: " + ", ".join(ecosystems) + ".") if ecosystems else "",
            ("Product types: " + ", ".join(product_types) + ".") if product_types else "",
            ("Program types: " + ", ".join(program_types) + ".") if program_types else "",
            ("Total paid (platform-reported): $" + f"{total_paid:,.0f}.") if total_paid else "",
            (
                f"Median response time ~{response_min / 60:.1f} hours."
                if response_min and response_min > 0 else ""
            ),
        ]
        out.append(
            OssOpportunity(
                id=f"immunefi:{slug}",
                kind="bounty",
                title=f"{project} bug bounty",
                org=project,
                url=url,
                apply_url=url,
                description=" ".join(x for x in desc_bits if x).strip(),
                pay_text=pay_text,
                pay_kind="bounty",
                pay_usd_est=usd,
                pace="cohort",
                intensity="flexible",
                weekly_hours="Flexible; bug bounties are ongoing",
                remote=True,
                india_eligible="check",
                student_ok=True,
                experience_required=is_smart,
                availability="open",
                deadline=deadline,
                deadline_text=deadline_text,
                timeline="Bug bounty: review scope, submit a report, get paid when accepted",
                skills=skills,
                learning=[],
                domains=["security/privacy"],
                requirements=reqs,
                source="immunefi",
                verified_on=now.date().isoformat(),
                live=True,
                competition=0,
                competition_known=False,
                source_category="security_bounties",
                sources=["immunefi"],
                source_urls=[url],
                reward_summaries=[pay_text],
                pay_currency=currency,
                pay_original=amount,
                pay_original_text=f"Up to ${amount:,.0f}",
                pay_basis="max",
                pay_kind_label="Security bug bounty",
                effort=effort,
                effort_estimated=True,
                skill_level=skill_level,
                portfolio_value="high",
                trust_level="verified_platform",
                funding_proof=funding_proof,
                repo_activity="n/a — review listed assets/scope",
                clarity="detailed" if len(blob.split()) >= 15 else "brief",
                trust_notes=[f"Skill level estimated: {skill_reason}"],
                updated_at=updated_dt.isoformat() if updated_dt else None,
                published_at=iso_or_none(item.get("launchDate")),
                source_status="open",
                competition_text="Researcher count not listed on the directory payload",
                linked_prs=0,
                claim_count=0,
                caveats=caveats,
                dedupe_key=make_dedupe_key(url, project, "immunefi"),
                source_meta={
                    "platform": "Immunefi",
                    "slug": slug,
                    "languages": languages,
                    "ecosystems": ecosystems,
                    "product_types": product_types,
                    "invite_only": bool(item.get("inviteOnly")),
                    "kyc": bool(item.get("kyc")),
                    "pay_to_submit": bool(item.get("isPayToSubmit")),
                    "max_bounty_usd": amount,
                },
            )
        )
    return out, hidden


def fetch_immunefi(cfg: Config, now: datetime | None = None) -> tuple[list[OssOpportunity], dict[str, int]]:
    now = now or utc_now()
    html_text = fetch_text(IMMUNEFI_URL, timeout=float(cfg.paid_oss.timeout_seconds))
    return parse_immunefi_html(html_text, cfg, now)


# --------------------------------------------------------------------------- #
# Legacy Algora local import (data/algora/*.json|csv)
# --------------------------------------------------------------------------- #
_CLOSED_STATUSES = {
    "closed", "completed", "complete", "cancelled", "canceled", "expired",
    "assigned", "won", "paid", "resolved", "inactive", "filled", "withdrawn",
}


def _pick(rec: dict[str, Any], *keys: str, default: Any = None) -> Any:
    for key in keys:
        if key in rec and rec[key] not in (None, ""):
            return rec[key]
        low = key.lower()
        for k, v in rec.items():
            if str(k).strip().lower() == low and v not in (None, ""):
                return v
    return default


def _load_import_records(file_path: Path) -> list[dict[str, Any]]:
    raw = file_path.read_text(encoding="utf-8-sig")
    if file_path.suffix.lower() == ".csv":
        return [dict(row) for row in csv.DictReader(raw.splitlines())]
    data = json.loads(raw)
    if isinstance(data, list):
        return [x for x in data if isinstance(x, dict)]
    if isinstance(data, dict):
        for key in ("items", "bounties", "data", "results", "projects"):
            val = data.get(key)
            if isinstance(val, list):
                return [x for x in val if isinstance(x, dict)]
        return [data]
    return []


def parse_algora_records(
    records: list[dict[str, Any]],
    cfg: Config,
    now: datetime | None = None,
    *,
    observed_at: datetime | None = None,
    source_file: str = "",
) -> tuple[list[OssOpportunity], dict[str, int]]:
    now = now or utc_now()
    observed = observed_at or now
    out: list[OssOpportunity] = []
    hidden: dict[str, int] = {}
    freshness_days = int(cfg.paid_oss.freshness_days)
    for rec in records:
        if not isinstance(rec, dict):
            continue
        title = _clean(_pick(rec, "title", "name", "issue_title", "summary"), 240)
        url = str(_pick(rec, "url", "issue_url", "link", "github_url", "html_url") or "").strip()
        if not title or not url.startswith(("http://", "https://")):
            _bump(hidden, "junk")
            continue
        status_raw = str(_pick(rec, "status", "state", "status_label") or "").strip()
        if status_raw.lower() in _CLOSED_STATUSES:
            _bump(hidden, "closed")
            continue
        deadline = date_or_none(_pick(rec, "deadline", "due_at", "deadline_at", "expires_at"))
        if deadline:
            try:
                if date.fromisoformat(deadline) < now.date():
                    _bump(hidden, "expired")
                    continue
            except ValueError:
                deadline = None
        desc = _clean(_pick(rec, "description", "body", "details", "summary"), 2000)
        labels_raw = _pick(rec, "labels", "tags", "skills", "languages", default="")
        if isinstance(labels_raw, list):
            labels = [str(x).strip() for x in labels_raw if str(x).strip()]
        else:
            labels = [s.strip() for s in re.split(r"[,;|]", str(labels_raw)) if s.strip()]
        blob = f"{title} {desc} {' '.join(labels)}"
        signals = scam_signals_for(blob, url)
        escrow_url = str(
            _pick(rec, "escrow_url", "tx_url", "explorer_url", "funding_url", "payment_url") or ""
        ).strip()
        tx_hash = str(_pick(rec, "tx_hash", "transaction_hash", "tx", "transaction") or "").strip()
        funded_raw = _pick(rec, "funded", "escrow_funded", "is_funded", default=None)
        funded = str(funded_raw).strip().lower() in {"1", "true", "yes", "y", "funded"} if funded_raw is not None else False
        has_funding_evidence = bool(escrow_url.startswith("http") or tx_hash or funded)
        # Spoofed "escrowed" mirrors without a transaction/escrow URL are hidden.
        if re.search(r"\bescrow(?:ed)?\b", blob, re.IGNORECASE) and not has_funding_evidence:
            signals.append("Claims escrow without a verifiable tx/escrow link")
        if signals:
            _bump(hidden, "scam")
            continue
        amount_raw = _pick(rec, "amount", "reward", "bounty", "price", "value", "reward_amount")
        amount: float | None
        currency = str(_pick(rec, "currency", "token", "reward_currency") or "USD").strip().upper()
        if isinstance(amount_raw, str):
            parsed, parsed_cur = _parse_amount(amount_raw)
            amount = parsed if parsed is not None else _as_float(amount_raw)
            if parsed_cur:
                currency = parsed_cur
        else:
            amount = _as_float(amount_raw)
        kind_raw = str(
            _pick(rec, "kind", "type", "reward_type", "pay_kind", "category") or "bounty"
        ).strip().lower()
        if amount is None or amount <= 0:
            if kind_raw in {"swag", "kudos", "points"}:
                amount = None
            else:
                _bump(hidden, "unfunded")
                continue
        currency = currency or "USD"
        usd, usd_note = to_usd(amount, currency, cfg) if amount else (None, "")
        if "contract" in kind_raw:
            pay_kind, detail_label, kind = "varies", "Paid contract", "bounty"
        elif "trial" in kind_raw:
            pay_kind, detail_label, kind = "bounty", "Paid trial", "bounty"
        elif "grant" in kind_raw:
            pay_kind, detail_label, kind = "select", "Grant", "sponsored_project"
        elif "prize" in kind_raw or "contest" in kind_raw:
            pay_kind, detail_label, kind = "prize", "Prize", "hackathon"
        elif "swag" in kind_raw or "kudos" in kind_raw:
            pay_kind, detail_label, kind = "varies", "Swag / kudos", "bounty"
        elif "points" in kind_raw:
            pay_kind, detail_label, kind = "varies", "Points / kudos", "bounty"
        else:
            pay_kind, detail_label, kind = "bounty", "Cash bounty", "bounty"
        basis = "fixed"
        if amount and any(k in str(_pick(rec, "amount_type", "reward_type") or "").lower() for k in ("max", "up to")):
            basis = "max"
        if amount:
            pay_text = format_pay_line(amount, currency, cfg, basis=basis, label=detail_label)
            if usd_note and usd:
                pay_text = f"{pay_text} · {usd_note}"
            original_text = f"{amount:g} {currency}"
        else:
            pay_text = f"{detail_label} (non-cash) — verify value"
            original_text = detail_label
        org_name = _clean(
            _pick(rec, "org", "organization", "repo", "repository", "project", "company"), 140
        )
        updated_rec = parse_dt(_pick(rec, "updated_at", "updated", "updatedAt", "last_updated"))
        created_rec = parse_dt(_pick(rec, "created_at", "created", "createdAt", "published_at", "published"))
        funding_proof = ""
        if escrow_url.startswith("http"):
            funding_proof = f"Escrow/funding link: {escrow_url}"
        elif tx_hash:
            funding_proof = f"Transaction hash: {tx_hash}"
        elif funded:
            funding_proof = "Record marked funded (local import — no tx/link supplied)"
        trust_level = "community" if (has_funding_evidence or url.startswith("https://github.com/")) else "unverified"
        caveats: list[str] = [
            "Legacy Algora import (not live) — verify the task is still open, funded and payable before working",
            india_payout_caveat("legacy_algora"),
        ]
        if not has_funding_evidence:
            caveats.append("No funding proof/transaction supplied — unverified legacy record")
        if usd_note and usd:
            caveats.append(usd_note)
        if updated_rec is not None and (observed - updated_rec).days > freshness_days:
            caveats.append(
                f"Legacy record last updated {updated_rec.date().isoformat()} — may be stale; verify on source"
            )
        if not status_raw:
            caveats.append("Status not stated in legacy record — verify still open")
        effort, _ = estimate_effort(blob, default="short")
        skill_level, skill_reason = estimate_skill_level(blob, category="legacy_algora")
        skills = _skills_from(blob, labels)
        competition = 0
        comp_raw = _pick(rec, "competition", "applicants", "solvers", "solver_count", "trying", "claimers")
        competition_known = comp_raw is not None
        if isinstance(comp_raw, list):
            competition = len(comp_raw)
        elif comp_raw is not None:
            val = _as_float(comp_raw)
            competition = int(val) if val else 0

        def _count_field(*names: str) -> int:
            raw = _pick(rec, *names)
            if isinstance(raw, list):
                return len(raw)
            val = _as_float(raw)
            return int(val) if val and val > 0 else 0

        claim_count = _count_field("claims", "claim_count", "claimers", "claimant_count")
        linked_prs = _count_field("linked_prs", "pr_count", "pull_requests", "open_prs", "linked_pull_requests")
        out.append(
            OssOpportunity(
                id=(
                    f"algora_legacy:{_pick(rec, 'id', 'uid', 'number')}"
                    if _pick(rec, "id", "uid", "number") not in (None, "")
                    else f"algora_legacy:{hashlib.sha1(url.encode('utf-8')).hexdigest()[:12]}"
                ),
                kind=kind,
                title=title,
                org=org_name or "Legacy Algora import",
                url=url,
                apply_url=url,
                description=desc or f"{title} — imported legacy Algora record.",
                pay_text=pay_text,
                pay_kind=pay_kind,
                pay_usd_est=usd,
                pace="microtask",
                intensity="flexible",
                weekly_hours="Flexible",
                remote=True,
                india_eligible="check",
                student_ok=True,
                experience_required=False,
                availability="open",
                deadline=deadline,
                deadline_text=f"Deadline {deadline}" if deadline else "No deadline stated in legacy record",
                timeline="Legacy imported task — verify current status on the source",
                skills=skills,
                learning=[],
                domains=[],
                requirements=[
                    "Legacy Algora import — confirm the issue/task is still open, funded and payable to India",
                    "Verify payout method and platform terms; never pay any fee or share wallet secrets",
                    "Check repository activity and maintainer response before starting",
                ],
                source="algora_legacy",
                verified_on=now.date().isoformat(),
                live=False,
                competition=competition,
                competition_known=competition_known,
                source_category="legacy_algora",
                sources=["algora_legacy"],
                source_urls=[url],
                reward_summaries=[pay_text],
                pay_currency=currency if amount else "",
                pay_original=amount,
                pay_original_text=original_text,
                pay_basis=basis if amount else "points",
                pay_kind_label=detail_label,
                effort=effort,
                effort_estimated=True,
                skill_level=skill_level,
                portfolio_value=estimate_portfolio_value("legacy_algora", skill_level, usd),
                trust_level=trust_level,
                funding_proof=funding_proof or "No funding proof supplied",
                repo_activity="unknown — verify repository activity on GitHub",
                clarity=clarity_from_text(desc or title),
                scam_signals=[],
                trust_notes=[
                    f"Legacy Algora import from local {source_file or 'data/algora'} (not a live feed)",
                    f"Skill level estimated: {skill_reason}",
                ],
                updated_at=(updated_rec or observed).isoformat(),
                published_at=created_rec.isoformat() if created_rec else None,
                first_seen=None,
                last_seen=observed.isoformat(),
                source_status="open",
                competition_text=(
                    f"{competition} solver(s)/applicant(s) stated" if competition else "Competition not stated"
                ),
                linked_prs=linked_prs,
                claim_count=claim_count,
                caveats=caveats,
                dedupe_key=make_dedupe_key(url, title, org_name),
                source_meta={
                    "platform": "Legacy Algora import",
                    "source_file": source_file,
                    "funded": funded,
                    "escrow_url": escrow_url,
                    "tx_hash": tx_hash,
                    "status_raw": status_raw,
                },
            )
        )
    return out, hidden


def load_algora_legacy_imports(
    cfg: Config, now: datetime | None = None
) -> tuple[list[OssOpportunity], dict[str, Any]]:
    """Load optional local Algora records from data/algora/*.json|csv."""
    now = now or utc_now()
    directory = Path(cfg.algora_import_dir)
    info: dict[str, Any] = {"files": 0, "records": 0, "errors": 0}
    out: list[OssOpportunity] = []
    hidden: dict[str, int] = {}
    if not directory.is_dir():
        return [], info
    files = sorted(
        [p for p in directory.iterdir() if p.is_file() and p.suffix.lower() in {".json", ".csv"}]
    )
    info["files"] = len(files)
    for path in files:
        try:
            records = _load_import_records(path)
            mtime = datetime.fromtimestamp(os.path.getmtime(path), tz=now.tzinfo)
        except Exception as exc:  # noqa: BLE001 - a bad local file must not break the run
            info["errors"] = int(info.get("errors") or 0) + 1
            log.warning("Algora legacy import failed for %s: %s", path.name, str(exc)[:160])
            continue
        info["records"] = int(info.get("records") or 0) + len(records)
        opps, hid = parse_algora_records(
            records, cfg, now, observed_at=min(mtime, now), source_file=path.name
        )
        out.extend(opps)
        for key, n in hid.items():
            hidden[key] = hidden.get(key, 0) + n
    info["hidden"] = hidden
    return out, info
