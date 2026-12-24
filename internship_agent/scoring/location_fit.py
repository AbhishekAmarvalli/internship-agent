"""Location-fit scoring: remote vs on-site, India-eligible vs restricted.

The candidate is assumed to be based in India. Adjust the marker regexes below
if that ever changes; the score adjustments live in ``[preferences]``.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

from ..config import Preferences
from ..models import Job
from ..textutil import ascii_lower

# Indian cities / spellings commonly used in job locations.
_INDIA_RE = re.compile(
    r"\b(?:india|indian|ind|karnataka|telangana|maharashtra|tamil\s+nadu|haryana|"
    r"kerala|west\s+bengal|gujarat|rajasthan|uttar\s+pradesh|punjab|andhra\s+pradesh|"
    r"madhya\s+pradesh|odisha|assam|jharkhand|chhattisgarh|uttarakhand|"
    r"himachal\s+pradesh|jammu|kashmir|"
    r"bengaluru|bangalore|hyderabad|secunderabad|pune|chennai|"
    r"mumbai|navi\s+mumbai|thane|new\s+delhi|delhi|noida|greater\s+noida|gurgaon|"
    r"gurugram|faridabad|ghaziabad|ahmedabad|gandhinagar|kolkata|jaipur|indore|"
    r"kochi|cochin|ernakulam|chandigarh|mohali|panchkula|trivandrum|"
    r"thiruvananthapuram|coimbatore|vizag|visakhapatnam|bhubaneswar|mysore|mysuru|"
    r"nagpur|surat|vadodara|lucknow|kanpur|madurai|kozhikode|calicut|mangaluru|"
    r"mangalore|dehradun|patna|ranchi|raipur|bhopal|jabalpur|amritsar|ludhiana|"
    r"nashik|vijayawada|warangal|udaipur|jodhpur|goa|panaji)\b",
    re.IGNORECASE,
)

# Unrestricted / worldwide wording.
_ANYWHERE_RE = re.compile(
    r"\b(?:anywhere(?:\s+in\s+the\s+world)?|worldwide|world[-\s]?wide|global(?:ly)?|"
    r"work\s+from\s+anywhere|work\s+from\s+home|wfh)\b",
    re.IGNORECASE,
)

# Plain "Remote" / "Fully remote" location strings with no region attached.
_PURE_REMOTE_RE = re.compile(
    r"remote(?:\s*[-–—,/]?\s*(?:only|ok|friendly|role|position|job|internship))?|"
    r"fully\s+remote|100%\s+remote|telecommute|telecommuting",
    re.IGNORECASE,
)

# Countries / regions / cities that mean the role is tied to another location.
_RESTRICTED_RE = re.compile(
    r"\b(?:u\.?s\.?a?|united\s+states|america(?:s)?|north\s+america|canada|canadian|"
    r"ontario|quebec|british\s+columbia|toronto|vancouver|montreal|mexico|brazil|"
    r"brasil|argentina|chile|colombia|latam|latin\s+america|u\.?k\.?|united\s+kingdom|"
    r"england|scotland|wales|ireland|dublin|london|manchester|edinburgh|germany|"
    r"deutschland|berlin|munich|france|paris|spain|madrid|barcelona|portugal|lisbon|"
    r"netherlands|amsterdam|belgium|brussels|poland|warsaw|romania|bucharest|serbia|"
    r"belgrade|estonia|tallinn|sweden|stockholm|switzerland|zurich|emea|europe|"
    r"european|apac|asia|australia|sydney|melbourne|new\s+zealand|singapore|japan|"
    r"tokyo|china|shanghai|beijing|korea|seoul|israel|tel\s+aviv|uae|dubai|"
    r"abu\s+dhabi|saudi|riyadh|qatar|turkey|istanbul|south\s+africa|nigeria|lagos|"
    r"kenya|nairobi|egypt|cairo|philippines|manila|indonesia|jakarta|vietnam|hanoi|"
    r"malaysia|kuala\s+lumpur|thailand|bangkok|pakistan|karachi|lahore|bangladesh|"
    r"dhaka|sri\s+lanka|nepal)\b",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class LocationFit:
    kind: str  # remote_india | remote_global | remote_restricted | onsite_india | onsite_abroad | onsite_unknown
    adjustment: float
    note: str
    restricted: bool = False


def classify_location(job: Job, prefs: Preferences) -> LocationFit:
    """Return the location-fit label, score adjustment and explanation."""
    loc = ascii_lower(job.location or "").strip()
    india = bool(_INDIA_RE.search(loc))
    restricted = bool(_RESTRICTED_RE.search(loc))
    active = bool(prefs.prefer_remote)

    if job.remote:
        if india:
            adj = abs(prefs.remote_boost) if active else 0.0
            return LocationFit("remote_india", adj, "Remote role open in India")
        if (_ANYWHERE_RE.search(loc) and not restricted) or (not loc) or _PURE_REMOTE_RE.fullmatch(loc):
            adj = abs(prefs.remote_boost) if active else 0.0
            return LocationFit(
                "remote_global", adj, "Remote role with no stated location restriction"
            )
        adj = -abs(prefs.remote_restricted_penalty) if active else 0.0
        return LocationFit(
            "remote_restricted",
            adj,
            "Remote, but restricted to a location outside India — check work authorization",
            restricted=True,
        )

    if india:
        return LocationFit("onsite_india", 0.0, "On-site / hybrid in India")
    if not loc:
        return LocationFit("onsite_unknown", 0.0, "")
    adj = -abs(prefs.onsite_abroad_penalty) if active else 0.0
    return LocationFit(
        "onsite_abroad",
        adj,
        "On-site / hybrid outside India — likely needs relocation / local work authorization",
        restricted=True,
    )
