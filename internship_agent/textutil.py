"""Text helpers: HTML cleaning, regex aliases, normalisation, dates, remote/salary."""
from __future__ import annotations

import hashlib
import html
import re
import unicodedata
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from html.parser import HTMLParser
from typing import Any

# --------------------------------------------------------------------------- #
# HTML -> text
# --------------------------------------------------------------------------- #
_ZERO_WIDTH_RE = re.compile(r"[\u200b-\u200f\u202a-\u202e\u2060\ufeff]")
_SPACES_RE = re.compile(r"[ \t\r\f\v]+")
_MANY_NL_RE = re.compile(r"\n{3,}")


class _TextExtractor(HTMLParser):
    BREAK_TAGS = {
        "br", "p", "div", "li", "ul", "ol", "h1", "h2", "h3", "h4", "h5",
        "h6", "tr", "table", "section", "article", "header", "footer",
        "blockquote", "pre", "hr", "dd", "dt", "figure", "figcaption",
    }
    SKIP_TAGS = {"script", "style", "head", "noscript", "svg", "iframe", "template"}

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self._skip = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        t = tag.lower()
        if t in self.SKIP_TAGS:
            self._skip += 1
        elif t in self.BREAK_TAGS:
            self.parts.append("\n")
        elif t in ("td", "th"):
            self.parts.append(" ")

    def handle_endtag(self, tag: str) -> None:
        t = tag.lower()
        if t in self.SKIP_TAGS and self._skip > 0:
            self._skip -= 1
        elif t in self.BREAK_TAGS:
            self.parts.append("\n")

    def handle_data(self, data: str) -> None:
        if not self._skip:
            self.parts.append(data)


def clean_text(text: str) -> str:
    """Normalise whitespace while preserving paragraph line breaks."""
    if not text:
        return ""
    s = text.replace("\xa0", " ").replace("\u2009", " ").replace("\u202f", " ")
    s = _ZERO_WIDTH_RE.sub("", s)
    s = s.replace("\r\n", "\n").replace("\r", "\n")
    lines = [_SPACES_RE.sub(" ", ln).strip() for ln in s.split("\n")]
    s = "\n".join(lines)
    s = _MANY_NL_RE.sub("\n\n", s)
    return s.strip()


def html_to_text(raw: str | None) -> str:
    """Convert an HTML fragment (possibly entity-escaped) to readable plain text."""
    if not raw:
        return ""
    s = str(raw)
    # Some APIs (e.g. Greenhouse content) return HTML that is itself escaped.
    if "&lt;" in s and "<" not in s:
        s = html.unescape(s)
    parser = _TextExtractor()
    try:
        parser.feed(s)
        parser.close()
        out = "".join(parser.parts)
    except Exception:
        out = re.sub(r"<[^>]+>", " ", s)
        out = html.unescape(out)
    return clean_text(out)


def one_line(text: str, limit: int | None = None) -> str:
    """Collapse all whitespace to single spaces; optionally truncate."""
    s = _SPACES_RE.sub(" ", _ZERO_WIDTH_RE.sub("", text or "").replace("\n", " ")).strip()
    if limit is not None and len(s) > limit:
        s = truncate(s, limit)
    return s


def truncate(text: str, limit: int) -> str:
    if limit <= 0 or len(text) <= limit:
        return text
    cut = text[: max(0, limit - 1)]
    if " " in cut[limit // 2 :]:
        cut = cut.rsplit(" ", 1)[0]
    return cut.rstrip() + "…"


def excerpt(text: str, limit: int = 280) -> str:
    s = one_line(text)
    return truncate(s, limit)


# --------------------------------------------------------------------------- #
# Normalisation / identifiers
# --------------------------------------------------------------------------- #
_COMPANY_SUFFIXES = {
    "inc", "incorporated", "llc", "ltd", "limited", "corp", "corporation",
    "co", "company", "gmbh", "ag", "sa", "sas", "bv", "plc", "pvt", "private",
    "pte", "llp", "technologies", "technology", "labs", "lab", "group",
    "holdings", "solutions", "services", "systems", "software",
}


def ascii_lower(text: str) -> str:
    s = unicodedata.normalize("NFKD", text or "")
    s = s.encode("ascii", "ignore").decode("ascii")
    return s.lower()


def slugify(text: str, max_len: int = 80) -> str:
    s = re.sub(r"[^a-z0-9]+", "-", ascii_lower(text)).strip("-")
    return s[:max_len].strip("-")


def norm_company(name: str) -> str:
    s = ascii_lower(name or "").replace("&", " and ")
    s = re.sub(r"[^a-z0-9]+", " ", s).strip()
    tokens = [t for t in s.split() if t not in _COMPANY_SUFFIXES]
    return " ".join(tokens) or s


def norm_title(title: str) -> str:
    s = ascii_lower(title or "")
    s = re.sub(r"[^a-z0-9+#]+", " ", s).strip()
    return s


def norm_location(location: str) -> str:
    s = ascii_lower(location or "")
    s = re.sub(r"[^a-z0-9]+", " ", s).strip()
    return s


def job_uid(company: str, title: str, location: str = "") -> str:
    raw = f"{norm_company(company)}|{norm_title(title)}|{norm_location(location)}"
    return hashlib.sha1(raw.encode("utf-8")).hexdigest()[:20]


def content_hash(text: str) -> str:
    return hashlib.sha1((text or "").encode("utf-8", errors="replace")).hexdigest()[:16]


# --------------------------------------------------------------------------- #
# Dates
# --------------------------------------------------------------------------- #
def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def to_iso(dt: datetime | None) -> str:
    if dt is None:
        return ""
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    utc = dt.astimezone(timezone.utc)
    # Millisecond precision keeps timestamps sortable even for back-to-back runs.
    return utc.strftime("%Y-%m-%dT%H:%M:%S") + f".{utc.microsecond // 1000:03d}Z"


def utc_now_iso() -> str:
    return to_iso(utc_now())


def parse_datetime_any(value: Any) -> datetime | None:
    """Parse ISO strings, RFC-2822 strings, epoch seconds/ms and common dates."""
    if value is None or value == "":
        return None
    try:
        if isinstance(value, (int, float)) or (
            isinstance(value, str) and re.fullmatch(r"\d{9,13}(\.\d+)?", value.strip())
        ):
            n = float(value)
            if n > 1e12:  # milliseconds
                n /= 1000.0
            return datetime.fromtimestamp(n, tz=timezone.utc)
    except (ValueError, OverflowError, OSError):
        return None
    if not isinstance(value, str):
        return None
    s = value.strip()
    if not s:
        return None
    # ISO 8601
    try:
        dt = datetime.fromisoformat(s.replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc)
    except ValueError:
        pass
    # RFC 2822 (RSS pubDate)
    try:
        dt = parsedate_to_datetime(s)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc)
    except (TypeError, ValueError, IndexError):
        pass
    for fmt in (
        "%B %d, %Y", "%b %d, %Y", "%d %b %Y", "%d %B %Y",
        "%Y/%m/%d", "%m/%d/%Y", "%d/%m/%Y",
    ):
        try:
            return datetime.strptime(s, fmt).replace(tzinfo=timezone.utc)
        except ValueError:
            continue
    return None


def days_since(dt: datetime | None, now: datetime | None = None) -> float | None:
    if dt is None:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    now = now or utc_now()
    return max(0.0, (now - dt).total_seconds() / 86400.0)


def format_date_short(iso: str | None) -> str:
    if not iso:
        return ""
    dt = parse_datetime_any(iso)
    if not dt:
        return str(iso)[:10]
    return dt.strftime("%b %d, %Y")


# --------------------------------------------------------------------------- #
# Regex helpers for skill aliases
# --------------------------------------------------------------------------- #
def alias_regex(alias: str) -> re.Pattern[str]:
    """Compile a whole-token regex for a skill alias (handles c, c++, c#, .net)."""
    a = alias.strip().lower()
    body = re.escape(a).replace(r"\ ", r"\s+")
    if a == "c":
        return re.compile(r"(?<![a-z0-9+#])c(?![a-z0-9+#])", re.IGNORECASE)
    first_word = a[0].isalnum()
    last_word = a[-1].isalnum()
    start = r"(?<![a-z0-9])" if first_word else ""
    if last_word:
        end = r"(?![a-z0-9+#])" if len(a) <= 2 else r"(?![a-z0-9])"
    else:
        end = ""
    return re.compile(start + body + end, re.IGNORECASE)


# --------------------------------------------------------------------------- #
# Remote / salary signals
# --------------------------------------------------------------------------- #
_REMOTE_STRONG_RE = re.compile(
    r"\b(remote|work\s+from\s+home|work\s+from\s+anywhere|wfh|telecommute|telecommuting|"
    r"anywhere(?:\s+in\s+the\s+world)?|worldwide)\b",
    re.IGNORECASE,
)
# Only explicit role-level statements count when the location names a city/region.
# Company boilerplate such as "remote-first company" or "hybrid ... go remote" must not.
_REMOTE_EXPLICIT_DESC_RE = re.compile(
    r"\b(?:this|the)\s+(?:position|role|job|internship|opportunity|intern)\s+"
    r"(?:is|will\s+be|is\s+fully|is\s+a)\s+(?:a\s+)?(?:fully\s+|100%\s+)?remote\b"
    r"|\b(?:fully|100%)\s+remote\b"
    r"|\bthis\s+internship\s+is\s+remote\b"
    r"|\bremote\s+(?:position|role|internship|job|opportunity)\s+(?:is\s+)?(?:open|available|based)?\b"
    r"|\bwork\s+from\s+anywhere\b",
    re.IGNORECASE,
)
_ONSITE_LOC_RE = re.compile(
    r"\b(?:on[-\s]?site|in[-\s]?office|in[-\s]?person|hybrid)\b",
    re.IGNORECASE,
)
# "This is not a remote internship", "This role is not remote", etc.
_NEG_REMOTE_RE = re.compile(
    r"\b(?:not|isn['’]t|is\s+not|are\s+not|aren['’]t|no|non|won['’]t\s+be|will\s+not\s+be|"
    r"cannot\s+be|can['’]t\s+be|unable\s+to\s+offer)\s+(?:a\s+|an\s+|fully\s+|100%\s+)?"
    r"remote\b[^.!?\n]*",
    re.IGNORECASE,
)


def detect_remote(
    title: str = "",
    location: str = "",
    description: str = "",
    flag: Any = None,
) -> bool:
    """Best-effort remote detection.

    Priority:
      1. Remote wording in the title/location ("Remote", "Anywhere", "Worldwide").
      2. An explicit hybrid / on-site / in-office location wins over everything.
      3. The source's structured remote flag (when it is a real boolean).
      4. An explicit role-level sentence in the description ("This position is
         remote", "fully remote"). General company policy mentions are ignored.
    """
    title = title or ""
    location = location or ""
    loc_title = f"{title} {location}"
    if _REMOTE_STRONG_RE.search(loc_title):
        return True
    if _ONSITE_LOC_RE.search(location):
        return False
    if flag is True or (isinstance(flag, str) and flag.strip().lower() in {"true", "yes", "1", "remote"}):
        return True
    if description:
        desc = _NEG_REMOTE_RE.sub(" ", description[:6000])
        if _REMOTE_EXPLICIT_DESC_RE.search(desc):
            return True
    return False


_SALARY_RE = re.compile(
    r"(?:(?:rs\.?|inr|₹|usd|\$|€|eur|£|gbp|cad|c\$|aud|a\$)\s?\d[\d,.]*"
    r"(?:\s?(?:k|m|lpa|lakhs?|lacs?|per\s+hour|per\s+month|per\s+year|/\s?(?:hr|hour|mo|month|yr|year|annum)))?"
    r"|(?:stipend|salary|compensation|pay)\s*(?:of|:|-)?\s*(?:rs\.?|inr|₹|usd|\$|€|£)?\s?\d[\d,.]*\s?"
    r"(?:k|lpa|lakhs?|per\s+month|/\s?month|per\s+hour|/\s?hour|per\s+week|/\s?week)?)",
    re.IGNORECASE,
)


def extract_salary(salary_field: str = "", text: str = "") -> str:
    """Return a short pay hint from a structured field or free text."""
    if salary_field:
        s = one_line(str(salary_field))
        if s and s.lower() not in {"none", "null", "0", "0.0", "n/a", "na"}:
            return truncate(s, 90)
    if not text:
        return ""
    m = _SALARY_RE.search(text[:8000])
    if not m:
        return ""
    s = one_line(m.group(0))
    # Filter out tiny or meaningless snippets.
    if len(s) < 4:
        return ""
    return truncate(s, 90)
