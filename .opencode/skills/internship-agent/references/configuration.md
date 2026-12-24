# Configuration, scoring, and policy reference

Source of truth: `config.toml`, overridable by environment variables in `.env` (see table at the end) and some CLI flags. Core requires no API keys.

## Preferences and scoring (`[preferences]`, `[scoring]`)

| Key | Current default | Meaning |
|---|---|---|
| `prefer_remote` | `true` | Apply remote boost / remote-restriction penalty |
| `remote_boost` | `5.0` | Points added to remote roles open to India / worldwide |
| `remote_restricted_penalty` | `20.0` | Points subtracted from remote roles restricted to another region |
| `onsite_abroad_penalty` | `25.0` | Points subtracted from on-site/hybrid roles outside India (only when allowed) |
| `allow_jobs_outside_india` | `true` | Master switch for roles abroad: `true` allows remote-restricted roles with `-20`; `false` = India-eligible only |
| `allow_onsite_outside_india` | `false` | `false` = remote-only outside India (on-site/hybrid abroad rejected). `true` = also allow on-site/hybrid abroad with `-25` |
| `allow_paid_anywhere` | `true` | Paid roles allowed at any genuine company |
| `unpaid_only_reputable` | `true` | Unpaid roles only at reputable companies |
| `min_reputation_for_unpaid` | `0.8` | Reputation threshold for unpaid roles |
| `excluded_companies` | `[]` | Case-insensitive substring matches always rejected |
| `priority_companies` | `[]` | Optional boost list; empty treats reputable companies equally |
| `min_match_score` | `40.0` | Minimum score to count as a dashboard match |
| `notify_min_score` | `45.0` | Minimum score for email digest inclusion |
| `max_digest_items` | `20` | Digest cap after dedupe |
| `max_dashboard_items` | `150` | Dashboard cap |
| `freshness_grace_days` | `14` | Days before gentle score decay starts |
| `skill_weight` / `semantic_weight` / `role_weight` | `0.55 / 0.25 / 0.20` | Relevance weights (normalized if they do not sum to 1) |

### Score formula (0–100)

```
relevance = skill_weight   * skill_overlap
          + semantic_weight * semantic_similarity   # TF-IDF default; optional MiniLM embeddings
          + role_weight    * role_score             # 1.0 strong tech title, 0.7 weak title + tech description

quality   = 0.50 * source_trust      # official 1.0, curated 0.65, aggregator 0.5
          + 0.35 * company_reputation  # curated list (Google 1.0, Stripe 0.9, ...), official-ATS newcomer 0.55, unknown 0.4
          + 0.15 * pay_confidence      # paid 1.0, unknown 0.7, unpaid 0.25

score     = clamp((100 * (0.70 * relevance + 0.30 * quality) + location_adjust) * freshness, 0, 100)
```

- Location adjustments (India assumed): remote open to India/worldwide `+5`; on-site/hybrid in India `0`; remote restricted to another region `-20`; on-site/hybrid outside India `-25` when enabled. Remote roles abroad are eligible; on-site/hybrid abroad are rejected while `allow_onsite_outside_india = false`.
- Freshness: full score within 14 days of posting, then −0.004/day with floor 0.65.
- Remote detection trusts location/title wording (`Remote`, `Anywhere in the World`), explicit hybrid/on-site markers as non-remote, and for city-specific locations only explicit role-level description statements (not company boilerplate like "remote-first company").
- Semantic backend: `[embeddings] mode = "auto"` uses `sentence-transformers` when installed, otherwise pure-Python TF-IDF; `"off"` always uses TF-IDF. Optional local LLM explanations in `[llm]` are disabled by default and never required for scoring.

## Hard gates (job rejected → not eligible)

1. Title is not an internship.
2. Graduate-only title (PhD / doctoral / Master's / MBA / JD / MD).
3. Not a tech role — title patterns plus description fallback for ambiguous titles like `Research Intern` or `Data Intern`.
4. Scam/fee red flags: registration / processing / security-deposit / training / kit fee, UPI/personal transfer/crypto payment, guaranteed placement/income, "contact only on WhatsApp/Telegram", or "no experience required + pay promise".
5. Suspicious URL: non-`http(s)`, shorteners (`bit.ly`, ...), or raw IP addresses.
6. Company matches `excluded_companies`.
7. Unpaid at a company not reputable enough (when `unpaid_only_reputable = true`).
8. Location policy: on-site/hybrid outside India rejected when `allow_onsite_outside_india = false`; remote-restricted roles abroad allowed only when `allow_jobs_outside_india = true` (with `-20`).

Anti-scam boilerplate (e.g. "we will never ask you to pay a fee", "recruiters will never ask for bank details") is neutralized clause-by-clause before flags, so honest disclaimers do not trigger flags while a real request in a later sentence still does. Soft flags (free email contact, Aadhaar/PAN/bank docs mentioned) remain warnings in the digest.

## Sources (`[sources]` — 64 free, keyless)

| Source | Count | Tier |
|---|---|---|
| Greenhouse official ATS boards (`greenhouse` list) | 36 | official |
| Ashby official boards (`ashby` list) | 19 | official |
| Lever official board (`palantir`) | 1 | official |
| Amazon Jobs search API (`base_query=intern`) | 1 | official |
| Remotive, We Work Remotely, Himalayas, Jobicy, Working Nomads, RemoteOK | 6 | curated |
| Arbeitnow | 1 | aggregator |

Networking keys: `timeout_seconds = 25`, `max_jobs_per_feed = 500`, `max_details_per_board = 60`, `arbeitnow_pages = 2`. A failing source is isolated and listed in `sources_failed` in `docs/matches.json`; old jobs from failed sources stay active up to 7 days. LinkedIn public URL is best-effort and normally returns HTTP 999 — never a failure of the run.

## Profile and inbox (`[profile]`)

- `github_username = "AbhishekAmarvalli"` — public GitHub profile/repos/topics/README, no token required (optional `GITHUB_TOKEN` raises limits 60 → 5,000/hour).
- `linkedin_url = "https://www.linkedin.com/in/abhishekamarvalli/"` — best-effort only.
- `inbox_dir = "data/inbox"` — put any one of `linkedin_profile.pdf`, `.txt`, `.md`, `.json` (or any filename containing `linkedin` or starting with `resume`; newest wins). Raw exports are git-ignored.
- LinkedIn merge fills name/headline/location/summary/experience/education when present; skills are detected from LinkedIn + GitHub text with `internship_agent/taxonomy.py` (Python, Java, C++, SQL, Pandas, Machine Learning, LLM & Agents, Kotlin, DSA, ...).
- If no inbox export is available (e.g. clean CI checkout), the builder preserves LinkedIn-derived fields/skills from committed `data/profile.json` and records `sources.linkedin.status = "cached"`, `source = "profile.json"`. Never replace cached data with empty data.

## Embeddings, LLM, notifications, web

| Section / key | Default | Meaning |
|---|---|---|
| `[embeddings] mode` | `auto` | `auto` = sentence-transformers if installed else TF-IDF; `off` = TF-IDF only |
| `[embeddings] model` | `sentence-transformers/all-MiniLM-L6-v2` | Embedding model when used |
| `[llm] enabled` | `false` | Optional local TinyLlama explanations; not required |
| `[llm] model_path` | `models/tinyllama-...gguf` | Local model path (git-ignored) |
| `[notify] enabled` | `true` | Email digest on/off |
| `[notify] send_empty` | `false` | Send digest even with zero new matches |
| `[notify] timezone` | `Asia/Kolkata` | Display timezone |
| `[web] host` / `port` | `127.0.0.1` / `8765` | Local dashboard server |

## Environment variables (`.env` / host secrets)

Credentials live only in `.env` (git-ignored) or GitHub/host secrets. Never commit `.env`.

| Variable | Purpose |
|---|---|
| `MAIL_TO` | Digest recipient; workflow defaults `abhishekamarvalli@gmail.com` |
| `MAIL_FROM` | Sender. Leave empty: Resend uses `Internship Agent <onboarding@resend.dev>`, Gmail uses `SMTP_USER` |
| `RESEND_API_KEY` | Resend HTTPS API key (preferred for Actions; tried before SMTP) |
| `SMTP_HOST`, `SMTP_PORT`, `SMTP_SECURITY`, `SMTP_USER`, `SMTP_PASS` | Gmail SMTP settings; workflow defaults host/port/starttls/user and needs only `SMTP_PASS` |
| `GITHUB_TOKEN` | Optional GitHub API token for profile fetch; Actions supplies automatic token |
| `INTERN_AGENT_DATA_DIR`, `INTERN_AGENT_DOCS_DIR`, `INTERN_AGENT_HOME` | Optional path overrides |

`SMTP_SECURITY` accepts `starttls` (587), `ssl` (465), or `auto`. Resend free tier: 3,000 emails/month, 100/day; sandbox sender `onboarding@resend.dev` only sends to your own Resend account email unless a domain is verified. Gmail SMTP requires 2-Step Verification + App Password; GitHub-hosted runners may be disconnected by Gmail during AUTH — use Resend there.

## Tests and optional dependencies

- Tests: `python -X utf8 -m unittest discover -s tests -t .` — stdlib `unittest`, HTTP mocked, no network needed; CI on Python 3.11, 3.12, 3.13.
- Core deps: none beyond Python 3.11+ standard library.
- Optional: `pypdf` (LinkedIn PDF parsing), `sentence-transformers` (embeddings), `llama-cpp-python` (local LLM). They are listed in `requirements-optional.txt`; absence must always fall back gracefully (TF-IDF, no LLM).
