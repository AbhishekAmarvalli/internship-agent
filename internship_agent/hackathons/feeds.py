"""Keyless hackathon listings: Devpost, Devfolio, MLH, Unstop, DoraHacks,
HackerEarth, Hack2skill, Kaggle and curated university tech fests.

Every parser only records what the listing states. Fee labels are conservative:
"Free" or "Paid" only when the source says so (or exposes a payment flag /
amount); otherwise "Fee not stated - verify on the official page". Locations
are never invented; when the source does not say where an in-person event is,
the record keeps an empty country and the ranker flags it.
"""
from __future__ import annotations

import html
import json
import logging
import re
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import date, datetime, timedelta, timezone
from typing import Any

from ..config import Config
from ..http import HttpError, fetch_bytes, fetch_json, fetch_text
from ..models import Hackathon
from ..textutil import utc_now
from .techfests_data import fetch_techfests

log = logging.getLogger(__name__)

SOURCE_LABELS: dict[str, str] = {
    "devpost": "Devpost",
    "devfolio": "Devfolio",
    "mlh": "MLH",
    "unstop": "Unstop",
    "dorahacks": "DoraHacks",
    "hackerearth": "HackerEarth",
    "hack2skill": "Hack2skill",
    "kaggle": "Kaggle",
    "techfests": "University tech fests",
}
DEFAULT_COST_TEXT = "Fee not stated — verify on the official page"

DEVPOST_API = "https://devpost.com/api/hackathons?status%5B%5D=open&page={page}"
DEVFOLIO_LISTING = "https://devfolio.co/hackathons"
DEVFOLIO_DETAIL = "https://{slug}.devfolio.co/"
MLH_SEASON_URL = "https://www.mlh.com/seasons/{season}/events.md"
MLH_EVENT_URL = "https://www.mlh.com/events/{slug}"
UNSTOP_API = "https://unstop.com/api/public/opportunity/search-new?opportunity=hackathons&page={page}"
DORAHACKS_API = "https://dorahacks.io/api/v1/hub/hackathons?page={page}&page_size=50"
DORAHACKS_EVENT_URL = "https://dorahacks.io/hackathon/{uname}"
HACKEREARTH_API = "https://hackerearth.com/api/community/challenges/compete/"
HACKEREARTH_PAGE_URL = "https://www.hackerearth.com/challenges/hackathon/{slug}/"
HACK2SKILL_API = "https://hack2skill.com/api/v1/innovator/public/event/list?page=1&records={records}"
HACK2SKILL_EVENT_URL = "https://hack2skill.com/event/{slug}"
KAGGLE_API = (
    "https://www.kaggle.com/api/i/competitions.CompetitionService/ListCompetitions"
)
KAGGLE_PAGE_URL = "https://www.kaggle.com/competitions/{slug}"


# --------------------------------------------------------------------------- #
# Small text/date helpers
# --------------------------------------------------------------------------- #
_MONTHS: dict[str, int] = {
    "jan": 1, "january": 1, "feb": 2, "february": 2, "mar": 3, "march": 3,
    "apr": 4, "april": 4, "may": 5, "jun": 6, "june": 6, "jul": 7, "july": 7,
    "aug": 8, "august": 8, "sep": 9, "sept": 9, "september": 9, "oct": 10,
    "october": 10, "nov": 11, "november": 11, "dec": 12, "december": 12,
}


def _month_num(name: str | None) -> int | None:
    if not name:
        return None
    return _MONTHS.get(name.strip().strip(".").lower())


def _clean_text(value: Any, limit: int | None = None) -> str:
    if value is None:
        return ""
    text = str(value)
    text = re.sub(r"<[^>]+>", " ", text)
    text = html.unescape(text)
    text = re.sub(r"\s+", " ", text).strip()
    if limit and len(text) > limit:
        text = text[: max(0, limit - 1)].rstrip() + "…"
    return text


def _iso_date(value: Any) -> str | None:
    """Return YYYY-MM-DD from an ISO-ish string, or None."""
    if not value:
        return None
    match = re.match(r"\s*(\d{4}-\d{2}-\d{2})", str(value))
    if not match:
        return None
    raw = match.group(1)
    try:
        date.fromisoformat(raw)
    except ValueError:
        return None
    return raw


def _epoch_date(value: Any) -> str | None:
    try:
        stamp = float(value)
    except (TypeError, ValueError):
        return None
    if stamp <= 1_000_000_000 or stamp > 10_000_000_000:
        return None
    return datetime.fromtimestamp(stamp, tz=timezone.utc).date().isoformat()


def _parse_md_fragment(
    fragment: str, default_year: int, fallback_month: int | None = None
) -> date | None:
    text = fragment.strip().strip(",").strip()
    year_match = re.search(r"\b(20\d{2})\b", text)
    year = int(year_match.group(1)) if year_match else default_year
    text = re.sub(r",?\s*\b20\d{2}\b", "", text).strip(" ,")
    match = re.match(r"(?:([A-Za-z]{3,9})\.?\s+)?(\d{1,2})\b", text)
    if not match:
        return None
    month = _month_num(match.group(1)) if match.group(1) else fallback_month
    if not month:
        return None
    try:
        return date(int(year), int(month), int(match.group(2)))
    except ValueError:
        return None


def parse_date_range(
    text: Any, default_year: int | None = None
) -> tuple[str | None, str | None]:
    """Parse human date ranges like 'Nov 11, 2026 - Jan 11, 2027' or 'Jan 8 - 9, 2027'."""
    if not text:
        return None, None
    clean = str(text)
    for dash in ("–", "—", "−"):
        clean = clean.replace(dash, "-")
    clean = re.sub(r"\s+", " ", clean).strip()
    if not clean:
        return None, None
    default_year = int(default_year or utc_now().year)

    parts = re.split(r"\s+(?:-|to)\s+", clean, maxsplit=1)
    if len(parts) == 1:
        # "Jan 8-9, 2027" (no spaces around the dash)
        match = re.match(r"^(.*?[A-Za-z].*?\d{1,2})\s*-\s*(\d{1,2}.*)$", clean)
        if match:
            parts = [match.group(1), match.group(2)]
        else:
            parts = [clean]
    if len(parts) == 1:
        one = _parse_md_fragment(parts[0], default_year)
        return ((one.isoformat(), one.isoformat()) if one else (None, None))

    left_raw, right_raw = parts[0].strip(), parts[1].strip()
    ly_match = re.search(r"\b(20\d{2})\b", left_raw)
    ry_match = re.search(r"\b(20\d{2})\b", right_raw)
    ly = int(ly_match.group(1)) if ly_match else None
    ry = int(ry_match.group(1)) if ry_match else None

    left = _parse_md_fragment(left_raw, ly or ry or default_year)
    if left is None:
        return None, None
    right_year = ry if ry is not None else (ly if ly is not None else default_year)
    right = _parse_md_fragment(right_raw, right_year, fallback_month=left.month)
    if right is None:
        return left.isoformat(), left.isoformat()
    if ly is None and ry is not None and left.month > right.month:
        try:
            left = left.replace(year=right.year - 1)
        except ValueError:
            pass
    if ry is None and right < left:
        try:
            right = right.replace(year=right.year + 1)
        except ValueError:
            pass
    if right < left:
        right = left
    return left.isoformat(), right.isoformat()


def _fmt_day(raw: str) -> str:
    d = date.fromisoformat(raw)
    return f"{d.strftime('%b')} {d.day}, {d.year}"


def _fmt_range(start: str | None, end: str | None) -> str:
    if not start and not end:
        return ""
    if start and end and start != end:
        try:
            d1, d2 = date.fromisoformat(start), date.fromisoformat(end)
            if d1.year == d2.year and d1.month == d2.month:
                return f"{d1.strftime('%b')} {d1.day} – {d2.day}, {d1.year}"
            if d1.year == d2.year:
                return f"{d1.strftime('%b')} {d1.day} – {d2.strftime('%b')} {d2.day}, {d1.year}"
            return f"{d1.strftime('%b')} {d1.day}, {d1.year} – {d2.strftime('%b')} {d2.day}, {d2.year}"
        except ValueError:
            return f"{start} – {end}"
    raw = start or end or ""
    try:
        return _fmt_day(raw)
    except ValueError:
        return raw


def _as_int(value: Any) -> int | None:
    if value is None or isinstance(value, bool):
        return None
    try:
        n = int(value)
    except (TypeError, ValueError):
        return None
    return n if n > 0 else None


def _team_text(team_min: int | None, team_max: int | None) -> str:
    lo = team_min if (team_min or 0) > 0 else 0
    hi = team_max if (team_max or 0) > 0 else 0
    if hi and lo > 1:
        return f"Teams of {lo}–{hi} members"
    if hi == 1 and lo <= 1:
        return "Solo only"
    if hi > 1 and lo <= 1:
        return f"Solo or teams of up to {hi} members"
    if hi:
        return f"Up to {hi} members"
    if lo == 1:
        return "Solo allowed"
    return ""


# --------------------------------------------------------------------------- #
# Country / location resolution (conservative, offline, no geocoding service)
# --------------------------------------------------------------------------- #
COUNTRY_ALIASES: dict[str, str] = {
    "india": "India", "bharat": "India",
    "united states": "United States", "united states of america": "United States",
    "usa": "United States",
    "canada": "Canada",
    "united kingdom": "United Kingdom", "great britain": "United Kingdom",
    "germany": "Germany", "france": "France", "vietnam": "Vietnam",
    "singapore": "Singapore", "australia": "Australia", "japan": "Japan",
    "china": "China", "south korea": "South Korea", "kenya": "Kenya",
    "nigeria": "Nigeria", "south africa": "South Africa", "brazil": "Brazil",
    "mexico": "Mexico", "switzerland": "Switzerland", "netherlands": "Netherlands",
    "spain": "Spain", "italy": "Italy", "poland": "Poland", "sweden": "Sweden",
    "indonesia": "Indonesia", "malaysia": "Malaysia", "philippines": "Philippines",
    "pakistan": "Pakistan", "bangladesh": "Bangladesh", "sri lanka": "Sri Lanka",
    "nepal": "Nepal", "united arab emirates": "United Arab Emirates",
    "saudi arabia": "Saudi Arabia", "turkey": "Turkey", "thailand": "Thailand",
    "taiwan": "Taiwan", "hong kong": "Hong Kong", "new zealand": "New Zealand",
    "ireland": "Ireland", "portugal": "Portugal", "belgium": "Belgium",
    "austria": "Austria", "czechia": "Czechia", "czech republic": "Czechia",
    "romania": "Romania", "ukraine": "Ukraine", "israel": "Israel",
    "egypt": "Egypt", "morocco": "Morocco", "ghana": "Ghana", "ethiopia": "Ethiopia",
    "argentina": "Argentina", "chile": "Chile", "colombia": "Colombia", "peru": "Peru",
}
SHORT_COUNTRY_CODES: dict[str, str] = {
    "in": "India", "ind": "India",
    "us": "United States", "usa": "United States",
    "uk": "United Kingdom", "uae": "United Arab Emirates",
}
_FULL_COUNTRY_LOOKUP: list[tuple[str, str]] = sorted(
    ((alias, canon) for alias, canon in COUNTRY_ALIASES.items() if len(alias) >= 4),
    key=lambda item: -len(item[0]),
)

INDIA_REGIONS: set[str] = {
    "andaman and nicobar islands", "andhra pradesh", "arunachal pradesh", "assam",
    "bihar", "chandigarh", "chhattisgarh", "dadra and nagar haveli", "daman and diu",
    "delhi", "goa", "gujarat", "haryana", "himachal pradesh", "jammu and kashmir",
    "jharkhand", "karnataka", "kerala", "ladakh", "lakshadweep", "madhya pradesh",
    "maharashtra", "manipur", "meghalaya", "mizoram", "nagaland", "odisha", "orissa",
    "puducherry", "punjab", "rajasthan", "sikkim", "tamil nadu", "telangana",
    "tripura", "uttar pradesh", "uttarakhand", "west bengal",
}
CANADA_REGIONS: set[str] = {
    "alberta", "british columbia", "manitoba", "new brunswick",
    "newfoundland and labrador", "nova scotia", "ontario", "prince edward island",
    "quebec", "saskatchewan", "northwest territories", "nunavut", "yukon",
}
US_STATES: set[str] = {
    "alabama", "alaska", "arizona", "arkansas", "california", "colorado",
    "connecticut", "delaware", "florida", "hawaii", "idaho", "illinois", "indiana",
    "iowa", "kansas", "kentucky", "louisiana", "maine", "maryland", "massachusetts",
    "michigan", "minnesota", "mississippi", "missouri", "montana", "nebraska",
    "nevada", "new hampshire", "new jersey", "new mexico", "new york",
    "north carolina", "north dakota", "ohio", "oklahoma", "oregon", "pennsylvania",
    "rhode island", "south carolina", "south dakota", "tennessee", "texas", "utah",
    "vermont", "virginia", "washington", "west virginia", "wisconsin", "wyoming",
    "district of columbia",
}
US_ABBR: set[str] = {
    "al", "ak", "az", "ar", "ca", "co", "ct", "de", "fl", "ga", "hi", "id", "il",
    "ia", "ks", "ky", "la", "me", "md", "ma", "mi", "mn", "ms", "mo", "mt", "ne",
    "nv", "nh", "nj", "nm", "ny", "nc", "nd", "oh", "ok", "or", "pa", "ri", "sc",
    "sd", "tn", "tx", "ut", "vt", "va", "wa", "wv", "wi", "wy", "dc",
}


def canonical_country(name: str | None) -> str:
    text = re.sub(r"\s+", " ", str(name or "").strip())
    if not text:
        return ""
    low = text.casefold().rstrip(".")
    if low in SHORT_COUNTRY_CODES:
        return SHORT_COUNTRY_CODES[low]
    return COUNTRY_ALIASES.get(low, text)


def _has_phrase(blob: str, phrase: str) -> bool:
    return re.search(r"(?<![a-z])" + re.escape(phrase) + r"(?![a-z])", blob) is not None


def resolve_country(
    *, city: str = "", region: str = "", country: str = "", location: str = ""
) -> str:
    """Best-effort country name from explicit fields or a location string.

    Only recognised country names, Indian states/UTs, Canadian provinces and
    US states/abbreviations are resolved; anything else stays empty (unknown).
    """
    if country:
        return canonical_country(country)
    fields = [city or "", region or "", location or ""]
    blob = ", ".join(fields).casefold()
    # 1) explicit country names / short codes as their own comma-separated token
    for field in fields:
        for token in re.split(r"[,/|()]+", field):
            code = token.strip().casefold().rstrip(".")
            if code in SHORT_COUNTRY_CODES:
                return SHORT_COUNTRY_CODES[code]
    for alias, canon in _FULL_COUNTRY_LOOKUP:
        if _has_phrase(blob, alias):
            return canon
    # 2) Canadian provinces, Indian states/UTs, US states / abbreviations
    for name in CANADA_REGIONS:
        if _has_phrase(blob, name):
            return "Canada"
    for name in INDIA_REGIONS:
        if _has_phrase(blob, name):
            return "India"
    for name in US_STATES:
        if _has_phrase(blob, name):
            return "United States"
    for field in (region or "", location or ""):
        for token in re.split(r"[,/|()]+", field):
            if token.strip().casefold() in US_ABBR:
                return "United States"
    return ""


def _join_location(parts: list[str]) -> str:
    out: list[str] = []
    seen: set[str] = set()
    for part in parts:
        text = _clean_text(part)
        key = text.casefold()
        if text and key not in seen:
            seen.add(key)
            out.append(text)
    return ", ".join(out)


# --------------------------------------------------------------------------- #
# Fee / cost detection from public page text (conservative)
# --------------------------------------------------------------------------- #
_FREE_FEE_PATTERNS: list[str] = [
    r"(?:registration|entry|participation)\s+fee\s*[:\-]?\s*(?:is\s+|are\s+)?(?:completely\s+)?(?:free|none|zero|nil|waived|not\s+required)(?![a-z])",
    r"(?:zero|no|nil)\s+(?:registration|entry|participation)\s+fee(?:s)?\b",
    r"\bregistration\s+(?:is\s+|are\s+)?(?:absolutely\s+|completely\s+)?free\b",
    r"\bfree\s+registration\b",
    r"\b(?:completely|totally|100%)\s+free\s+(?:for\s+)?(?:all\s+)?(?:participants|students|attendees|hackers)\b",
    r"\bfree\s+to\s+(?:participate|attend|enter|join|register)\b",
    r"\bno\s+(?:cost|charge|fee)\s+(?:to|for)\s+(?:participate|participating|register|registering|registration|attend|attending)\b",
    r"\bfree\s+(?:entry|admission|participation)\b",
]
_PAID_FEE_PATTERNS: list[str] = [
    r"(?:registration|entry|participation)\s+fee\s*[:\-]?\s*(?:is\s+|of\s+)?(₹|rs\.?|inr|\$|usd)\s*([\d,]+)",
    r"(₹|rs\.?|inr|\$|usd)\s*([\d,]+)\s*(?:registration|entry|participation)\s+fee\b",
    r"(?:registration|entry)\s+fee\s+of\s+(₹|rs\.?|inr|\$|usd)\s*([\d,]+)",
]


def _currency_info(symbol: str) -> tuple[str, str]:
    if "₹" in symbol or symbol.strip().casefold() in {"rs", "rs.", "inr"}:
        return "INR", "₹"
    return "USD", "$"


def scan_fee_text(text: str, label: str) -> tuple[str, str, str, float | None, str]:
    """Return (cost, cost_text, evidence, amount, currency) from page text."""
    compact = _clean_text(text)
    # Markdown bold/italics/code markers (e.g. "**Registration Fee:** Free") would
    # otherwise sit between the label and its value and hide explicit fees.
    compact = re.sub(r"\s+", " ", re.sub(r"[*_`]+", "", compact)).strip()
    if not compact:
        return "unknown", DEFAULT_COST_TEXT, "", None, ""
    free_match = None
    for pattern in _FREE_FEE_PATTERNS:
        free_match = re.search(pattern, compact, re.I)
        if free_match:
            break
    paid_match = None
    paid_groups: tuple[str, str] | None = None
    for pattern in _PAID_FEE_PATTERNS:
        match = re.search(pattern, compact, re.I)
        if match:
            paid_match = match
            paid_groups = (match.group(1), match.group(2))
            break
    if free_match and paid_match:
        return (
            "unknown",
            DEFAULT_COST_TEXT,
            "Fee wording looks mixed on the page — verify",
            None,
            "",
        )
    if paid_match and paid_groups:
        currency, symbol = _currency_info(paid_groups[0])
        try:
            amount = float(paid_groups[1].replace(",", ""))
        except ValueError:
            amount = 0.0
        evidence = _clean_text(
            compact[max(0, paid_match.start() - 30) : paid_match.end() + 50], limit=180
        )
        if amount <= 0:
            return (
                "free",
                f"Free registration — stated on {label} (verify)",
                evidence,
                None,
                "",
            )
        return (
            "paid",
            f"Paid registration — {symbol}{amount:,.0f} listed on {label} (verify)",
            evidence,
            amount,
            currency,
        )
    if free_match:
        evidence = _clean_text(
            compact[max(0, free_match.start() - 30) : free_match.end() + 50], limit=180
        )
        return (
            "free",
            f"Free registration — stated on {label} (verify)",
            evidence,
            None,
            "",
        )
    return "unknown", DEFAULT_COST_TEXT, "", None, ""


# --------------------------------------------------------------------------- #
# Devpost (public JSON API)
# --------------------------------------------------------------------------- #
def parse_devpost_payload(payload: Any, now: datetime | None = None) -> list[Hackathon]:
    now = now or utc_now()
    today = now.date().isoformat()
    rows = payload.get("hackathons") if isinstance(payload, dict) else payload
    if not isinstance(rows, list):
        return []
    out: list[Hackathon] = []
    seen: set[str] = set()
    for item in rows:
        if not isinstance(item, dict):
            continue
        title = _clean_text(item.get("title"))
        url = str(item.get("url") or "").strip()
        if not title or not url.startswith(("http://", "https://")):
            continue
        hid = str(item.get("id") or url).strip()
        record_id = f"devpost:{hid}"
        if record_id in seen:
            continue
        seen.add(record_id)

        loc_obj = item.get("displayed_location")
        loc_text = _clean_text(loc_obj.get("location") if isinstance(loc_obj, dict) else loc_obj)
        low_loc = loc_text.casefold()
        if re.match(r"^(online|virtual)\b", low_loc):
            mode = "online"
        elif "hybrid" in low_loc:
            mode = "hybrid"
        elif loc_text:
            mode = "offline"
        else:
            mode = "unknown"

        starts_at, ends_at = parse_date_range(
            item.get("submission_period_dates"), default_year=now.year
        )
        if ends_at and ends_at < today:
            continue

        themes: list[str] = []
        for theme in item.get("themes") or []:
            name = _clean_text(theme.get("name") if isinstance(theme, dict) else theme)
            if name and name not in themes:
                themes.append(name)

        prize_raw = _clean_text(item.get("prize_amount"))
        prize_text = ""
        if prize_raw:
            if re.search(r"[1-9]", prize_raw.replace(",", "")):
                prize_text = f"{prize_raw} total prize pool listed on Devpost (verify)"
            else:
                prize_text = "No cash prize listed on Devpost"

        city = region = country = ""
        if mode == "online":
            location = "Online"
        else:
            location = loc_text or "Location not stated — verify"
            country = resolve_country(location=loc_text)
            parts = [p.strip() for p in loc_text.split(",") if p.strip()]
            if len(parts) >= 2 and country:
                # Only treat the leading token as a city when a real country/region was found.
                if not country.casefold().startswith(parts[0].casefold()):
                    city = parts[0]
        invite_only = bool(item.get("invite_only"))
        caveats: list[str] = []
        if invite_only:
            caveats.append("Invite-only on Devpost — verify eligibility and how to get an invite")
        if mode in ("offline", "hybrid") and not country:
            caveats.append("Location country not stated on Devpost — verify travel before applying")
        if not ends_at:
            caveats.append("Submission dates not stated on Devpost — verify")

        out.append(
            Hackathon(
                id=record_id,
                source="devpost",
                title=title,
                org=_clean_text(item.get("organization_name")) or "Devpost host",
                url=url,
                apply_url=url,
                mode=mode,
                location=location,
                city=city,
                region=region,
                country=country,
                venue="" if mode == "online" else loc_text,
                starts_at=starts_at,
                ends_at=ends_at,
                date_text=_clean_text(item.get("submission_period_dates")) or _fmt_range(starts_at, ends_at),
                cost="unknown",
                cost_text=DEFAULT_COST_TEXT,
                prize_text=prize_text,
                themes=themes,
                description="",
                invite_only=invite_only,
                caveats=caveats,
                fetched_at=now.isoformat(),
            )
        )
    return out


def fetch_devpost(cfg: Config, now: datetime | None = None) -> list[Hackathon]:
    now = now or utc_now()
    pages = max(1, min(int(cfg.hackathons.devpost_pages), 20))
    out: list[Hackathon] = []
    seen: set[str] = set()
    for page in range(1, pages + 1):
        payload = fetch_json(
            DEVPOST_API.format(page=page), timeout=float(cfg.hackathons.timeout_seconds)
        )
        rows = payload.get("hackathons") if isinstance(payload, dict) else []
        if not rows:
            break
        for h in parse_devpost_payload(payload, now=now):
            if h.id not in seen:
                seen.add(h.id)
                out.append(h)
        meta = payload.get("meta") if isinstance(payload, dict) else {}
        total = int(meta.get("total_count") or 0) if isinstance(meta, dict) else 0
        if total and page * max(1, int(meta.get("per_page") or 9)) >= total:
            break
    return out


# --------------------------------------------------------------------------- #
# Devfolio (embedded __NEXT_DATA__ + selective detail pages)
# --------------------------------------------------------------------------- #
def extract_next_data(html_text: str) -> Any:
    match = re.search(
        r'<script id="__NEXT_DATA__"[^>]*>(.*?)</script>', html_text or "", re.S
    )
    if not match:
        return None
    try:
        return json.loads(match.group(1))
    except (json.JSONDecodeError, TypeError):
        return None


def _devfolio_themes(raw: Any) -> list[str]:
    out: list[str] = []
    for item in raw or []:
        if isinstance(item, dict):
            theme = item.get("theme") if isinstance(item.get("theme"), dict) else item
            name = _clean_text(theme.get("name"))
        else:
            name = _clean_text(item)
        if name and name not in out:
            out.append(name)
    return out


def _devfolio_listing_data(payload: Any) -> dict[str, Any]:
    if not isinstance(payload, dict):
        return {}
    if "open_hackathons" in payload or "upcoming_hackathons" in payload:
        return payload
    try:
        data = payload["props"]["pageProps"]["dehydratedState"]["queries"][0]["state"]["data"]
        return data if isinstance(data, dict) else {}
    except (KeyError, IndexError, TypeError):
        return {}


def parse_devfolio_listing(payload: Any, now: datetime | None = None) -> list[Hackathon]:
    now = now or utc_now()
    today = now.date().isoformat()
    data = _devfolio_listing_data(payload)
    out: list[Hackathon] = []
    seen: set[str] = set()
    for group in ("open_hackathons", "upcoming_hackathons"):
        rows = data.get(group)
        if not isinstance(rows, list):
            continue
        for item in rows:
            if not isinstance(item, dict):
                continue
            slug = _clean_text(item.get("slug"))
            name = _clean_text(item.get("name"))
            if not slug or not name:
                continue
            item_type = str(item.get("type") or "HACKATHON").strip().upper()
            if item_type and item_type != "HACKATHON":
                continue
            record_id = f"devfolio:{slug}"
            if record_id in seen:
                continue
            seen.add(record_id)
            starts_at = _iso_date(item.get("starts_at"))
            ends_at = _iso_date(item.get("ends_at"))
            if ends_at and ends_at < today:
                continue
            settings = item.get("settings") if isinstance(item.get("settings"), dict) else {}
            is_online = bool(item.get("is_online"))
            mode = "online" if is_online else "offline"
            url = DEVFOLIO_DETAIL.format(slug=slug)
            external = str(settings.get("external_apply_url") or "").strip()
            apply_url = external if external.startswith(("http://", "https://")) else url
            reg_deadline = _iso_date(settings.get("reg_ends_at"))
            out.append(
                Hackathon(
                    id=record_id,
                    source="devfolio",
                    title=name,
                    org="",
                    url=url,
                    apply_url=apply_url,
                    mode=mode,
                    location="Online" if is_online else "",
                    starts_at=starts_at,
                    ends_at=ends_at,
                    reg_deadline=reg_deadline,
                    date_text=_fmt_range(starts_at, ends_at),
                    cost="unknown",
                    cost_text=DEFAULT_COST_TEXT,
                    themes=_devfolio_themes(item.get("themes")),
                    description="",
                    caveats=[],
                    fetched_at=now.isoformat(),
                )
            )
    return out


def _venue_from_description(desc: str) -> str:
    """Pick an explicitly labelled venue sentence from a description (never guesses)."""
    compact = _clean_text(re.sub(r"[*_`#]+", "", desc or ""))
    match = re.search(
        r"(?i)\b(?:final|event|in-person|offline)?\s*venue\s*[:\-]\s*(.+?)"
        r"(?=\s+(?:Final|Event|Team|Registration|Application|Website|Dates|Duration|Mode|Prize)\b|\s*[|;]|$)",
        compact,
    )
    return _clean_text(match.group(1), limit=160).strip(" -–—,;") if match else ""


def _desc_says_hybrid(desc: str) -> bool:
    compact = _clean_text(re.sub(r"[*_`#]+", "", desc or ""))
    return bool(
        re.search(
            r"(?i)online\s+(?:preliminary|prelims?|first\s+round|round\s*1|qualifier)[^.]{0,80}\boffline\b"
            r"|\boffline\s+final[^.]{0,80}\bonline\s+(?:preliminary|prelims?|round\s*1)\b",
            compact,
        )
    )


def parse_devfolio_detail(payload: Any) -> dict[str, Any]:
    """Extract location, fee, team size and description facts from a Devfolio detail page."""
    if not isinstance(payload, dict):
        return {}
    hackathon = payload
    if "props" in payload:
        try:
            hackathon = payload["props"]["pageProps"]["hackathon"]
        except (KeyError, TypeError):
            return {}
    if not isinstance(hackathon, dict) or not hackathon:
        return {}
    settings = hackathon.get("settings") if isinstance(hackathon.get("settings"), dict) else {}
    raw_desc = str(hackathon.get("desc") or "")
    faq_answers: list[str] = []
    for faq in hackathon.get("faqs") or []:
        if isinstance(faq, dict):
            answer = _clean_text(faq.get("answer"))
            if answer:
                faq_answers.append(answer)
    fee_text = " ".join([raw_desc, " ".join(faq_answers), str(hackathon.get("tagline") or "")])
    cost, cost_text, evidence, amount, currency = scan_fee_text(fee_text, "Devfolio")
    external = str(settings.get("external_apply_url") or "").strip()
    return {
        "city": _clean_text(hackathon.get("city")),
        "country": canonical_country(_clean_text(hackathon.get("country"))),
        "location": _clean_text(hackathon.get("location")),
        "is_online": bool(hackathon.get("is_online")),
        "is_hybrid": bool(settings.get("is_hybrid"))
        or str(hackathon.get("mode") or "").strip().casefold() == "hybrid",
        "desc_hybrid": _desc_says_hybrid(raw_desc),
        "venue_hint": _venue_from_description(raw_desc),
        "team_min": hackathon.get("team_min"),
        "team_max": hackathon.get("team_max"),
        "desc": _clean_text(raw_desc, limit=900),
        "tagline": _clean_text(hackathon.get("tagline")),
        "themes": _devfolio_themes(hackathon.get("themes")),
        "cost": cost,
        "cost_text": cost_text,
        "cost_evidence": evidence,
        "fee_amount": amount,
        "fee_currency": currency,
        "external_apply_url": external if external.startswith(("http://", "https://")) else "",
    }


def _apply_devfolio_detail(h: Hackathon, info: dict[str, Any]) -> None:
    if not info:
        if not any("detail page" in c.casefold() for c in h.caveats):
            h.caveats.append("Devfolio detail page could not be loaded — verify location, fee and dates")
        return
    if info.get("is_hybrid") or info.get("desc_hybrid"):
        h.mode = "hybrid"
    elif info.get("is_online"):
        h.mode = "online"
    elif h.mode == "online":
        h.mode = "offline"

    venue_hint = info.get("venue_hint") or ""
    h.city = info.get("city") or h.city
    h.venue = info.get("location") or venue_hint or ""
    h.country = (
        info.get("country")
        or resolve_country(region=h.region, location=info.get("location") or venue_hint, city=h.city)
        or h.country
    )
    if h.mode == "online":
        h.location = "Online"
        h.city = h.region = h.country = ""
        h.venue = ""
    else:
        if h.city or h.region:
            h.location = _join_location([h.city, h.region, h.country])
        elif info.get("location"):
            h.location = _clean_text(info.get("location"))
        elif venue_hint:
            h.location = _join_location([
                venue_hint,
                "" if h.country.casefold() in venue_hint.casefold() else h.country,
            ])
        elif h.country:
            h.location = h.country
        else:
            h.location = ""
    if info.get("desc"):
        h.description = info["desc"]
    elif info.get("tagline"):
        h.description = info["tagline"]
    merged_themes = list(h.themes)
    for theme in info.get("themes") or []:
        if theme and theme not in merged_themes:
            merged_themes.append(theme)
    h.themes = merged_themes
    team_min, team_max = _as_int(info.get("team_min")), _as_int(info.get("team_max"))
    if team_min is not None:
        h.team_min = team_min
    if team_max is not None:
        h.team_max = team_max
    if team_min is not None and team_max is not None:
        h.team_text = f"Teams of {team_min}–{team_max} members"
    elif team_min is not None and team_min > 1:
        h.team_text = f"Teams of at least {team_min} members"
    elif team_max is not None:
        h.team_text = f"Up to {team_max} members"
    if info.get("cost") and info["cost"] != "unknown":
        h.cost = info["cost"]
        h.cost_text = info["cost_text"]
        h.cost_evidence = info.get("cost_evidence") or ""
        h.fee_amount = info.get("fee_amount")
        h.fee_currency = info.get("fee_currency") or ""
    if info.get("external_apply_url"):
        h.apply_url = info["external_apply_url"]
    if h.mode in ("offline", "hybrid"):
        if not h.location and not h.country:
            h.caveats.append("Location not stated on Devfolio — verify before applying")
        elif not h.country:
            h.caveats.append("Location country not stated on Devfolio — verify travel before applying")


def fetch_devfolio_detail(url: str, cfg: Config) -> dict[str, Any]:
    html_text = fetch_text(
        url,
        headers={"Accept": "text/html,application/xhtml+xml;q=0.9,*/*;q=0.8"},
        timeout=min(float(cfg.hackathons.timeout_seconds), 20.0),
    )
    payload = extract_next_data(html_text)
    return parse_devfolio_detail(payload) if payload is not None else {}


def fetch_devfolio(cfg: Config, now: datetime | None = None) -> list[Hackathon]:
    now = now or utc_now()
    html_text = fetch_text(
        DEVFOLIO_LISTING,
        headers={"Accept": "text/html,application/xhtml+xml;q=0.9,*/*;q=0.8"},
        timeout=float(cfg.hackathons.timeout_seconds),
    )
    payload = extract_next_data(html_text)
    if payload is None:
        raise HttpError("Devfolio listing did not include __NEXT_DATA__", url=DEVFOLIO_LISTING)
    items = parse_devfolio_listing(payload, now=now)
    limit = max(0, int(cfg.hackathons.devfolio_detail_limit))
    if limit and items:
        # Prefer in-person/hybrid events because location + fee matter most there.
        targets = sorted(items, key=lambda h: 0 if h.mode in ("offline", "hybrid") else 1)[:limit]
        with ThreadPoolExecutor(max_workers=4) as pool:
            futures = {pool.submit(fetch_devfolio_detail, h.url, cfg): h for h in targets}
            for future in as_completed(futures):
                h = futures[future]
                try:
                    info = future.result()
                except Exception as exc:  # noqa: BLE001 - one detail page must not break source
                    log.debug("Devfolio detail failed for %s: %s", h.url, exc)
                    info = {}
                _apply_devfolio_detail(h, info)
    return items


# --------------------------------------------------------------------------- #
# MLH (season Markdown table + small per-event .md detail)
# --------------------------------------------------------------------------- #
def mlh_season_for(now: datetime | None = None) -> int:
    now = now or utc_now()
    return now.year + 1 if now.month >= 8 else now.year


def _mlh_mode(format_text: str) -> str:
    low = format_text.strip().casefold()
    if not low:
        return "unknown"
    if "hybrid" in low:
        return "hybrid"
    if any(k in low for k in ("digital", "virtual", "online", "remote")):
        return "online"
    if any(k in low for k in ("in person", "in-person", "physical", "onsite", "on-site")):
        return "offline"
    return "unknown"


def _split_city_region(location: str) -> tuple[str, str]:
    parts = [p.strip() for p in location.split(",") if p.strip()]
    if len(parts) >= 2:
        return parts[0], parts[1]
    if len(parts) == 1:
        return "", parts[0]
    return "", ""


def parse_mlh_listing(
    markdown_text: str, season_year: int, now: datetime | None = None
) -> list[Hackathon]:
    now = now or utc_now()
    today = now.date().isoformat()
    out: list[Hackathon] = []
    seen: set[str] = set()
    in_upcoming = False
    for raw_line in (markdown_text or "").splitlines():
        line = raw_line.strip()
        if line.startswith("## "):
            in_upcoming = "upcoming" in line.casefold()
            continue
        if not in_upcoming or not line.startswith("|"):
            continue
        cells = [c.strip() for c in line.strip("|").split("|")]
        if len(cells) < 4:
            continue
        if cells[0].casefold() == "event" or re.fullmatch(r"[\s:\-]+", cells[0]):
            continue
        title, link = "", ""
        match = re.match(r"^\[([^\]]+)\]\(([^)]+)\)", cells[0])
        if match:
            title, link = _clean_text(match.group(1)), match.group(2).strip()
        else:
            title = _clean_text(cells[0])
        if not title:
            continue
        slug_match = re.search(r"/events/([^/?#]+?)(?:\.md)?(?:[?#].*)?$", link)
        slug = slug_match.group(1) if slug_match else re.sub(r"[^a-z0-9]+", "-", title.casefold()).strip("-")
        if not slug:
            continue
        record_id = f"mlh:{slug}"
        if record_id in seen:
            continue
        seen.add(record_id)

        dates_text = _clean_text(cells[1])
        starts_at, ends_at = parse_date_range(dates_text, default_year=season_year)
        if ends_at and ends_at < today:
            continue
        location_text = _clean_text(cells[2])
        format_text = _clean_text(cells[3])
        mode = _mlh_mode(format_text)
        if mode == "unknown" and location_text.casefold() in {"online", "virtual", "digital"}:
            mode = "online"
        city = region = country = venue = ""
        location = "Online" if mode == "online" else location_text
        if mode in ("offline", "hybrid", "unknown") and location_text:
            city, region = _split_city_region(location_text)
            country = resolve_country(city=city, region=region, location=location_text)
            venue = location_text
        caveats: list[str] = []
        if mode in ("offline", "hybrid") and not country:
            caveats.append("Location country not stated on MLH — verify travel before applying")
        if mode == "unknown":
            caveats.append("Format not stated on MLH — verify whether it is online or in person")
        platform_url = MLH_EVENT_URL.format(slug=slug)
        detail_url = link if link.endswith(".md") else (platform_url + ".md")
        out.append(
            Hackathon(
                id=record_id,
                source="mlh",
                title=title,
                org=f"MLH season {season_year}",
                url=platform_url,
                apply_url=platform_url,
                mode=mode,
                location=location,
                city=city,
                region=region,
                country=country,
                venue=venue,
                starts_at=starts_at,
                ends_at=ends_at,
                date_text=dates_text,
                cost="unknown",
                cost_text=DEFAULT_COST_TEXT,
                themes=[],
                description="",
                caveats=caveats,
                fetched_at=now.isoformat(),
                # temporary private hints are attached by fetch_mlh, not serialised
            )
        )
        setattr(out[-1], "_detail_url", detail_url)
    return out


def parse_mlh_detail(markdown_text: str) -> dict[str, Any]:
    info: dict[str, Any] = {"apply_url": "", "prize_categories": []}
    text = markdown_text or ""
    for match in re.finditer(
        r"^\s*[-*]\s*\*\*(Dates|Location|Format):\*\*\s*(.+)$", text, re.M
    ):
        key = match.group(1).casefold()
        value = _clean_text(match.group(2))
        if value:
            info[f"{key}_text"] = value
    links = re.findall(r"\[([^\]]+)\]\((https?://[^)\s]+)\)", text)
    fallback = ""
    for label, url in links:
        low = label.casefold()
        if "mlh.com" in url.casefold():
            continue
        if any(k in low for k in ("registration", "register", "check-in", "apply", "sign up", "signup")):
            info["apply_url"] = url
            break
        if not fallback and any(k in low for k in ("event website", "website", "official")):
            fallback = url
    if not info["apply_url"]:
        info["apply_url"] = fallback
    categories: list[str] = []
    in_categories = False
    for raw_line in text.splitlines():
        line = raw_line.strip()
        if line.startswith("## "):
            in_categories = "prize categories" in line.casefold()
            continue
        if in_categories:
            match = re.match(r"^[-*]\s+\[([^\]]+)\]\(", line)
            if match:
                name = _clean_text(match.group(1))
                if name and name not in categories:
                    categories.append(name)
    info["prize_categories"] = categories
    cost, cost_text, evidence, amount, currency = scan_fee_text(text, "MLH")
    if cost != "unknown":
        info.update(
            {
                "cost": cost,
                "cost_text": cost_text,
                "cost_evidence": evidence,
                "fee_amount": amount,
                "fee_currency": currency,
            }
        )
    return info


def _apply_mlh_detail(h: Hackathon, info: dict[str, Any]) -> None:
    if not info:
        return
    if info.get("apply_url"):
        h.apply_url = info["apply_url"]
    format_text = info.get("format_text") or ""
    if format_text:
        detail_mode = _mlh_mode(format_text)
        if detail_mode != "unknown":
            h.mode = detail_mode
    location_text = info.get("location_text") or ""
    if h.mode == "online":
        h.location = "Online"
        h.city = h.region = h.country = h.venue = ""
    elif location_text:
        h.city, h.region = _split_city_region(location_text)
        h.country = resolve_country(city=h.city, region=h.region, location=location_text) or h.country
        h.venue = location_text
        h.location = _join_location([h.city, h.region, h.country]) or location_text
    dates_text = info.get("dates_text") or ""
    if dates_text:
        fallback_year = int(str(h.starts_at or h.ends_at or "")[:4] or utc_now().year)
        starts_at, ends_at = parse_date_range(dates_text, default_year=fallback_year)
        if starts_at and ends_at:
            h.starts_at, h.ends_at = starts_at, ends_at
    categories = info.get("prize_categories") or []
    if categories:
        extra = "Prize categories: " + ", ".join(categories)
        h.description = (h.description + " " + extra).strip() if h.description else extra
        h.prize_text = f"{len(categories)} prize categories listed on MLH (verify)"
    if info.get("cost") and info["cost"] != "unknown":
        h.cost = info["cost"]
        h.cost_text = info["cost_text"]
        h.cost_evidence = info.get("cost_evidence") or ""
        h.fee_amount = info.get("fee_amount")
        h.fee_currency = info.get("fee_currency") or ""
    if dates_text and h.starts_at and h.ends_at:
        h.date_text = _fmt_range(h.starts_at, h.ends_at)
    # The detail page can resolve caveats the listing did not answer.
    h.caveats = [
        c for c in h.caveats
        if "Format not stated on MLH" not in c
        and not (h.country and "Location country not stated on MLH" in c)
    ]
    if h.mode in ("offline", "hybrid"):
        if not h.location:
            h.location = "Location not stated — verify"
        elif not h.country and not any("Location country not stated" in c for c in h.caveats):
            h.caveats.append("Location country not stated on MLH — verify travel before applying")


def fetch_mlh_detail(url: str, cfg: Config) -> dict[str, Any]:
    detail_url = url if url.endswith(".md") else url + ".md"
    text = fetch_text(
        detail_url,
        headers={"Accept": "text/markdown,text/plain;q=0.9,*/*;q=0.8"},
        timeout=min(float(cfg.hackathons.timeout_seconds), 20.0),
    )
    return parse_mlh_detail(text)


def fetch_mlh(cfg: Config, now: datetime | None = None) -> list[Hackathon]:
    now = now or utc_now()
    season_text = (cfg.hackathons.mlh_season or "").strip()
    season_year = int(season_text) if season_text.isdigit() else mlh_season_for(now)
    markdown_text = fetch_text(
        MLH_SEASON_URL.format(season=season_year),
        headers={"Accept": "text/markdown,text/plain;q=0.9,*/*;q=0.8"},
        timeout=float(cfg.hackathons.timeout_seconds),
    )
    items = parse_mlh_listing(markdown_text, season_year, now=now)
    limit = max(0, int(cfg.hackathons.mlh_detail_limit))
    if limit and items:
        # Enrich in-person/hybrid events first (registration link, prize categories, fee wording).
        targets = sorted(
            items,
            key=lambda h: (0 if h.country and h.country.casefold() == canonical_country(cfg.hackathons.home_country).casefold() else 1, 0 if h.mode in ("offline", "hybrid") else 1),
        )[:limit]
        with ThreadPoolExecutor(max_workers=6) as pool:
            futures = {pool.submit(fetch_mlh_detail, getattr(h, "_detail_url", h.url + ".md"), cfg): h for h in targets}
            for future in as_completed(futures):
                h = futures[future]
                try:
                    info = future.result()
                except Exception as exc:  # noqa: BLE001 - optional enrichment
                    log.debug("MLH detail failed for %s: %s", h.url, exc)
                    info = {}
                _apply_mlh_detail(h, info)
    for h in items:
        if hasattr(h, "_detail_url"):
            try:
                delattr(h, "_detail_url")
            except AttributeError:
                pass
    return items


# --------------------------------------------------------------------------- #
# Unstop (public JSON API)
# --------------------------------------------------------------------------- #
def _unstop_prize_text(prizes: Any) -> str:
    if not isinstance(prizes, list) or not prizes:
        return ""
    cash_total = 0.0
    currencies: set[str] = set()
    others: list[str] = []
    for prize in prizes:
        if not isinstance(prize, dict):
            continue
        try:
            cash = float(prize.get("cash") or 0)
        except (TypeError, ValueError):
            cash = 0.0
        if cash > 0:
            cash_total += cash
            currencies.add(str(prize.get("currencyCode") or prize.get("currency") or "").strip().upper())
        other = _clean_text(prize.get("others"))
        if other:
            others.append(other)
        if prize.get("pre_placement_internship") or prize.get("pre_placement_opportunity"):
            others.append("internship/placement opportunity mentioned")
    if cash_total > 0:
        if currencies <= {"INR", ""}:
            text = f"Cash prizes ₹{cash_total:,.0f} listed on Unstop (verify)"
        elif currencies <= {"USD", ""}:
            text = f"Cash prizes ${cash_total:,.0f} listed on Unstop (verify)"
        else:
            text = f"Cash and other prizes listed on Unstop ({cash_total:,.0f} total cash, verify currency)"
        return text
    if others:
        unique = list(dict.fromkeys(others))
        return "Other prizes listed: " + _clean_text("; ".join(unique), limit=180)
    return ""


def _unstop_eligible_filters(filters: Any) -> list[str]:
    names: list[str] = []
    for flt in filters or []:
        if not isinstance(flt, dict):
            continue
        if str(flt.get("type") or "").casefold() != "eligible":
            continue
        name = _clean_text(flt.get("name"))
        if name and name.casefold() != "all" and name not in names:
            names.append(name)
    return names


def parse_unstop_payload(payload: Any, now: datetime | None = None) -> list[Hackathon]:
    now = now or utc_now()
    today = now.date().isoformat()
    rows: Any = payload
    if isinstance(payload, dict):
        data = payload.get("data")
        rows = data.get("data") if isinstance(data, dict) else []
    if not isinstance(rows, list):
        return []
    out: list[Hackathon] = []
    seen: set[str] = set()
    for x in rows:
        if not isinstance(x, dict):
            continue
        title = _clean_text(x.get("title"))
        raw_id = str(x.get("id") or "").strip()
        if not title or not raw_id:
            continue
        record_id = f"unstop:{raw_id}"
        if record_id in seen:
            continue
        seen.add(record_id)

        starts_at = _iso_date(x.get("start_date"))
        ends_at = _iso_date(x.get("end_date"))
        req = x.get("regnRequirements") if isinstance(x.get("regnRequirements"), dict) else {}
        reg_deadline = _iso_date(req.get("end_regn_dt"))
        if ends_at and ends_at < today:
            continue
        if reg_deadline and reg_deadline < today:
            continue

        region_raw = str(x.get("region") or "").strip().casefold()
        if region_raw == "online":
            mode = "online"
        elif region_raw == "offline":
            mode = "offline"
        elif region_raw == "hybrid":
            mode = "hybrid"
        else:
            mode = "unknown"

        addr = x.get("address_with_country_logo") if isinstance(x.get("address_with_country_logo"), dict) else {}
        country_obj = addr.get("country") if isinstance(addr.get("country"), dict) else {}
        city = _clean_text(addr.get("city")) if mode != "online" else ""
        region = _clean_text(addr.get("state")) if mode != "online" else ""
        explicit_country = _clean_text(country_obj.get("name")) if mode != "online" else ""
        venue = _clean_text(addr.get("address")) if mode != "online" else ""
        country = resolve_country(
            city=city, region=region, country=explicit_country,
            location=" ".join(x for x in (venue, city, region) if x),
        ) if mode != "online" else ""
        if mode == "online":
            location = "Online"
        elif city or region or country:
            location = _join_location([city, region, country])
        elif venue:
            location = venue
        else:
            location = "Location not stated — verify"

        # Cost: derive from Unstop's payment services / isPaid flag (conservative wording).
        services = x.get("payment_services") if isinstance(x.get("payment_services"), list) else []
        amounts: list[float] = []
        for svc in services:
            if not isinstance(svc, dict):
                continue
            try:
                amount = float(svc.get("amount") or 0)
            except (TypeError, ValueError):
                amount = 0.0
            if amount > 0:
                amounts.append(amount)
        is_paid = bool(x.get("isPaid"))
        caveats: list[str] = []
        fee_amount: float | None = None
        fee_currency = ""
        if amounts:
            fee_amount = max(amounts)
            fee_currency = "INR"
            cost = "paid"
            cost_text = f"Paid registration — ₹{fee_amount:,.0f} listed on Unstop (verify at checkout)"
            cost_evidence = "Unstop payment_services amount=" + ", ".join(f"{a:g}" for a in sorted(set(amounts)))
            caveats.append("Unstop shows a payment amount; currency is assumed INR — verify fee and refund terms before paying")
            if len(set(amounts)) > 1:
                caveats.append("Multiple Unstop payment amounts are listed — verify which one applies to you")
        elif is_paid:
            cost = "paid"
            cost_text = "Paid — Unstop marks this listing as paid (amount not stated; verify)"
            cost_evidence = "Unstop isPaid=true without a payment amount"
            caveats.append("Unstop marks this listing as paid; check the amount and what it covers before paying")
        else:
            cost = "free"
            cost_text = "Free registration — Unstop lists no payment required (verify at checkout)"
            cost_evidence = "Unstop isPaid=false with no payment_services"
            caveats.append("Unstop lists no registration payment; travel, food or stay costs may still apply")

        reg_open = x.get("regn_open")
        if reg_open in (0, False, "0"):
            caveats.append("Unstop shows registration as not open yet — verify dates")
        elif reg_deadline is None:
            caveats.append("Registration deadline not stated on Unstop — verify")
        if mode in ("offline", "hybrid") and not (city or region or country or venue):
            caveats.append("Location not stated on Unstop — verify before applying")
        elif mode in ("offline", "hybrid") and not country:
            caveats.append("Location country not stated on Unstop — verify travel before applying")

        eligible_filters = _unstop_eligible_filters(x.get("filters"))
        if eligible_filters:
            lowered = " ".join(eligible_filters).casefold()
            if "postgraduate" in lowered and not any(
                k in lowered for k in ("engineering", "undergraduate", "all")
            ):
                caveats.append("Unstop eligibility filters mention postgraduate students — verify you qualify")

        org = ""
        org_obj = x.get("organisation")
        if isinstance(org_obj, dict):
            org = _clean_text(org_obj.get("name"))
        elif org_obj:
            org = _clean_text(org_obj)

        skills: list[str] = []
        for skill in x.get("required_skills") or []:
            name = _clean_text(skill.get("skill") if isinstance(skill, dict) else skill)
            if name and name not in skills:
                skills.append(name)
        themes: list[str] = []
        raw_tags = x.get("tags")
        if isinstance(raw_tags, str):
            raw_tags = [raw_tags]
        for tag in raw_tags or []:
            name = _clean_text(tag.get("name") if isinstance(tag, dict) else tag)
            if name and name not in themes:
                themes.append(name)

        team_text = ""
        min_team = req.get("min_team_size")
        max_team = req.get("max_team_size")
        try:
            min_n, max_n = int(min_team or 0), int(max_team or 0)
        except (TypeError, ValueError):
            min_n, max_n = 0, 0
        if max_n > 0:
            team_text = f"Teams of {min_n}–{max_n}" if min_n > 0 else f"Up to {max_n} members"
        team_min = min_n if min_n > 0 else None
        team_max = max_n if max_n > 0 else None

        seo_url = str(x.get("seo_url") or "").strip()
        public_url = str(x.get("public_url") or "").strip()
        url = seo_url or (f"https://unstop.com/{public_url.lstrip('/')}" if public_url else "")
        if not url:
            url = str(x.get("short_url") or "").strip()
        if not url:
            continue

        out.append(
            Hackathon(
                id=record_id,
                source="unstop",
                title=title,
                org=org or "Unstop host",
                url=url,
                apply_url=url,
                mode=mode,
                location=location,
                city=city,
                region=region,
                country=country,
                venue=venue,
                starts_at=starts_at,
                ends_at=ends_at,
                reg_deadline=reg_deadline,
                date_text=_fmt_range(starts_at, ends_at),
                cost=cost,
                cost_text=cost_text,
                cost_evidence=cost_evidence,
                fee_amount=fee_amount,
                fee_currency=fee_currency,
                prize_text=_unstop_prize_text(x.get("prizes")),
                themes=themes,
                skills=skills,
                team_text=team_text,
                team_min=team_min,
                team_max=team_max,
                eligibility_text=", ".join(eligible_filters[:6]),
                description=_clean_text(x.get("details"), limit=900),
                caveats=caveats,
                fetched_at=now.isoformat(),
            )
        )
    return out


def fetch_unstop(cfg: Config, now: datetime | None = None) -> list[Hackathon]:
    now = now or utc_now()
    pages = max(1, min(int(cfg.hackathons.unstop_pages), 10))
    out: list[Hackathon] = []
    seen: set[str] = set()
    for page in range(1, pages + 1):
        payload = fetch_json(
            UNSTOP_API.format(page=page), timeout=float(cfg.hackathons.timeout_seconds)
        )
        rows: Any = payload
        if isinstance(payload, dict):
            data = payload.get("data")
            rows = data.get("data") if isinstance(data, dict) else []
        if not rows:
            break
        for h in parse_unstop_payload(payload, now=now):
            if h.id not in seen:
                seen.add(h.id)
                out.append(h)
    return out


# --------------------------------------------------------------------------- #
# DoraHacks (public JSON hub API)
# --------------------------------------------------------------------------- #
def parse_dorahacks_payload(payload: Any, now: datetime | None = None) -> list[Hackathon]:
    now = now or utc_now()
    today = now.date().isoformat()
    rows = payload.get("results") if isinstance(payload, dict) else payload
    if not isinstance(rows, list):
        return []
    out: list[Hackathon] = []
    seen: set[str] = set()
    for x in rows:
        if not isinstance(x, dict):
            continue
        if x.get("visibility") not in (0, None):
            continue
        if x.get("winner_announced"):
            continue
        title = _clean_text(x.get("title"))
        uname = _clean_text(x.get("uname")) or str(x.get("id") or "").strip()
        raw_id = str(x.get("id") or uname).strip()
        if not title or not raw_id:
            continue
        record_id = f"dorahacks:{raw_id}"
        if record_id in seen:
            continue
        seen.add(record_id)

        starts_at = _epoch_date(x.get("timeline_start"))
        ends_at = _epoch_date(x.get("timeline_end"))
        reg_deadline = _epoch_date(x.get("timeline_pre_register"))
        if ends_at and ends_at < today:
            continue
        if reg_deadline and reg_deadline < today:
            continue

        venue_form = _clean_text(x.get("venue_form")).casefold()
        if venue_form in ("virtual", "online"):
            mode = "online"
        elif venue_form in ("irl", "in-person", "in person", "offline"):
            mode = "offline"
        elif venue_form == "hybrid":
            mode = "hybrid"
        elif venue_form:
            mode = "unknown"
        else:
            mode = "unknown"

        venue_name_raw = _clean_text(x.get("venue_name"))
        if venue_name_raw.casefold() in {"to be announced", "to be announced.", "tba", "tbd"}:
            venue_name_raw = ""
        venue_address = _clean_text(x.get("venue_address"))
        city = region = country = venue = ""
        caveats: list[str] = []
        if mode == "online":
            location = "Online"
        else:
            country_id = x.get("venue_country_id")
            if country_id == 95:
                country = "India"
            country = resolve_country(
                location=" ".join(p for p in (venue_name_raw, venue_address) if p)
            ) or country
            venue = venue_address or venue_name_raw
            if venue_name_raw:
                location = _join_location(
                    [venue_name_raw, country] if country and country.casefold() not in venue_name_raw.casefold() else [venue_name_raw]
                )
            elif country:
                location = country
            elif venue_address:
                location = venue_address
            else:
                location = "Location not stated — verify"
            if mode in ("offline", "hybrid") and not (country or venue_name_raw or venue_address):
                caveats.append("Location not stated on DoraHacks — verify before applying")
            elif mode in ("offline", "hybrid") and not country:
                caveats.append("Location country not stated on DoraHacks — verify travel before applying")

        try:
            bonus_price = float(x.get("bonus_price") or 0)
        except (TypeError, ValueError):
            bonus_price = 0.0
        bonus_token = _clean_text(x.get("bonus_token"))
        if bonus_price > 0:
            token = f" {bonus_token}" if bonus_token else ""
            prize_text = f"{bonus_price:,.0f}{token} prize/bonus pool listed on DoraHacks (verify)"
        else:
            prize_text = "No prize/bonus listed on DoraHacks"
        themes: list[str] = []
        for field in (x.get("tags"), x.get("ecosystem")):
            if isinstance(field, str):
                values = field.split(",")
            elif isinstance(field, list):
                values = field
            else:
                values = []
            for value in values:
                name = _clean_text(value)
                if name and name not in themes:
                    themes.append(name)

        owner = x.get("owner") if isinstance(x.get("owner"), dict) else {}
        url = DORAHACKS_EVENT_URL.format(uname=uname)
        description = _clean_text(x.get("bonus_description"), limit=900)
        out.append(
            Hackathon(
                id=record_id,
                source="dorahacks",
                title=title,
                org=_clean_text(owner.get("name")) or "DoraHacks host",
                url=url,
                apply_url=url,
                mode=mode,
                location=location,
                city=city,
                region=region,
                country=country,
                venue=venue,
                starts_at=starts_at,
                ends_at=ends_at,
                reg_deadline=reg_deadline,
                date_text=_fmt_range(starts_at, ends_at),
                cost="unknown",
                cost_text=DEFAULT_COST_TEXT,
                prize_text=prize_text,
                themes=themes,
                description=description,
                caveats=caveats,
                fetched_at=now.isoformat(),
            )
        )
    return out


def fetch_dorahacks(cfg: Config, now: datetime | None = None) -> list[Hackathon]:
    now = now or utc_now()
    pages = max(1, min(int(cfg.hackathons.dorahacks_pages), 10))
    out: list[Hackathon] = []
    seen: set[str] = set()
    for page in range(1, pages + 1):
        payload = fetch_json(
            DORAHACKS_API.format(page=page),
            headers={"Referer": "https://dorahacks.io/hackathon"},
            timeout=float(cfg.hackathons.timeout_seconds),
        )
        rows = payload.get("results") if isinstance(payload, dict) else None
        if not rows:
            break
        for h in parse_dorahacks_payload(payload, now=now):
            if h.id not in seen:
                seen.add(h.id)
                out.append(h)
    return out


# --------------------------------------------------------------------------- #
# HackerEarth (public compete-listing JSON; the feed mixes hackathons with
# hiring/college/competitive rows, so only type == "Hackathon" is kept)
# --------------------------------------------------------------------------- #
def parse_hackerearth_payload(payload: Any, now: datetime | None = None) -> list[Hackathon]:
    now = now or utc_now()
    today = now.date().isoformat()
    rows = payload.get("data") if isinstance(payload, dict) else payload
    if not isinstance(rows, list):
        return []
    out: list[Hackathon] = []
    seen: set[str] = set()
    for x in rows:
        if not isinstance(x, dict):
            continue
        if str(x.get("type") or "").strip().casefold() != "hackathon":
            continue
        title = _clean_text(x.get("title"))
        slug = _clean_text(x.get("slug"))
        url = str(x.get("url") or "").strip()
        if not url.startswith(("http://", "https://")) and slug:
            url = HACKEREARTH_PAGE_URL.format(slug=slug)
        if not title or not url.startswith(("http://", "https://")):
            continue
        raw_id = slug or str(x.get("id") or url).strip()
        record_id = f"hackerearth:{raw_id}"
        if record_id in seen:
            continue
        seen.add(record_id)
        starts_at = _iso_date(x.get("start"))
        ends_at = _iso_date(x.get("end"))
        if ends_at and ends_at < today:
            continue
        team_min = _as_int(x.get("min_team_size"))
        team_max = _as_int(x.get("max_team_size"))
        caveats = ["Format and location not stated on HackerEarth — verify whether it is online or in person"]
        if not ends_at:
            caveats.append("Closing date not stated on HackerEarth — verify")
        out.append(
            Hackathon(
                id=record_id,
                source="hackerearth",
                title=title,
                org=_clean_text(x.get("company_name")) or "HackerEarth host",
                url=url,
                apply_url=url,
                mode="unknown",
                location="",
                city="",
                region="",
                country="",
                venue="",
                starts_at=starts_at,
                ends_at=ends_at,
                date_text=_fmt_range(starts_at, ends_at),
                cost="unknown",
                cost_text=DEFAULT_COST_TEXT,
                prize_text="",
                themes=[],
                skills=[],
                team_text=_team_text(team_min, team_max),
                team_min=team_min,
                team_max=team_max,
                eligibility_text="",
                description="",
                caveats=caveats,
                fetched_at=now.isoformat(),
            )
        )
    return out


def fetch_hackerearth(cfg: Config, now: datetime | None = None) -> list[Hackathon]:
    now = now or utc_now()
    payload = fetch_json(
        HACKEREARTH_API,
        headers={"Referer": "https://www.hackerearth.com/challenges/"},
        timeout=float(cfg.hackathons.timeout_seconds),
    )
    return parse_hackerearth_payload(payload, now=now)


# --------------------------------------------------------------------------- #
# Hack2skill (public innovator event list JSON: flagship + community events)
# --------------------------------------------------------------------------- #
def _h2s_tag_value(tags: dict[str, Any], key: str) -> str:
    raw = tags.get(key)
    if isinstance(raw, dict):
        return _clean_text(raw.get("value")).casefold()
    return _clean_text(raw).casefold()


def parse_hack2skill_payload(payload: Any, now: datetime | None = None) -> list[Hackathon]:
    now = now or utc_now()
    today = now.date().isoformat()
    data = payload.get("data") if isinstance(payload, dict) else payload
    if not isinstance(data, dict):
        return []
    rows: list[Any] = []
    for key in ("flagshipEvents", "communityEvents"):
        group = data.get(key)
        if isinstance(group, list):
            rows.extend(group)
    out: list[Hackathon] = []
    seen: set[str] = set()
    for x in rows:
        if not isinstance(x, dict):
            continue
        status = str(x.get("status") or "").strip().upper()
        if status and status != "APPROVED":
            continue
        title = _clean_text(x.get("title"))
        slug = _clean_text(x.get("eventUrl"))
        raw_id = str(x.get("_id") or slug).strip()
        if not title or not raw_id:
            continue
        record_id = f"hack2skill:{raw_id}"
        if record_id in seen:
            continue
        seen.add(record_id)

        reg_start = _iso_date(x.get("registrationStart"))
        reg_end = _iso_date(x.get("registrationEnd"))
        if reg_end and reg_end < today:
            continue
        custom = str(x.get("customEventUrl") or "").strip()
        url = custom if custom.startswith(("http://", "https://")) else (
            HACK2SKILL_EVENT_URL.format(slug=slug) if slug else custom
        )
        if not url.startswith(("http://", "https://")):
            continue

        tags = x.get("tags") if isinstance(x.get("tags"), dict) else {}
        raw_mode = _h2s_tag_value(tags, "mode")
        if raw_mode in ("virtual", "online"):
            mode = "online"
        elif raw_mode in ("in_person", "in-person", "in person", "offline", "onsite", "on-site"):
            mode = "offline"
        elif raw_mode == "hybrid":
            mode = "hybrid"
        else:
            mode = "unknown"

        raw_ticket = _h2s_tag_value(tags, "ticket")
        if raw_ticket == "free":
            cost = "free"
            cost_text = "Free registration — Hack2skill lists the ticket as FREE (verify)"
            cost_evidence = "Hack2skill tags.ticket.value=FREE"
        elif raw_ticket == "paid":
            cost = "paid"
            cost_text = "Paid — Hack2skill lists the ticket as PAID (amount not stated; verify)"
            cost_evidence = "Hack2skill tags.ticket.value=PAID"
        else:
            cost = "unknown"
            cost_text = DEFAULT_COST_TEXT
            cost_evidence = ""

        team_info = tags.get("teamSize") if isinstance(tags.get("teamSize"), dict) else {}
        if team_info.get("isHidden") is True:
            team_min = team_max = None
        else:
            team_min = _as_int(team_info.get("min"))
            team_max = _as_int(team_info.get("max"))

        themes: list[str] = []
        for key in ("technology", "region"):
            raw = tags.get(key)
            values = raw.get("value") if isinstance(raw, dict) else raw
            if isinstance(values, str):
                values = [values]
            for value in values or []:
                name = _clean_text(value)
                if name and name not in themes:
                    themes.append(name)

        caveats: list[str] = []
        if mode in ("offline", "hybrid"):
            caveats.append("Venue/city not stated on Hack2skill — verify before planning travel")
        if not reg_end:
            caveats.append("Registration deadline not stated on Hack2skill — verify")
        out.append(
            Hackathon(
                id=record_id,
                source="hack2skill",
                title=title,
                org="",
                url=url,
                apply_url=url,
                mode=mode,
                location="Online" if mode == "online" else "",
                city="",
                region="",
                country="",
                venue="",
                starts_at=None,
                ends_at=None,
                reg_deadline=reg_end,
                date_text="",
                cost=cost,
                cost_text=cost_text,
                cost_evidence=cost_evidence,
                prize_text="",
                themes=themes[:8],
                skills=[],
                team_text=_team_text(team_min, team_max),
                team_min=team_min,
                team_max=team_max,
                eligibility_text="",
                description="",
                caveats=caveats,
                fetched_at=now.isoformat(),
            )
        )
    return out


def fetch_hack2skill(cfg: Config, now: datetime | None = None) -> list[Hackathon]:
    now = now or utc_now()
    records = max(1, min(int(cfg.hackathons.hack2skill_records), 200))
    payload = fetch_json(
        HACK2SKILL_API.format(records=records),
        headers={"Referer": "https://hack2skill.com/"},
        timeout=float(cfg.hackathons.timeout_seconds),
    )
    return parse_hack2skill_payload(payload, now=now)


# --------------------------------------------------------------------------- #
# Kaggle (public active-competitions JSON; POST endpoint)
# --------------------------------------------------------------------------- #
def _kaggle_prize_text(item: dict[str, Any]) -> str:
    reward = item.get("reward") if isinstance(item.get("reward"), dict) else {}
    rid = _clean_text(reward.get("id")).upper()
    try:
        qty = float(reward.get("quantity")) if reward.get("quantity") is not None else 0.0
    except (TypeError, ValueError):
        qty = 0.0
    if rid == "USD":
        if qty > 0:
            return f"${qty:,.0f} total prize pool listed on Kaggle (verify)"
        return "Cash prize listed on Kaggle (verify)"
    if rid == "SWAG":
        if qty > 0:
            return f"{qty:g} swag prize{'s' if qty != 1 else ''} listed on Kaggle (verify)"
        return "Swag prizes listed on Kaggle (verify)"
    if rid == "KUDOS":
        return "Kaggle Kudos listed — no cash prize stated (verify)"
    if rid == "KNOWLEDGE":
        return "Knowledge competition — no cash prize listed on Kaggle"
    if rid:
        return f"{rid} reward listed on Kaggle (verify)"
    return ""


def parse_kaggle_payload(payload: Any, now: datetime | None = None) -> list[Hackathon]:
    now = now or utc_now()
    today = now.date().isoformat()
    rows = payload.get("competitions") if isinstance(payload, dict) else payload
    if not isinstance(rows, list):
        return []
    out: list[Hackathon] = []
    seen: set[str] = set()
    for x in rows:
        if not isinstance(x, dict):
            continue
        title = _clean_text(x.get("title"))
        slug = _clean_text(x.get("competitionName"))
        raw_id = str(x.get("id") or slug).strip()
        if not title or not raw_id or not slug:
            continue
        record_id = f"kaggle:{raw_id}"
        if record_id in seen:
            continue
        seen.add(record_id)
        starts_at = _iso_date(x.get("dateEnabled")) or _iso_date(x.get("dateCreated"))
        ends_at = _iso_date(x.get("deadline"))
        if ends_at and ends_at < today:
            continue
        team_max = _as_int(x.get("maxTeamSize"))
        team_min = 1 if team_max else None
        org = _clean_text(x.get("hostName"))
        if not org:
            org_obj = x.get("organization") if isinstance(x.get("organization"), dict) else {}
            org = _clean_text(org_obj.get("name"))
        themes: list[str] = []
        for cat in x.get("categories") or []:
            if not isinstance(cat, dict):
                continue
            name = _clean_text(cat.get("displayName") or cat.get("name"))
            if name and name not in themes:
                themes.append(name)
        url = KAGGLE_PAGE_URL.format(slug=slug)
        caveats = [
            "Kaggle competition — participation, eligibility and prize rules vary by competition (some are 18+ or region-limited); verify on the competition page"
        ]
        out.append(
            Hackathon(
                id=record_id,
                source="kaggle",
                title=title,
                org=org or "Kaggle host",
                url=url,
                apply_url=url,
                mode="online",
                location="Online",
                city="",
                region="",
                country="",
                venue="",
                starts_at=starts_at,
                ends_at=ends_at,
                reg_deadline=None,
                date_text=_fmt_range(starts_at, ends_at),
                cost="unknown",
                cost_text=DEFAULT_COST_TEXT,
                prize_text=_kaggle_prize_text(x),
                themes=themes[:8],
                skills=[],
                team_text=_team_text(team_min, team_max),
                team_min=team_min,
                team_max=team_max,
                eligibility_text="",
                description=_clean_text(x.get("briefDescription"), limit=900),
                caveats=caveats,
                fetched_at=now.isoformat(),
            )
        )
    return out


def _fetch_kaggle_json(payload: dict[str, Any], timeout: float) -> Any:
    raw = fetch_bytes(
        KAGGLE_API,
        method="POST",
        headers={
            "Accept": "application/json",
            "Content-Type": "application/json",
            "Origin": "https://www.kaggle.com",
            "Referer": "https://www.kaggle.com/competitions",
        },
        data=json.dumps(payload).encode("utf-8"),
        timeout=timeout,
    )
    try:
        return json.loads(raw.decode("utf-8", errors="replace"))
    except json.JSONDecodeError as exc:
        raise HttpError(f"Invalid JSON from {KAGGLE_API}: {exc}", url=KAGGLE_API) from exc


def _kaggle_request(page_token: str, page_size: int) -> dict[str, Any]:
    # Kaggle's public web API uses a proto-JSON selector; active + open
    # competitions with rewards are listed for the "Competitions" page.
    return {
        "selector": {
            "competitionIds": [],
            "listOption": "LIST_OPTION_ACTIVE",
            "sortOption": "SORT_OPTION_DEFAULT",
            "hostSegmentIdFilter": 0,
            "searchQuery": "",
            "prestigeFilter": "PRESTIGE_FILTER_UNSPECIFIED",
            "visibilityFilter": "VISIBILITY_FILTER_UNSPECIFIED",
            "participationFilter": "PARTICIPATION_FILTER_OPEN",
            "tagIds": [],
            "excludeTagIds": [],
            "requireSimulations": False,
            "requireKernels": False,
            "requireHackathons": False,
        },
        "pageToken": page_token,
        "pageSize": page_size,
        "readMask": "competitions,competitionUsers,thumbnailImageUrls,headerImageUrls",
    }


def fetch_kaggle(cfg: Config, now: datetime | None = None) -> list[Hackathon]:
    now = now or utc_now()
    limit = max(1, min(int(cfg.hackathons.kaggle_limit), 100))
    page_size = min(limit, 50)
    out: list[Hackathon] = []
    seen: set[str] = set()
    timeout = float(cfg.hackathons.timeout_seconds)
    token = ""
    for _ in range(5):
        payload = _fetch_kaggle_json(_kaggle_request(token, page_size), timeout)
        rows = payload.get("competitions") if isinstance(payload, dict) else None
        if not rows:
            break
        for h in parse_kaggle_payload(payload, now=now):
            if h.id not in seen:
                seen.add(h.id)
                out.append(h)
        if len(out) >= limit:
            return out[:limit]
        token = _clean_text(payload.get("nextPageToken")) if isinstance(payload, dict) else ""
        if not token:
            break
    return out


# --------------------------------------------------------------------------- #
# Cache + collection
# --------------------------------------------------------------------------- #
FETCHERS = {
    "devpost": fetch_devpost,
    "devfolio": fetch_devfolio,
    "mlh": fetch_mlh,
    "unstop": fetch_unstop,
    "dorahacks": fetch_dorahacks,
    "hackerearth": fetch_hackerearth,
    "hack2skill": fetch_hack2skill,
    "kaggle": fetch_kaggle,
    "techfests": fetch_techfests,
}
SOURCE_FLAGS = {
    "devpost": "devpost",
    "devfolio": "devfolio",
    "mlh": "mlh",
    "unstop": "unstop",
    "dorahacks": "dorahacks",
    "hackerearth": "hackerearth",
    "hack2skill": "hack2skill",
    "kaggle": "kaggle",
    "techfests": "university_techfests",
}


def load_hackathon_cache(cfg: Config) -> dict[str, Any]:
    path = cfg.hackathons_cache_path
    if not path.exists():
        return {"fetched_at": "", "sources": {}}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {"fetched_at": "", "sources": {}}
    if not isinstance(data, dict) or not isinstance(data.get("sources"), dict):
        return {"fetched_at": "", "sources": {}}
    return data


def save_hackathon_cache(cfg: Config, data: dict[str, Any]) -> None:
    path = cfg.hackathons_cache_path
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")


def _cached_items(entry: Any) -> list[Hackathon]:
    if not isinstance(entry, dict):
        return []
    out: list[Hackathon] = []
    for raw in entry.get("items") or []:
        if not isinstance(raw, dict):
            continue
        try:
            out.append(Hackathon.from_dict(raw))
        except (TypeError, ValueError):
            continue
    return out


def _parse_cached_at(value: Any) -> datetime | None:
    if not value:
        return None
    try:
        dt = datetime.fromisoformat(str(value).strip().replace("Z", "+00:00"))
    except ValueError:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt


def collect_hackathons(
    cfg: Config,
    now: datetime | None = None,
    *,
    offline: bool = False,
    force_refresh: bool = False,
) -> tuple[list[Hackathon], dict[str, dict[str, Any]]]:
    """Collect enabled sources, re-fetching each source only when its cache is stale.

    Freshness is tracked per source in ``data/hackathons_cache.json``. A cached
    source younger than ``[hackathons] refresh_days`` (default 7) is reused
    without touching the network, so twice-daily runs stay polite and offline-
    safe; ``force_refresh`` (CLI ``--refresh`` / ``--refresh-hackathons``)
    overrides the TTL.
    """
    now = now or utc_now()
    if now.tzinfo is None:
        now = now.replace(tzinfo=timezone.utc)
    enabled = [name for name, flag in SOURCE_FLAGS.items() if getattr(cfg.hackathons, flag, True)]
    cache = load_hackathon_cache(cfg)
    cached_sources = cache.get("sources") if isinstance(cache.get("sources"), dict) else {}
    items: list[Hackathon] = []
    status: dict[str, dict[str, Any]] = {}
    new_sources: dict[str, Any] = {}
    refresh_days = int(cfg.hackathons.refresh_days)

    if offline:
        for name in enabled:
            cached = _cached_items(cached_sources.get(name))
            if cached:
                items.extend(cached)
                status[name] = {"status": "cached", "count": len(cached)}
            else:
                status[name] = {"status": "no_cache", "count": 0}
    else:
        for name in enabled:
            cached_entry = cached_sources.get(name)
            cached = _cached_items(cached_entry)
            fetched_at = _parse_cached_at(
                cached_entry.get("fetched_at") if isinstance(cached_entry, dict) else ""
            )
            is_fresh = (
                not force_refresh
                and refresh_days > 0
                and fetched_at is not None
                and fetched_at <= now + timedelta(minutes=5)
                and now - fetched_at < timedelta(days=refresh_days)
            )
            if is_fresh:
                items.extend(cached)
                status[name] = {
                    "status": "fresh_cache",
                    "count": len(cached),
                    "fetched_at": str(cached_entry.get("fetched_at") or ""),
                }
                continue
            try:
                fetched = FETCHERS[name](cfg, now)
                new_sources[name] = {
                    "fetched_at": now.isoformat(),
                    "items": [h.to_dict() for h in fetched],
                }
                items.extend(fetched)
                status[name] = {"status": "ok", "count": len(fetched)}
            except Exception as exc:  # noqa: BLE001 - one failing source must not break the rest
                log.warning("Hackathon source %s failed (using cache if any): %s", name, exc)
                if cached:
                    items.extend(cached)
                    new_sources[name] = cached_entry
                    status[name] = {
                        "status": "cached",
                        "count": len(cached),
                        "error": str(exc)[:200],
                    }
                else:
                    status[name] = {
                        "status": "error",
                        "count": 0,
                        "error": str(exc)[:200],
                    }
        if new_sources or not cache.get("fetched_at"):
            merged = dict(cached_sources)
            merged.update(new_sources)
            save_hackathon_cache(cfg, {"fetched_at": now.isoformat(), "sources": merged})

    # Dedupe by stable id, preserving source order.
    deduped: list[Hackathon] = []
    seen: set[str] = set()
    for h in items:
        if h.id in seen:
            continue
        seen.add(h.id)
        deduped.append(h)
    return deduped, status
