"""Live paid-bounty feed(s) using public, keyless JSON endpoints."""
from __future__ import annotations

import json
import logging
import re
from datetime import datetime
from pathlib import Path
from typing import Any

from ..config import Config
from ..http import fetch_json
from ..models import OssOpportunity
from ..textutil import utc_now

log = logging.getLogger(__name__)

OPIRE_REWARDS_URL = "https://app.opire.dev/api/backend/rewards"

# Live boards are open to anyone; skip obviously unsafe or spammy paid tasks.
_SPAM_RE = re.compile(
    r"\b(?:captcha|capcha|hcaptcha|hcapcha|recaptcha|"
    r"bypass\s+(?:login|captcha|verification|paywall)|"
    r"crack(?:ed|ing)?\s+(?:account|software|license)|"
    r"casino|betting|adult|porn|loan\s+shark|recover\s+stolen|"
    r"hack\s+(?:account|instagram|whatsapp))\b",
    re.IGNORECASE,
)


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


def parse_opire_rewards(payload: Any, now: datetime | None = None) -> list[OssOpportunity]:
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
        # Normalise common language labels to the taxonomy names.
        skills = []
        for lang in langs:
            if lang.lower() == "typescript":
                skills.append("TypeScript")
            elif lang.lower() == "javascript":
                skills.append("JavaScript")
            elif lang.lower() == "python":
                skills.append("Python")
            else:
                skills.append(lang)
        tries = len(item.get("tryingUsers") or [])
        claimers = len(item.get("claimerUsers") or [])
        competition = max(tries, claimers)
        requirements = [
            "Confirm the GitHub issue is still open and the reward is funded before starting",
            "Check Opire payout availability for India before doing the work",
            "Reward is paid when the creator accepts your solution — scope the issue first",
        ]
        if competition:
            requirements.append(f"{competition} solver(s) already claiming/trying this issue")
        if title.lower().startswith("example:"):
            requirements.append("Title starts with 'Example:' — confirm this is a real funded task, not a demo")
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
                pay_text=f"{_fmt_money(amount)} USD bounty (paid when the solution is accepted)",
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
            )
        )
    return out


def fetch_opire_bounties(cfg: Config, now: datetime | None = None) -> list[OssOpportunity]:
    payload = fetch_json(OPIRE_REWARDS_URL, timeout=float(cfg.paid_oss.timeout_seconds))
    return parse_opire_rewards(payload, now=now or utc_now())


def load_live_cache(cfg: Config) -> list[dict[str, Any]]:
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
