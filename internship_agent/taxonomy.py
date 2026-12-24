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
