"""Domain knowledge: skills, reputable companies, role/scam/pay detection regexes."""
from __future__ import annotations

import re
from dataclasses import dataclass
from functools import lru_cache

from .textutil import alias_regex, norm_company, one_line, truncate


# --------------------------------------------------------------------------- #
# Skills taxonomy
# --------------------------------------------------------------------------- #
@dataclass(frozen=True)
class Skill:
    name: str
    category: str  # language | ml | data | web | mobile | db | systems | cloud | tool | cs | domain
    weight: float
    aliases: tuple[str, ...]


SKILLS: tuple[Skill, ...] = (
    Skill("Python", "language", 1.2, ("python", "python3")),
    Skill("Java", "language", 1.0, ("java",)),
    Skill("C++", "language", 1.0, ("c++", "cpp", "cplusplus")),
    Skill("C", "language", 0.8, ("c",)),
    Skill("JavaScript", "language", 1.0, ("javascript", "js", "ecmascript")),
    Skill("TypeScript", "language", 0.9, ("typescript",)),
    Skill("Kotlin", "language", 0.8, ("kotlin",)),
    Skill("C#", "language", 0.8, ("c#", "dotnet", ".net core", ".net")),
    Skill("Go", "language", 0.8, ("golang", "go language")),
    Skill("Rust", "language", 0.7, ("rust",)),
    Skill("MATLAB", "language", 0.6, ("matlab",)),

    Skill("SQL", "db", 1.0, ("sql", "mysql", "postgresql", "postgres", "sqlite",
                             "mariadb", "pl/sql", "t-sql", "rdbms",
                             "relational database", "relational databases")),
    Skill("MongoDB", "db", 0.6, ("mongodb", "nosql")),
    Skill("Databases", "db", 0.7, ("database", "databases", "dbms")),

    Skill("Pandas", "data", 1.1, ("pandas",)),
    Skill("NumPy", "data", 1.0, ("numpy",)),
    Skill("Data Analysis", "data", 1.0, ("data analysis", "data analytics",
                                         "exploratory data analysis", "eda",
                                         "data wrangling", "data cleaning")),
    Skill("Data Visualization", "data", 0.8, ("data visualization", "data visualisation",
                                              "matplotlib", "seaborn", "plotly",
                                              "tableau", "power bi", "powerbi", "ggplot")),
    Skill("Statistics", "data", 0.8, ("statistics", "statistical analysis",
                                      "statistical modeling", "hypothesis testing",
                                      "a/b testing", "ab testing", "probability")),
    Skill("Data Engineering", "data", 0.9, ("data engineering", "etl", "elt",
                                            "data pipeline", "data pipelines",
                                            "apache spark", "pyspark", "airflow",
                                            "kafka", "hadoop", "bigquery", "snowflake",
                                            "redshift", "databricks", "dbt")),
    Skill("Excel", "tool", 0.6, ("excel", "ms excel", "spreadsheets", "google sheets")),
    Skill("Jupyter", "tool", 0.6, ("jupyter", "jupyter notebook", "google colab", "colab")),

    Skill("Machine Learning", "ml", 1.3, ("machine learning", "ml", "scikit-learn",
                                          "sklearn", "supervised learning",
                                          "unsupervised learning", "reinforcement learning",
                                          "predictive modeling", "predictive modelling")),
    Skill("Deep Learning", "ml", 1.2, ("deep learning", "neural network", "neural networks",
                                       "cnn", "cnns", "rnn", "lstm", "lstms",
                                       "transformer models")),
    Skill("Artificial Intelligence", "ml", 1.1, ("artificial intelligence", "ai",
                                                 "generative ai", "genai", "gen ai")),
    Skill("PyTorch", "ml", 1.1, ("pytorch", "torch")),
    Skill("TensorFlow", "ml", 1.0, ("tensorflow", "keras")),
    Skill("LLM & Agents", "ml", 1.2, ("llm", "llms", "large language model",
                                      "large language models", "langchain", "langgraph",
                                      "langflow", "rag", "retrieval augmented generation",
                                      "retrieval-augmented generation", "prompt engineering",
                                      "hugging face", "huggingface", "ai agent",
                                      "ai agents", "agentic")),
    Skill("NLP", "ml", 1.1, ("nlp", "natural language processing", "text mining",
                             "spacy", "nltk")),
    Skill("Computer Vision", "ml", 1.1, ("computer vision", "opencv", "image processing",
                                         "object detection", "image classification")),
    Skill("MLOps", "ml", 0.9, ("mlops", "mlflow", "kubeflow", "model deployment",
                               "model serving", "onnx", "tensorflow serving")),

    Skill("Backend", "web", 0.9, ("backend", "back-end", "back end", "server-side",
                                  "rest api", "restful api", "restful services",
                                  "api development", "microservices", "graphql")),
    Skill("Frontend", "web", 0.8, ("frontend", "front-end", "front end", "react",
                                   "react.js", "reactjs", "html", "css", "tailwind",
                                   "next.js", "nextjs", "vue", "angular")),
    Skill("Full Stack", "web", 0.8, ("full stack", "fullstack", "full-stack", "mern",
                                     "mean stack")),
    Skill("Node.js", "web", 0.7, ("node.js", "nodejs", "express.js", "expressjs")),
    Skill("Spring", "web", 0.8, ("spring boot", "spring framework")),
    Skill("Mobile", "mobile", 0.9, ("android", "jetpack compose", "ios", "swift",
                                    "flutter", "react native", "mobile development",
                                    "mobile app")),

    Skill("Git", "tool", 0.8, ("git", "github", "gitlab", "bitbucket", "version control")),
    Skill("Linux", "systems", 0.8, ("linux", "unix", "bash", "shell scripting", "shell")),
    Skill("Docker", "systems", 0.9, ("docker", "kubernetes", "k8s", "containerization",
                                     "containerized", "containers")),
    Skill("Cloud", "cloud", 0.9, ("aws", "amazon web services", "azure", "gcp",
                                  "google cloud", "cloud computing", "cloud")),
    Skill("DevOps", "systems", 0.8, ("devops", "ci/cd", "cicd", "jenkins",
                                     "github actions", "terraform", "ansible",
                                     "infrastructure as code")),
    Skill("Testing", "tool", 0.7, ("unit testing", "unit tests", "pytest", "junit",
                                   "test automation", "automated testing", "selenium",
                                   "tdd", "integration testing")),
    Skill("Maven/Gradle", "tool", 0.5, ("maven", "gradle")),

    Skill("System Design", "cs", 0.8, ("system design", "distributed systems",
                                       "scalable systems", "scalability", "high availability")),
    Skill("DSA", "cs", 1.0, ("dsa", "data structures", "data structures and algorithms",
                             "algorithms", "algorithm design", "leetcode",
                             "competitive programming")),
    Skill("OOP", "cs", 0.7, ("oop", "object-oriented", "object oriented",
                             "object-oriented programming", "design patterns")),
    Skill("Operating Systems", "cs", 0.6, ("operating systems", "computer networks",
                                           "networking", "tcp/ip", "computer architecture")),
    Skill("Security", "systems", 0.7, ("cybersecurity", "cyber security",
                                       "information security", "application security",
                                       "penetration testing", "secure coding",
                                       "vulnerability")),

    Skill("Quantum", "domain", 0.6, ("quantum computing", "quantum", "qiskit")),
    Skill("Geospatial", "domain", 0.6, ("gis", "geospatial", "remote sensing",
                                        "satellite imagery", "geospatial analysis")),
    Skill("Research", "domain", 0.7, ("research", "literature review", "research paper",
                                      "publication", "experimental design")),
    Skill("Web3", "domain", 0.6, ("web3", "blockchain", "solidity", "smart contracts")),
    Skill("Embedded", "domain", 0.7, ("embedded systems", "embedded", "firmware",
                                      "verilog", "vhdl", "fpga", "microcontroller",
                                      "arduino", "raspberry pi", "iot")),
    Skill("Quant/Fintech", "domain", 0.6, ("quantitative", "quant research",
                                           "quant trading", "algorithmic trading",
                                           "financial modeling", "fintech")),
)

SKILLS_BY_NAME: dict[str, Skill] = {s.name: s for s in SKILLS}
CORE_CATEGORIES = {"language", "ml", "data", "db", "web", "systems", "cloud", "cs", "mobile"}


@lru_cache(maxsize=1)
def _skill_patterns() -> tuple[tuple[Skill, re.Pattern[str]], ...]:
    out: list[tuple[Skill, re.Pattern[str]]] = []
    for sk in SKILLS:
        pat = "|".join(f"(?:{alias_regex(a).pattern})" for a in sk.aliases)
        out.append((sk, re.compile(pat, re.IGNORECASE)))
    return tuple(out)


def find_skills(text: str) -> list[tuple[Skill, int]]:
    """Return [(Skill, occurrence_count)] for all skills mentioned in *text*."""
    if not text:
        return []
    found: list[tuple[Skill, int]] = []
    for sk, pat in _skill_patterns():
        n = sum(1 for _ in pat.finditer(text))
        if n:
            found.append((sk, n))
    return found


def find_skill_names(text: str) -> list[str]:
    return [sk.name for sk, _ in find_skills(text)]


# --------------------------------------------------------------------------- #
# Reputable companies (used for the "unpaid only at reputable" rule + scoring)
# --------------------------------------------------------------------------- #
_GLOBAL_LEADERS = (
    "Google", "Alphabet", "Meta", "Facebook", "Amazon", "AWS", "Apple", "Microsoft",
    "Netflix", "NVIDIA", "Intel", "AMD", "Qualcomm", "IBM", "Oracle", "Salesforce",
    "Adobe", "Cisco", "SAP", "Samsung", "Sony", "Tesla", "Broadcom", "Texas Instruments",
    "Micron", "Arm", "Siemens", "Bosch", "Ericsson", "Nokia", "Dell", "HP",
    "Hewlett Packard Enterprise", "OpenAI", "Anthropic", "Google DeepMind", "SpaceX",
    "ByteDance", "TikTok", "Tencent", "Alibaba", "Goldman Sachs", "JPMorgan",
    "Morgan Stanley", "Waymo", "LinkedIn", "YouTube", "Instagram", "WhatsApp",
)

_MAJOR_COMPANIES = (
    "Stripe", "Databricks", "Snowflake", "Airbnb", "Uber", "Lyft", "DoorDash",
    "Pinterest", "Reddit", "Snap", "Spotify", "Dropbox", "Coinbase", "Robinhood",
    "Affirm", "Plaid", "Ramp", "Figma", "Notion", "Atlassian", "Cloudflare",
    "Datadog", "MongoDB", "Elastic", "Twilio", "GitLab", "HubSpot", "Shopify",
    "PayPal", "Visa", "Mastercard", "Bloomberg", "Palantir", "Scale AI",
    "Hugging Face", "Perplexity", "Mistral AI", "xAI", "Cursor", "Anysphere",
    "Vercel", "Replit", "Discord", "Twitch", "Duolingo", "Roblox", "Unity",
    "Epic Games", "Asana", "Brex", "Instacart", "Samsara", "Okta", "Zscaler",
    "CrowdStrike", "Palo Alto Networks", "Fortinet", "Workday", "ServiceNow",
    "Freshworks", "Zoho", "Postman", "Razorpay", "CRED", "PhonePe", "Swiggy",
    "Zomato", "Zepto", "Meesho", "Flipkart", "Paytm", "Groww", "Zerodha",
    "Dream11", "Infosys", "TCS", "Wipro", "HCL", "Tech Mahindra", "Cognizant",
    "Capgemini", "Accenture", "Deloitte", "PwC", "EY", "KPMG", "McKinsey", "BCG",
    "Bain", "American Express", "Wells Fargo", "Citi", "Barclays", "Deutsche Bank",
    "UBS", "HSBC", "BlackRock", "Zoom", "Slack", "Splunk", "NetApp", "Adobe",
    "De Shaw", "Two Sigma", "Citadel", "Jane Street", "Optiver",
    "Hudson River Trading", "Samsung R&D", "Samsung Research", "Sprinklr",
    "MakeMyTrip", "Nykaa", "PolicyBazaar", "Ola", "Uber", "Atlassian",
)


def _build_reputation() -> tuple[dict[str, tuple[str, float]], list[tuple[re.Pattern[str], str, float]]]:
    table: dict[str, tuple[str, float]] = {}
    for name in _GLOBAL_LEADERS:
        table[norm_company(name)] = (name, 1.0)
    for name in _MAJOR_COMPANIES:
        table.setdefault(norm_company(name), (name, 0.9))
    ordered = sorted(table.items(), key=lambda kv: len(kv[0]), reverse=True)
    patterns = [
        (re.compile(r"(?:^| )" + re.escape(key) + r"(?: |$)"), disp, score)
        for key, (disp, score) in ordered
        if key
    ]
    return table, patterns


_REPUTATION_TABLE, _REP_PATTERNS = _build_reputation()


def reputation_label(score: float) -> str:
    if score >= 1.0:
        return "Global tech leader"
    if score >= 0.9:
        return "Major established company"
    if score >= 0.8:
        return "Established company"
    return "Unverified company"


def lookup_reputation(company: str) -> tuple[str, float, str] | None:
    """Return (canonical display name, score, label) or None if not on the list."""
    norm = norm_company(company)
    if not norm:
        return None
    for pat, disp, score in _REP_PATTERNS:
        if pat.search(norm):
            return disp, score, reputation_label(score)
    return None


# --------------------------------------------------------------------------- #
# Role / internship patterns
# --------------------------------------------------------------------------- #
INTERN_TITLE_RE = re.compile(
    r"\b(?:intern(?:ship)?s?|co[-\s]?op|working\s+student|werkstudent(?:in)?|"
    r"praktikant(?:in)?|praktikum|placement\s+(?:student|year|intern)|"
    r"summer\s+(?:analyst|associate)|student\s+(?:trainee|assistant|worker)|"
    r"apprentice(?:ship)?|industrial\s+trainee)\b",
    re.IGNORECASE,
)

STRONG_TECH_RE = re.compile(
    r"\b(?:software|swe|sde|sdet|developer|programmer|full[-\s]?stack|"
    r"front[-\s]?end|back[-\s]?end|backend|frontend|devops|sre|site\s+reliability|"
    r"cloud|cyber(?:security)?|security|penetration|qa|quality\s+assurance|"
    r"test\s+automation|automation\s+engineer|data\s+engineer(?:ing)?|"
    r"data\s+scien(?:ce|tist)|data\s+analyst|data\s+analytics|business\s+intelligence|"
    r"machine\s+learning|ml\s+engineer|ai\s+engineer|ai\s+research|"
    r"artificial\s+intelligence|deep\s+learning|nlp|natural\s+language|"
    r"computer\s+vision|research\s+scientist|research\s+engineer|"
    r"algorithm|embedded|firmware|robotics|quant(?:itative)?|platform\s+engineer|"
    r"mobile|android|ios|flutter|blockchain|web3|game(?:play)?|graphics|"
    r"bioinformatics|computational|information\s+technology|computer\s+science|"
    r"technical|technology|solution\s+architect|solutions\s+architect|"
    r"systems\s+engineer|network\s+engineer|database|dba|it\s+intern|"
    r"web\s+develop(?:er|ment)|software\s+development|computer\s+engineering|"
    r"electronics)\b",
    re.IGNORECASE,
)

WEAK_TECH_RE = re.compile(
    r"\b(?:engineer|engineering|scientist|analyst|analytics|architect|consultant|"
    r"specialist|technician|technologist|researcher|research)\b",
    re.IGNORECASE,
)

SUBJECT_TECH_RE = re.compile(
    r"\b(?:data|analytics|ai|ml|cloud|software|web|mobile|systems?|network(?:ing)?|"
    r"security|test(?:ing)?|qa|database|technology|computer|information|digital)\b",
    re.IGNORECASE,
)

NON_TECH_RE = re.compile(
    r"\b(?:marketing|sales|business\s+development|human\s+resources|hr|recruiter|"
    r"recruiting|talent|accounting|accountant|finance|financial|audit|tax|legal|"
    r"counsel|supply\s+chain|procurement|logistics|warehouse|area\s+manager|"
    r"customer\s+service|customer\s+support|content|social\s+media|brand|"
    r"communications|public\s+relations|graphic\s+design|ux\s+design|ui\s+design|"
    r"product\s+design|fashion|merchandising|retail|store\s+manager|admin(?:istrative)?|"
    r"receptionist|facilities|real\s+estate|insurance|nurse|nursing|clinical|"
    r"pharma(?:cy)?|teacher|tutor|copywriter|video\s+editor|photographer|"
    r"community\s+manager|event|partnerships|collections?|accounts\s+(?:receivable|payable)|"
    r"credit\s+control|revenue\s+cycle|treasury|bookkeeping|payroll|vendor\s+management)\b",
    re.IGNORECASE,
)

# Unambiguous non-tech phrases that contain a word that is otherwise a strong
# tech keyword (e.g. "Data Center Security" is physical security, not cyber).
_NON_TECH_PHRASE_RE = re.compile(
    r"\b(?:data\s+cent(?:er|re)\s+security|physical\s+security|security\s+guard|"
    r"data\s+cent(?:er|re)\s+(?:operations|technician)|facilities\s+security)\b",
    re.IGNORECASE,
)

_TECH_DESC_HINT_RE = re.compile(
    r"\b(?:computer\s+science|software\s+(?:engineering|development)|programming|"
    r"coding|python|java(?:script)?|c\+\+|sql|machine\s+learning|data\s+structures|"
    r"algorithms|api|git|linux)\b",
    re.IGNORECASE,
)


GRAD_ONLY_TITLE_RE = re.compile(
    r"(?:\bph\.?\s?d\b\.?|\bdoctor(?:al|ate)\b|\bmaster['’]s\b|\bmba\b|\bj\.?d\.?\b|"
    r"\bms\s*/\s*ph\.?\s?d\b|\bm\.?s\.?\s+intern\b)",
    re.IGNORECASE,
)


def is_graduate_only_title(title: str) -> bool:
    """True for PhD / doctoral / MBA / Master's-only internship titles."""
    return bool(GRAD_ONLY_TITLE_RE.search(title or ""))


def is_internship_title(title: str) -> bool:
    return bool(INTERN_TITLE_RE.search(title or ""))


def is_tech_role(title: str, description: str = "") -> tuple[bool, bool]:
    """Return (is_tech, is_strong_title_match)."""
    t = title or ""
    if _NON_TECH_PHRASE_RE.search(t):
        return False, False
    if STRONG_TECH_RE.search(t):
        return True, True
    if NON_TECH_RE.search(t):
        return False, False
    desc = (description or "")[:5000]
    if WEAK_TECH_RE.search(t):
        core = [
            sk for sk, _ in find_skills(desc)
            if sk.category in CORE_CATEGORIES
        ]
        if len(core) >= 2 or _TECH_DESC_HINT_RE.search(desc):
            return True, False
        return False, False
    if SUBJECT_TECH_RE.search(t):
        core = [sk for sk, _ in find_skills(desc) if sk.category in CORE_CATEGORIES]
        if core or _TECH_DESC_HINT_RE.search(desc):
            return True, False
    return False, False


# --------------------------------------------------------------------------- #
# Year-of-study, degree and experience eligibility
# --------------------------------------------------------------------------- #
_YEAR_ORDINALS = {1: "1st", 2: "2nd", 3: "3rd", 4: "4th"}


def year_ordinal(n: int) -> str:
    """Return "1st" .. "4th" (or "5th" ...) for a year of study."""
    n = int(n or 0)
    if n <= 0:
        return ""
    return _YEAR_ORDINALS.get(n) or f"{n}th"


def year_label(n: int) -> str:
    """"2nd year" style label for the configured year of study."""
    ordn = year_ordinal(n)
    return f"{ordn} year" if ordn else ""


@dataclass(frozen=True)
class YearFit:
    """Result of comparing a posting's stated year-of-study rules with yours."""

    status: str = "unstated"  # eligible | unstated | mismatch
    category: str = ""        # graduation_year | recent_grad | explicit | all_years | final_year | other_year | graduate_only | high_school
    reason: str = ""
    evidence: str = ""


@dataclass(frozen=True)
class DegreeFit:
    ok: bool = True
    reason: str = ""
    evidence: str = ""


_ABBREV_FIXES = (
    ("ph.d.", "phd"),
    ("m.b.a.", "mba"),
    ("m.s.", "ms"),
    ("b.s.", "bs"),
    ("b.a.", "ba"),
    ("m.a.", "ma"),
    ("b.tech.", "btech"),
    ("b.tech", "btech"),
    ("m.tech.", "mtech"),
    ("m.tech", "mtech"),
    ("b.e.", "be degree"),
)


def _elig_norm(text: str) -> str:
    t = (text or "").lower()
    t = (
        t.replace("\u2019", "'").replace("\u2018", "'")
        .replace("\u2013", "-").replace("\u2014", "-").replace("\u00a0", " ")
    )
    for src, dst in _ABBREV_FIXES:
        t = t.replace(src, dst)
    return t


def _sentences(text: str) -> list[str]:
    return [
        s.strip()
        for s in re.split(r"(?<=[.!?])\s+|\n+|\s+[•|]\s+", text)
        if s.strip()
    ]


def _clip(text: str, limit: int = 180) -> str:
    s = one_line(text)
    return s if len(s) <= limit else s[: limit - 1] + "…"


_GRAD_TRIGGER_RE = re.compile(
    r"\b(?:graduat(?:ing|ion)|graduate\s+(?:in|by|with|from)|class\s+of|batch\s+of|"
    r"passing\s+out(?:\s+in)?|passed\s+out(?:\s+in)?|graduates?\s+(?:in|by|of))\b"
    r"|\b20\d\d\s+(?:graduates?|batch|passouts?)\b"
)
_GRAD_YEAR_RE = re.compile(r"\b(20\d{2})\b")
_GRAD_WINDOW = 130
# "graduating 2027 or later", "from 2027", "after July 2027", "graduating
# between 2028 and 2030": these are open-ended or ranges, not a single batch.
_GRAD_INCLUSIVE_LOWER_RE = re.compile(
    r"\b(20\d{2})\s*(?:\+|(?:or|and)\s+(?:later|after|beyond|above|newer)|onwards?|onward)\b"
    r"|\b(?:from|since|starting(?:\s+in)?|no\s+earlier\s+than|not\s+before|"
    r"earliest(?:\s+(?:of|in))?|minimum(?:\s+(?:of|graduation\s+year))?)\s+"
    r"(?:[a-z]{3,9}\s+){0,2}(20\d{2})\b"
)
_GRAD_EXCLUSIVE_LOWER_RE = re.compile(
    r"\b(?:later\s+than|after)\s+(?:[a-z]{3,9}\s+){0,2}(20\d{2})\b"
)
_GRAD_RANGE_RE = re.compile(
    r"\bbetween\s+(?:[a-z]{3,9}\s+){0,2}(20\d{2})\s*(?:-|to|and|through|thru)\s+"
    r"(?:[a-z]{3,9}\s+){0,2}(20\d{2})\b"
)
# A graduation year explicitly marked as a preference is not a hard mismatch.
_GRAD_PREF_AFTER_RE = re.compile(
    r"^\s*(?:\(\s*)?(?:is\s+|are\s+)?(?:(?:graduates?|students?|batch)\s+)?"
    r"(?:preferred|desired|a\s+plus|an?\s+advantage|optional|nice\s+to\s+have)\b"
)
_GRAD_PREF_BEFORE_RE = re.compile(
    r"(?:\bprefer(?:red|ably)?|\bdesired|\bideally)\s*[:,-]?\s*"
    r"(?:(?:candidates?|applicants?|students?)\s+)?"
    r"(?:(?:who\s+are\s+)?graduat(?:ing|ion)\s+(?:in|of|by)?\s*)?"
    r"(?:(?:graduation\s+)?(?:year|date|class|batch)\s*(?:of|in|:)?\s*)?$"
)
# Pre-university / high-school roles are below the configured degree level.
_HIGH_SCHOOL_RE = re.compile(
    r"\bhigh[\s-]school\s+(?:interns?|internships?|students?|scholars?|fellows?|"
    r"seniors?|juniors?|sophomores?|freshm[ae]n|graduates?)\b"
    r"|\bhigh[\s-]schoolers?\b"
    r"|\b(?:currently\s+)?(?:enrolled|attending)\s+(?:in\s+)?(?:a\s+)?high[\s-]school\b"
)
_FINAL_YEAR_RE = re.compile(r"\b(?:pre[\s-]?final|penultimate|final)[\s-]?year\b")
_FINAL_NOT_YEAR_RE = re.compile(
    r"^\s*(?:project|thesis|dissertation|capstone|seminar|exam)\b"
)
_PREFERENCE_RE = re.compile(
    r"\b(?:preferred|prefer|a\s+plus|advantage|encouraged|welcome|optional|"
    r"not\s+required|need\s+not)\b"
)
# Recent-grad roles ask for graduates who finished in the last few years (for a
# 2nd-year student, a 2024–2026 batch). They are a batch mismatch, but kept as a
# soft caveat instead of a hard rejection so the user can decide.
_RECENT_GRAD_RE = re.compile(
    r"\brecent\s+(?:college\s+|university\s+)?grad(?:uate)?s?\b|"
    r"\brecently\s+graduated\b|\bnew\s+grad(?:uate)?s?\b|"
    r"\bfresh\s+(?:graduate|grad)s?\b"
)
_NEGATED_RE = re.compile(
    r"\b(?:not|no|never|open\s+to\s+all|regardless|irrespective|except)\b[^.\n]{0,35}$"
)
_YEAR_WORD_RE = r"(?:first|1st|second|2nd|third|3rd|fourth|4th)"
_YEAR_MENTION_RE = re.compile(
    r"\b(first|1st|second|2nd|third|3rd|fourth|4th)\s*[-]?\s*year\b"
    r"|\byear\s+(1|2|3|4)\b"
    # Also pick up each ordinal in lists like "2nd and 3rd year" or
    # "first, second or third year" so an accepted year is not missed.
    rf"|\b({_YEAR_WORD_RE})\b(?=(?:\s*(?:,|and|or|/|&|-|to)\s*{_YEAR_WORD_RE})*\s*[-]?\s*year\b)"
)
_YEAR_TOKEN = {
    "first": 1, "1st": 1, "second": 2, "2nd": 2,
    "third": 3, "3rd": 3, "fourth": 4, "4th": 4,
    "1": 1, "2": 2, "3": 3, "4": 4,
}
_YEAR_CONTEXT_RE = re.compile(
    r"\b(?:students?|undergrads?|undergraduates?|bachelors?|colleges?|"
    r"universit(?:y|ies)|univ|pursuing|enrolled|engineering|btech|degree|"
    r"academic|semester|coursework|cohort|batch|candidates?|applicants?|"
    r"sophomores?|freshm[ae]n|juniors?|seniors?)\b"
)
_ALL_YEARS_RE = re.compile(
    r"\b(?:all\s+(?:years|batches|graduation\s+years|academic\s+years|student\s+years)|"
    r"any\s+(?:year|batch|graduation\s+year)|all\s+students|open\s+to\s+all|"
    r"no\s+(?:year|batch)\s+restriction|first\s+to\s+fourth\s+year|"
    r"1st\s*(?:-|to|through|thru)\s*(?:4th|fourth)\s+year)\b"
)
# Description-level graduate-only rules (narrow on purpose; title-level PhD/MBA
# rules are handled separately by is_graduate_only_title).
_GRAD_ONLY_DESC_RE = re.compile(
    r"\b(?:only\s+(?:open\s+)?(?:to|for)\s+(?:phd|doctoral|master'?s|mba|graduate)\b|"
    r"(?:phd|doctoral|master'?s|mba|graduate)\s+(?:students?|candidates?)\s+only\b|"
    r"(?:must\s+be\s+(?:currently\s+)?(?:enrolled|pursuing)|currently\s+(?:enrolled|pursuing))\s+"
    r"(?:in\s+)?(?:a\s+|an\s+)?(?:phd|doctoral|master'?s|mba|ms|graduate)\b"
    r"(?!\s*(?:or|/)\s*(?:a\s+)?(?:bachelor|bs|undergrad)))"
)


def assess_year_eligibility(
    title: str,
    description: str,
    *,
    year_of_study: int,
    graduation_year: int = 0,
) -> YearFit:
    """Compare a posting's stated year/batch rules with the student's year.

    The check is deliberately evidence-based:
      * explicit final/pre-final-year, other-year-only, graduate-only or
        graduating-batch (not your graduation year) signals -> ``mismatch``
      * explicit acceptance of your year, all-years wording or your graduation
        year -> ``eligible``
      * nothing stated -> ``unstated`` (stays visible, marked "verify")
    """
    n = int(year_of_study or 0)
    if n <= 0:
        return YearFit(status="unstated", reason="Year of study not configured")
    grad_year = int(graduation_year or 0)
    title_norm = _elig_norm(title or "")
    text = f"{title_norm}\n{_elig_norm(description or '')}"

    grad_bad: list[tuple[str, list[int], str]] = []
    grad_yes: list[str] = []
    grad_only: list[str] = []
    recent_sents: list[str] = []
    high_school: list[str] = []
    final_bad: list[str] = []
    other_bad: list[tuple[str, list[int]]] = []
    yes: list[tuple[str, str]] = []

    for sent in _sentences(text):
        if _GRAD_ONLY_DESC_RE.search(sent):
            grad_only.append(sent)
        if _RECENT_GRAD_RE.search(sent) and not _PREFERENCE_RE.search(sent):
            recent_sents.append(sent)
        if _HIGH_SCHOOL_RE.search(sent):
            high_school.append(sent)
        if _ALL_YEARS_RE.search(sent):
            yes.append(("all_years", sent))

        gm = _GRAD_TRIGGER_RE.search(sent)
        if gm and grad_year > 0:
            window = sent[gm.start(): gm.end() + _GRAD_WINDOW]
            years: list[int] = []
            for ym in _GRAD_YEAR_RE.finditer(window):
                abs_start = gm.start() + ym.start()
                abs_end = gm.start() + ym.end()
                before = sent[max(0, abs_start - 40): abs_start]
                after = sent[abs_end: abs_end + 40]
                if _GRAD_PREF_AFTER_RE.match(after) or _GRAD_PREF_BEFORE_RE.search(before):
                    continue
                years.append(int(ym.group(1)))
            if years:
                inclusive_lower = [
                    int(m.group(1) or m.group(2))
                    for m in _GRAD_INCLUSIVE_LOWER_RE.finditer(window)
                ]
                exclusive_lower = [
                    int(m.group(1)) for m in _GRAD_EXCLUSIVE_LOWER_RE.finditer(window)
                ]
                ranges = [
                    tuple(sorted((int(m.group(1)), int(m.group(2)))))
                    for m in _GRAD_RANGE_RE.finditer(window)
                ]
                lower_ok = any(grad_year >= y for y in inclusive_lower) or any(
                    grad_year > y for y in exclusive_lower
                )
                range_ok = any(lo <= grad_year <= hi for lo, hi in ranges)
                equal_exclusive = grad_year in exclusive_lower and not any(
                    grad_year >= y for y in inclusive_lower
                )
                if inclusive_lower or exclusive_lower:
                    qualifies = lower_ok or range_ok or (
                        grad_year in years and not equal_exclusive and lower_ok
                    )
                else:
                    qualifies = grad_year in years or range_ok
                if qualifies:
                    grad_yes.append(sent)
                else:
                    detail = ""
                    if equal_exclusive:
                        detail = f"Posting asks for graduates after {grad_year}; you graduate in {grad_year}"
                    elif inclusive_lower or exclusive_lower:
                        bound = max(inclusive_lower + exclusive_lower)
                        word = "after" if bound in exclusive_lower and bound not in inclusive_lower else "from"
                        detail = f"Posting asks for graduates {word} {bound}; you graduate in {grad_year}"
                    grad_bad.append((sent, years, detail))

        mentions: list[int] = []
        for ym in _YEAR_MENTION_RE.finditer(sent):
            token = ym.group(1) or ym.group(2) or ym.group(3) or ""
            value = _YEAR_TOKEN.get(token)
            if not value:
                continue
            ctx = sent[max(0, ym.start() - 65): ym.end() + 65]
            in_title = bool(title_norm) and ym.group(0) in title_norm
            if not in_title and not _YEAR_CONTEXT_RE.search(ctx):
                continue
            after = sent[ym.end(): ym.end() + 35]
            if _PREFERENCE_RE.search(after):
                continue
            mentions.append(value)
        has_own_year = n in mentions
        if has_own_year:
            yes.append(("explicit", sent))

        for fm in _FINAL_YEAR_RE.finditer(sent):
            after_raw = sent[fm.end():]
            if _FINAL_NOT_YEAR_RE.match(after_raw):
                continue
            after = after_raw[:45]
            before = sent[max(0, fm.start() - 55): fm.start()]
            if _PREFERENCE_RE.search(after) or _NEGATED_RE.search(before):
                continue
            # "final-year" is the last year; fine only when this sentence also
            # names the candidate's year (e.g. "2nd and final year students").
            if has_own_year or n == 4:
                continue
            final_bad.append(sent)

        other = sorted({v for v in mentions if v != n})
        if other and not has_own_year and n != 4:
            other_bad.append((sent, other))

    if grad_only:
        return YearFit(
            "mismatch", "graduate_only",
            "Posting is limited to PhD / Master's / MBA students",
            _clip(grad_only[0]),
        )
    if high_school:
        return YearFit(
            "mismatch", "high_school",
            "Posting is limited to high-school students",
            _clip(high_school[0]),
        )
    explicit_yes = any(category in {"explicit", "all_years"} for category, _ in yes)
    if final_bad and not explicit_yes:
        return YearFit(
            "mismatch", "final_year",
            "Posting asks for final-year or pre-final-year students",
            _clip(final_bad[0]),
        )
    if other_bad and not explicit_yes:
        sent, years = other_bad[0]
        yrs = ", ".join(f"{year_ordinal(y)} year" for y in years)
        return YearFit(
            "mismatch", "other_year",
            f"Posting is limited to {yrs} students; you are in {year_label(n)}",
            _clip(sent),
        )
    if grad_bad and not grad_yes:
        sent, years, detail = grad_bad[0]
        joined = "/".join(str(y) for y in sorted(set(years)))
        recent_window = bool(grad_year) and all(y <= grad_year - 3 for y in years)
        recent_mentioned = any(_RECENT_GRAD_RE.search(s) for s, _, _ in grad_bad)
        if recent_window or recent_mentioned:
            return YearFit(
                "mismatch", "recent_grad",
                f"Posting targets recent graduates ({joined} batch); you graduate in {grad_year}",
                _clip(sent),
            )
        return YearFit(
            "mismatch", "graduation_year",
            detail or f"Posting asks for {joined} graduates; you graduate in {grad_year}",
            _clip(sent),
        )
    if recent_sents and not grad_yes:
        return YearFit(
            "mismatch", "recent_grad",
            f"Posting targets recent graduates; you graduate in {grad_year}",
            _clip(recent_sents[0]),
        )
    if grad_yes:
        return YearFit(
            "eligible", "graduation_year",
            f"Posting accepts {grad_year} graduates", _clip(grad_yes[0]),
        )
    for category, sent in yes:
        if category == "explicit":
            return YearFit(
                "eligible", "explicit",
                f"Posting explicitly accepts {year_label(n)} students",
                _clip(sent),
            )
    for category, sent in yes:
        return YearFit(
            "eligible", "all_years", "Posting is open to all years", _clip(sent)
        )
    return YearFit("unstated", "", "", "")


def _year_gate_label(n: int) -> str:
    return f"{year_label(n)} eligible" if year_ordinal(n) else "Year eligible"


# Degree gate: reject only explicit degree-field requirements that exclude
# B.Tech/B.E. CS/IT students. Conservative: optional/preferred degrees and
# "any discipline" wording are never rejected.
_DEGREE_FIELD_RE = re.compile(
    r"(?:degree|major|bachelor(?:'s)?(?:\s+degree)?|master(?:'s)?(?:\s+degree)?|"
    r"btech|mtech|be\s+degree|bsc|bs|ba|ms|mba|phd|doctorate|undergraduate)"
    r"\s+(?:in|of)\s+([^.;\n]{2,90})"
    r"|(?:pursuing|enrolled(?:\s+in)?|studying(?:\s+for)?|working\s+tow(?:a|ar)ds?)\s+"
    r"(?:a\s+|an\s+)?(?:bachelor(?:'s)?|master(?:'s)?|degree|btech|mtech|be\s+degree|"
    r"bsc|bs|ba|ms|mba|phd|doctorate)"
    r"[^.;\n]{0,25}?\b(?:in|of)\s+([^.;\n]{2,90})"
)
_DEGREE_PREFIX_RE = re.compile(
    r"^(?:science|arts|technology|engineering|commerce|business\s+administration)\s+in\s+"
)
_DEGREE_ALLOWED_RE = re.compile(
    r"\b(?:computer|software|information\s+technology|\bit\b|data\s+science|"
    r"artificial\s+intelligence|machine\s+learning|technical|stem|"
    r"mathematics?|maths|statistics|statistical|quantitative|physics|analytics|"
    r"information\s+systems|informatics|any\s+discipline|any\s+field|"
    r"all\s+disciplines|equivalent|interdisciplinary|electrical|electronics|"
    r"communication)\b"
)
_DEGREE_DISALLOWED_RE = re.compile(
    r"\b(?:law|legal|juris\s+doctor|accounting|accountancy|finance|financial|"
    r"economics|business\s+administration|business|commerce|marketing|"
    r"communications?|journalism|public\s+relations|graphic\s+design|design|"
    r"fashion|fine\s+arts?|art|architecture|nursing|medicine|medical|pharmacy|"
    r"public\s+health|psychology|sociology|social\s+work|hospitality|tourism|"
    r"human\s+resources|supply\s+chain|logistics|procurement|mechanical|"
    r"civil|chemical|aerospace|aeronautical|petroleum|mining|metallurg\w*)\b"
)


def assess_degree_fit(title: str, description: str) -> DegreeFit:
    """Reject postings that explicitly require a non-CS/IT degree field."""
    text = _elig_norm(f"{title or ''}\n{description or ''}")
    for sent in _sentences(text):
        for m in _DEGREE_FIELD_RE.finditer(sent):
            field = (m.group(1) or m.group(2) or "").strip()
            if not field:
                continue
            field = _DEGREE_PREFIX_RE.sub("", field).strip(" ,:")
            around = sent[max(0, m.start() - 20): m.end() + 45]
            if _PREFERENCE_RE.search(around):
                continue
            if _DEGREE_ALLOWED_RE.search(field):
                continue
            if not _DEGREE_DISALLOWED_RE.search(field):
                continue
            return DegreeFit(
                False,
                f"posting asks for a degree in {_clip(field, 90)}",
                _clip(sent),
            )
    return DegreeFit(True)


_PRIOR_EXP_PATTERNS = (
    re.compile(
        r"\b(?:prior|previous)\s+(?:internship|work|professional|industry|relevant|"
        r"full[- ]time)(?:\s+[a-z]+)?\s+experience\b[^.\n]{0,40}?"
        r"\b(?:required|necessary|essential|mandatory|expected)\b"
    ),
    re.compile(
        r"\b(?:must|should)\s+(?:have|possess)\s+(?:prior|previous|some|relevant|"
        r"professional|industry|hands[- ]on|practical)?\s*(?:[a-z]+\s+){0,2}"
        r"(?:experience|internship)"
    ),
    re.compile(
        r"\b(?:at\s+least|minimum(?:\s+of)?|min\.?)\s+(?:[1-9]|one|two|three|\d)\+?\s*"
        r"(?:-\s*\d+\s*)?years?\s+(?:of\s+)?(?:[a-z]+\s+){0,3}experience\b"
    ),
    re.compile(
        r"\b(?:[1-9]|one|two|three)\+?\s*(?:-\s*[0-9]+\s*)?years?\s+(?:of\s+)?"
        r"(?:professional|industry|work|relevant|full[- ]time|hands[- ]on|software|"
        r"engineering|development)\s+(?:[a-z]+\s+){0,2}experience\b"
    ),
    re.compile(
        r"\b(?:prior|previous)\s+internship(?:\s+experience)?\b[^.\n]{0,30}?"
        r"\b(?:required|mandatory|necessary|essential)\b"
    ),
    re.compile(
        r"\b(?:required|must\s+have|need)\b[^.\n]{0,25}?"
        r"\b(?:prior|previous)\s+internship\b"
    ),
)
_PRIOR_EXP_NEG_RE = re.compile(
    r"\b(?:no|not|without|none|zero)\b[^.\n]{0,35}\b(?:prior|previous|experience|internship)\b"
    r"|\b(?:prior|previous|professional|work|relevant|internship|experience)\b"
    r"[^.\n]{0,35}\bnot\s+(?:required|necessary|needed|mandatory)\b"
    r"|\bno\s+experience\s+(?:required|needed)\b|\bfreshers?\b|\b0\s*-\s*[12]\s*years?\b"
)
_CGPA_PATTERNS = (
    re.compile(r"\b(?:cgpa|gpa)\b[^.\n]{0,35}?\b(\d+(?:\.\d+)?)\b"),
    re.compile(r"\b(\d+(?:\.\d+)?)\s*(?:\+\s*)?(?:cgpa|gpa)\b"),
)


def detect_prior_experience(text: str) -> str:
    """Return evidence when a posting explicitly asks for prior experience."""
    for sent in _sentences(_elig_norm(text or "")):
        if _PRIOR_EXP_NEG_RE.search(sent):
            continue
        for pat in _PRIOR_EXP_PATTERNS:
            m = pat.search(sent)
            if m:
                return _clip(m.group(0), 90)
    return ""


def detect_cgpa_cutoff(text: str) -> str:
    """Return evidence when a posting mentions a CGPA/GPA requirement."""
    for sent in _sentences(_elig_norm(text or "")):
        for pat in _CGPA_PATTERNS:
            m = pat.search(sent)
            if m:
                return _clip(m.group(0), 60)
    return ""


def year_gate_label(year_of_study: int) -> str:
    """Human label for an eligible posting: "2nd year eligible"."""
    return _year_gate_label(year_of_study)


# --------------------------------------------------------------------------- #
# Scam / fee / pay signals
# --------------------------------------------------------------------------- #
SCAM_PATTERNS: tuple[tuple[str, re.Pattern[str], bool], ...] = (
    (
        "Asks for a registration / processing / security-deposit fee",
        re.compile(
            r"\b(?:registration|processing|application|onboarding|security|refundable)\s+"
            r"(?:fee|fees|charges?|deposit)\b"
            r"|\bpay\s+(?:a\s+|the\s+)?(?:fee|deposit|charge|amount)\b"
            r"|\bfee\s+of\s+(?:rs\.?|inr|₹|\$|usd)\b",
            re.IGNORECASE,
        ),
        True,
    ),
    (
        "Asks for a training / kit / certificate fee",
        re.compile(
            r"\b(?:training|course|kit|material|certificate|certification|software|laptop)\s+"
            r"(?:fee|fees|charges?|cost)\b"
            r"|\b(?:paid|buy|purchase)\s+(?:training|course|certificate)\b",
            re.IGNORECASE,
        ),
        True,
    ),
    (
        "Payment via UPI / personal transfer / crypto",
        re.compile(
            r"\b(?:pay|send|transfer|deposit)\b[^.\n]{0,40}\b(?:upi|gpay|google\s+pay|"
            r"phonepe|paytm|gift\s+card|bitcoin|usdt|western\s+union|moneygram)\b"
            r"|\b(?:upi\s+id|upi\s+number|personal\s+(?:bank|upi|account))\b",
            re.IGNORECASE,
        ),
        True,
    ),
    (
        "Guaranteed placement / income promise",
        re.compile(
            r"\b(?:guaranteed?\s+(?:placement|internship|job|offer)|"
            r"100\s*%\s+(?:job|placement|internship)|job\s+guarantee|"
            r"placement\s+guarantee|weekly\s+income|daily\s+payout)\b"
            r"|\bearn\s+(?:up\s+to\s+)?(?:rs\.?|inr|₹|\$)?\s?\d[\d,]*\s*"
            r"(?:per\s+day|daily|/day|per\s+week|weekly|per\s+month|monthly)\b",
            re.IGNORECASE,
        ),
        True,
    ),
    (
        "Contact only via WhatsApp / Telegram",
        re.compile(
            r"\b(?:whatsapp|telegram)\b[^.\n]{0,25}\b(?:us|me|at|on|number|group|channel)\b"
            r"|\b(?:contact|message|dm|reach|join)\b[^.\n]{0,30}\b(?:whatsapp|telegram)\b",
            re.IGNORECASE,
        ),
        True,
    ),
    (
        '"No experience required" + pay promise',
        re.compile(
            r"\b(?:no\s+experience\s+(?:required|needed)|fresher[s]?\s+(?:welcome|can\s+apply))\b"
            r"[^.\n]{0,80}\b(?:earn|salary|stipend|income|pay)\b",
            re.IGNORECASE,
        ),
        True,
    ),
    (
        "Contact is a free email address (no company domain)",
        re.compile(
            r"\b[\w.+-]+@(?:gmail|yahoo|outlook|hotmail|rediffmail|protonmail|"
            r"proton\.me|icloud|aol|zoho)\.com\b",
            re.IGNORECASE,
        ),
        False,
    ),
    (
        "Mentions Aadhaar / PAN / bank documents — verify before sharing",
        re.compile(
            r"\b(?:aadhaar|aadhar|pan\s+card|passport\s+(?:copy|number)|"
            r"cancelled\s+cheque|bank\s+(?:details|account))\b",
            re.IGNORECASE,
        ),
        False,
    ),
)

URL_SHORTENERS = {
    "bit.ly", "tinyurl.com", "t.co", "goo.gl", "cutt.ly", "rb.gy", "is.gd",
    "shorturl.at", "ow.ly", "buff.ly", "rebrand.ly", "lnkd.in", "t.ly",
    "rb.link", "s.id", "clck.ru",
}

UNPAID_RE = re.compile(
    r"\b(?:unpaid|without\s+(?:pay|compensation|stipend|salary)|"
    r"no\s+(?:stipend|salary|compensation|pay)|"
    r"stipend\s*[:\-]?\s*(?:nil|none|0|zero|unpaid)|"
    r"volunteer\s+(?:intern|internship)|credit[-\s]?only|"
    r"only\s+(?:college\s+)?credit)\b",
    re.IGNORECASE,
)

PAID_RE = re.compile(
    r"\b(?:paid\s+(?:internship|intern|summer\s+intern)|competitive\s+(?:pay|salary|compensation)|"
    r"stipend\s*[:\-]?\s*(?:rs\.?|inr|₹|\$|usd)?\s?\d|"
    r"salary\s*[:\-]?\s*(?:rs\.?|inr|₹|\$|usd)?\s?\d|"
    r"(?:rs\.?|inr|₹|\$|usd|€|£)\s?\d[\d,.]*\s*(?:k\b|lpa|lakhs?|per\s+(?:hour|month|year)|/\s?(?:hr|hour|month|year|mo|yr))?"
    r"|per\s+hour|hourly\s+(?:rate|pay|wage)|monthly\s+stipend|"
    r"stipend\b|salary\b|compensation\b)\b",
    re.IGNORECASE,
)


def detect_pay(salary_field: str, description: str) -> tuple[str, str]:
    """Return (pay_status, evidence) where pay_status is paid | unpaid | unknown."""
    salary = one_line(salary_field or "")
    text = description or ""

    # Explicit unpaid wording: only trust it if there is no numeric salary field.
    m_unpaid = UNPAID_RE.search(text[:8000])
    if m_unpaid:
        if not (salary and re.search(r"\d", salary)):
            return "unpaid", truncate(one_line(m_unpaid.group(0)), 70)

    if salary and re.search(r"\d", salary) and not UNPAID_RE.search(salary):
        return "paid", truncate(salary, 80)

    m_paid = PAID_RE.search(text[:8000])
    if m_paid:
        return "paid", truncate(one_line(m_paid.group(0)), 80)
    return "unknown", ""


# Clause-level anti-scam boilerplate that must NOT be read as a scam request:
# "We will never ask you to pay a fee", "recruiters never ask for bank details".
# Split on sentence ends followed by whitespace (so emails like hr@gmail.com and
# decimals survive intact) and on contrast words, so a real request after "but"
# is still checked.
_CLAUSE_SPLIT_RE = re.compile(
    r"(?<=[.!?])\s+|\n+|\b(?:but|however|although|though|yet)\b", re.IGNORECASE
)
_SAFE_DISCLAIMER_RE = re.compile(
    r"\b(?:never|not|won't|will\s+not|do\s+not|don't|cannot|can't|does\s+not|doesn't|"
    r"no\s+one)\s+(?:ever\s+)?(?:ask|asks|request|requests|require|requires|charge|charges|"
    r"pay|send|share|provide|deposit|purchase|need|collect)\b"
    r"|\bno\s+(?:registration|application|processing|training|security|placement|joining)?\s*"
    r"(?:fee|fees|charges?|cost|payment)\b"
    r"|\bfee[-\s]?free\b|\bfree\s+of\s+(?:cost|charge)\b",
    re.IGNORECASE,
)


def _strip_safe_disclaimers(text: str) -> str:
    clauses = _CLAUSE_SPLIT_RE.split(text or "")
    kept = [c for c in clauses if c.strip() and not _SAFE_DISCLAIMER_RE.search(c)]
    return ". ".join(kept)


def find_scam_flags(text: str) -> list[tuple[str, bool]]:
    """Return [(label, is_hard)] for every scam signal found in *text*.

    Anti-scam disclaimers ("we never ask you to pay a fee") are neutralised
    before matching to avoid false positives on genuine companies' postings.
    """
    if not text:
        return []
    checked = _strip_safe_disclaimers(text)
    out: list[tuple[str, bool]] = []
    for label, pat, hard in SCAM_PATTERNS:
        if pat.search(checked):
            out.append((label, hard))
    return out
