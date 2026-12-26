# Internship Agent

A zero-cost, offline-capable internship matcher that builds a profile from your **GitHub + LinkedIn export**, pulls internships from **official company career boards and free remote-job feeds**, filters out explicit year/degree mismatches, scams, PhD-only and non-tech roles, ranks what is left for a 2nd-year B.Tech CSE student based in India, and sends a twice-daily email digest plus a static dashboard. It also ranks **paid open-source opportunities** — bounties/microtasks, mentorship programs, paid fellowships, sponsored project grants and prize hackathons — by your skills, learning goals and realistic pay, and aggregates an upcoming **Hackathons** section from trusted public listings (**Devpost, Devfolio, MLH, Unstop, DoraHacks, HackerEarth, Hack2skill, Kaggle and curated university tech fests**) that shows only events explicitly labelled Free by default, hides explicit eligibility mismatches, boosts solo/small-team-friendly events, keeps all themes equally and puts the prize pool first on every card.

- **Core runtime cost: $0.** The core agent uses only the Python 3.11+ standard library — no pip packages, no API keys, no paid services, no cloud LLM.
- **Offline-capable.** Profile and jobs are cached in SQLite (`data/agent.db`). `run --offline`, `score`, `oss --offline` and `hackathons --offline` work with no network; if every source fails, cached jobs are kept, live bounties fall back to a local cache (or the curated catalog), and hackathons reuse the per-source cache (each source is re-fetched only after `refresh_days = 7`, i.e. weekly; `--refresh-hackathons` forces a refresh).
- **Honest about limits.** "Free hosting for life" cannot be literally guaranteed (see [Free hosting caveats](#free-hosting-caveats)). Every match is a heuristic recommendation, not a guarantee of legitimacy — always open the official careers page and **never pay any fee**.

---

## What it does

```mermaid
flowchart LR
    %% ---------- 1 · Profile ----------
    subgraph PROFILE["1 · Profile inputs"]
        direction TB
        GH["GitHub public API<br/>repos · languages · topics · README"]
        LI["LinkedIn export<br/>data/inbox/ · PDF / TXT / JSON"]
        LP["LinkedIn public URL<br/>best-effort · HTTP 999 expected"]
    end

    GH --> PROF["data/profile.json<br/>skills · projects · experience"]

    %% ---------- 2 · Sources & fetch ----------
    subgraph SOURCES["2 · 65 free, keyless job sources"]
        direction TB
        ATS["Official ATS boards<br/>Greenhouse 36 · Ashby 19 · Lever 1"]
        AMZ["Amazon Jobs API<br/>base_query=intern"]
        FEEDS["Curated & aggregator feeds<br/>Astra · RemoteOK · Remotive · Himalayas · ..."]
    end

    PROF --> FETCH["Fetch & normalise<br/>concurrent · timeouts · failures isolated"]
    ATS --> FETCH
    AMZ --> FETCH
    FEEDS --> FETCH
    FETCH --> DB[("SQLite cache<br/>data/agent.db")]

    %% ---------- 3 · Verify & rank ----------
    subgraph RANK["3 · Verify & rank"]
        direction TB
        GATES["Hard gates<br/>year · degree · scam · non-tech · location"]
        SCORE["Score 0–100<br/>TF-IDF relevance + quality + location + freshness"]
        FILTER["Thresholds & dedupe<br/>match ≥ 40 · digest ≥ 45"]
        GATES --> SCORE --> FILTER
    end

    DB --> GATES
    PROF -.-> SCORE

    %% ---------- 4 · Outputs ----------
    FILTER --> DIGEST["Email digest<br/>new matches only"]
    FILTER --> DASH["Static dashboard<br/>docs/index.html"]

    DIGEST --> OUTBOX["Outbox preview<br/>data/outbox/"]
    DIGEST -->|"Resend HTTPS / Gmail SMTP"| MAIL["Your inbox<br/>abhishekamarvalli@gmail.com"]
    DASH --> PAGES["GitHub Pages<br/>abhishekamarvalli.github.io/internship-agent"]

    %% ---------- 5 · Automation ----------
    ACTION["GitHub Actions<br/>02:00 & 14:00 UTC = 7:30 AM / 7:30 PM IST"]
    ACTION -. "runs pipeline" .-> FETCH
    ACTION -. "caches DB" .-> DB
    ACTION -. "commits profile + docs" .-> PAGES

    LI -. "newest export" .-> PROF
    LP -. "usually blocked" .-> PROF

    %% ---------- Styling ----------
    classDef input fill:#dbeafe,stroke:#3b82f6,color:#0f172a,stroke-width:1.5px
    classDef profile fill:#e0e7ff,stroke:#6366f1,color:#1e1b4b,stroke-width:1.5px
    classDef source fill:#dcfce7,stroke:#22c55e,color:#052e16,stroke-width:1.5px
    classDef process fill:#ffedd5,stroke:#f97316,color:#431407,stroke-width:1.5px
    classDef storage fill:#fef9c3,stroke:#eab308,color:#422006,stroke-width:1.5px
    classDef rank fill:#f3e8ff,stroke:#a855f7,color:#3b0764,stroke-width:1.5px
    classDef output fill:#cffafe,stroke:#06b6d4,color:#083344,stroke-width:1.5px
    classDef automation fill:#f1f5f9,stroke:#64748b,color:#0f172a,stroke-width:1.5px,stroke-dasharray:4 3

    class GH,LI,LP input
    class PROF profile
    class ATS,AMZ,FEEDS source
    class FETCH,GATES,SCORE,FILTER process
    class DB storage
    class DIGEST,DASH,OUTBOX,MAIL,PAGES output
    class ACTION automation

    style PROFILE fill:#f8fafc,stroke:#3b82f6,stroke-width:1px,color:#0f172a
    style SOURCES fill:#f8fafc,stroke:#22c55e,stroke-width:1px,color:#0f172a
    style RANK fill:#f8fafc,stroke:#a855f7,stroke-width:1px,color:#0f172a
```

> **Legend:** solid arrows = data flow · dotted arrows = automation or best-effort inputs. The agent is heuristic, not a guarantee of legitimacy — always verify on the official careers page and **never pay any fee**.

### Sources (65, all free and keyless)

| Source | Count | Tier |
|---|---|---|
| Greenhouse official ATS boards | 36 | official |
| Ashby official boards | 19 | official |
| Lever official board (`palantir`) | 1 | official |
| Amazon Jobs search API (`base_query=intern`) | 1 | official |
| Remotive, We Work Remotely, Himalayas, Jobicy, Working Nomads, RemoteOK | 6 | curated |
| Astra (useastra.in) internship listings | 1 | curated |
| Arbeitnow | 1 | aggregator |

All board lists are in [`config.toml`](config.toml) under `[sources]` and were verified live (HTTP 200, public JSON, no API key). Sources that are down or rate-limited fail in isolation and are listed in `sources_failed` in `docs/matches.json`. LinkedIn's public profile URL is attempted best-effort but is usually blocked by LinkedIn (HTTP 999) — that is expected and never breaks a run.

**Astra (`useastra.in`)** has no public JSON API; the adapter reads the server-rendered internship objects embedded in the public listing pages (`useastra` and `useastra_pages` in `[sources]`; defaults: all latest internships + the India region page) and links every result to its Astra detail page. Astra keeps the company's final apply link behind its own sign-in, so that page is the honest destination — and the stipend shown as `(estimated)` is Astra's estimate, not a company guarantee.

### Verification & hard gates

The profile in `[eligibility]` is **2nd-year B.Tech CSE, started 2025, graduating 2029**. A job is rejected (not eligible) when any of these apply:

1. **Not an internship title** (`is_internship_title`).
2. **Graduate-only title** — PhD / doctoral / Master's / MBA / JD / MD. The agent targets a 2nd-year B.Tech, so 50+ PhD intern roles seen in the first live run are filtered out.
3. **Year mismatch** (`year_gate = "reject_explicit"`) — postings that explicitly ask for final-year or pre-final-year students, are limited to 1st/3rd/4th-year students, ask for a graduating batch other than 2029, are limited to PhD/Master's/MBA students, or target high-school students. Open-ended windows that include 2029 (e.g. "graduating 2027 or later", "from 2028 onwards", "between 2028 and 2030") and preferred-not-required graduation years are **not** rejected. Postings that state no year stay visible with a quiet **"Year not stated — verify"** label; only postings that explicitly accept 2nd year / 2029 get **"2nd year eligible"**. `year_gate = "warn"` keeps mismatches with a caveat; `"off"` disables the gate.
4. **Degree mismatch** (`degree_gate = "related"`) — rejects postings that explicitly require a non-CS/IT degree field (law, business, design, mechanical, civil, …). Optional/preferred degrees and "any discipline" wording are accepted.
5. **Not a tech role** — non-tech internships (marketing, HR, talent acquisition, `Internal Audit`, `Data Center Security`, etc.) are rejected using title patterns plus description-based fallback for ambiguous titles like `Research Intern` or `Data Intern`.
6. **Scam / fee red flags** (hard): asks for a registration / processing / security-deposit / training / kit fee, UPI/personal transfer/crypto payment, guaranteed placement/income promises, "contact only on WhatsApp/Telegram", or "no experience required + pay promise".
7. **Suspicious URL** — non-`http(s)` links, URL shorteners (`bit.ly`, …) or raw IP addresses.
8. **Excluded company** from `[preferences].excluded_companies`.
9. **Unpaid at a company that is not on the reputable list** (when `unpaid_only_reputable = true`). Unpaid is allowed at reputable companies (score ≥ `min_reputation_for_unpaid`, default 0.8). Paid roles at genuine unknown companies are allowed.
10. **Location policy** — on-site/hybrid roles outside India are rejected (`allow_onsite_outside_india = false`, since you cannot relocate); remote roles restricted to another region are eligible with the `-20` penalty and a work-authorization caveat (`allow_jobs_outside_india = true`); remote roles open to India/worldwide get `+5`; on-site/hybrid roles in India are neutral. Set `allow_onsite_outside_india = true` to also allow relocation roles (with `-25`), or `allow_jobs_outside_india = false` for India-only roles.

**Label-only checks** (never reject): prior internship/experience requests and CGPA/GPA cut-offs are shown as `⚠ … verify` caveats on dashboard cards and in the digest. The CGPA value is not captured, so it is a label only, never a numeric comparison. Year/degree labels describe the posting's stated eligibility — not a guarantee of hire or of meeting unstated criteria.

**Anti-scam boilerplate is not a scam.** Statements like *"We will never ask you to pay a fee…"* or *"recruiters will never ask for your bank details"* are neutralised clause-by-clause before matching, so genuine companies' disclaimer text does not trigger flags while a real request in a later sentence still does. Soft flags (free email address as contact, Aadhaar/PAN/bank documents mentioned) are kept as warnings and shown in the digest.

### Score (0–100)

```
relevance = 0.55 * skill_overlap
          + 0.25 * semantic_similarity      # TF-IDF by default; optional MiniLM embeddings
          + 0.20 * role_score               # 1.0 strong tech title, 0.7 weak title + tech description

quality   = 0.50 * source_trust            # official 1.0 · curated 0.65 · aggregator 0.5
          + 0.35 * company_reputation      # curated reputation list (e.g. Google 1.0, Stripe 0.9, official ATS newcomer 0.55, unknown 0.4)
          + 0.15 * pay_confidence          # paid 1.0 · unknown 0.7 · unpaid 0.25

score     = clamp( (100 * (0.70 * relevance + 0.30 * quality) + location_adjust) * freshness, 0, 100 )
```

- **Location adjustment** (India assumed): remote open to India/worldwide `+5` · on-site/hybrid in India `0` · remote restricted to another region `-20` · on-site/hybrid outside India `-25`. **Eligibility:** remote roles abroad are allowed in `config.toml`; on-site/hybrid roles abroad are rejected while `allow_onsite_outside_india = false`.
- **Freshness**: full score within 14 days of posting, then −0.004/day with a floor of 0.65.
- **Remote detection** prefers location/title wording ("Remote", "Anywhere in the World"), treats explicit hybrid/on-site markers as non-remote, and for city-specific locations trusts only explicit role-level description sentences ("this position is remote", "fully remote") — not company boilerplate like "remote-first company".
- **Thresholds**: `min_match_score = 40` to appear as a match, `notify_min_score = 45` to be included in an email digest. A job must also pass every hard gate above (including the 2nd-year/2029 year gate and degree gate). Scores are rounded to one decimal before the threshold check so the stored score and the threshold decision agree. A 2nd-year B.Tech can use the score breakdown in the dashboard to see *why* a role ranked where it did.
- **Semantic backend**: pure-Python TF-IDF works everywhere with zero installs. If `sentence-transformers` is installed (`requirements-optional.txt`), `mode = "auto"` uses MiniLM embeddings on CPU instead and falls back to TF-IDF on any failure.
- **Optional local LLM**: TinyLlama explanations are **off by default** (`[llm] enabled = false`) and never required for scoring.

### Paid open-source opportunities (`oss`)

The agent keeps a source-verified catalog (facts checked **2026-12-25**) covering all five paid-OSS routes, plus a live **Opire** bounty feed:

| Type | Examples in the catalog | Pay realism |
|---|---|---|
| Mentorship programs | Google Summer of Code 2027, LFX Mentorship Spring 2027 (incl. RV-Sparse PyTorch on RISC-V), Summer of Bitcoin, C4GT Dedicated Mentoring Program | Guaranteed or program-defined stipends; some dates TBA |
| Bounties & microtasks | Opire live board (issues with USD rewards, fetched from its keyless JSON API) | Paid only when the maintainer accepts your solution; competition counted |
| Paid OSS fellowships | MLH Fellowship Open Source (Spring 2027), Outreachy (May 2027 cohort) | MLH stipend is *select/not guaranteed*; Outreachy $7,000 but 30 h/week + eligibility criteria |
| Sponsored project work / grants | NLnet NGI Zero (next deadline Jan 3, 2027), OpenSats (rolling) | Project/proposal grants, usually expect a track record |
| Hackathons with prizes | FOSS Hack 2027 (Feb 1–28, 2027, ₹5,00,000 prize pool) | Prize, not a guaranteed stipend |

Ranking uses your recorded paid-OSS profile (`Python`, `ML/AI`, `SQL/pandas`, `Java`, `C/C++`; 5–10 h/week during term, 10–20 h/week during breaks; start immediately; prefer microtasks; remote from India):

```
score = 100 * (0.35*skill_fit + 0.25*learning_fit + 0.20*money_fit + 0.12*speed_fit + 0.08*access_fit)
        * gate_multiplier
```

- **skill_fit** matches opportunity text against your profile skills + focus skills (≈4 weighted skills = full fit).
- **learning_fit** rewards your goals (ML/AI research, backend/APIs, data engineering, cloud/DevOps, security/privacy, systems/C++) and preferred domains.
- **money_fit** distinguishes guaranteed stipends, cash bounties, variable/select stipends and prizes; bounties are discounted for competition (a $100 issue with 30 solvers is not worth $100 in expectation).
- **speed_fit / access_fit** reward microtasks, flexible hours, immediate availability, remote, India eligibility and student-friendliness.
- **Gate penalties** surface and down-rank time conflicts (e.g. 30 h/week when your break limit is 20), conditional eligibility (e.g. Outreachy) and project grants that expect prior experience. Outreachy stays listed with its eligibility criteria shown prominently (people facing under-representation, systemic bias or discrimination in tech in their country; 18+ by cohort start; students need 42 consecutive days free from school/exams; no full-time job during the internship). Bitcoin / nostr / freedom-tech entries stay listed but carry a 0.75× multiplier.
- Live Opire tasks with spam/abuse signals (captcha solving etc.) are filtered out; each live task keeps its source URL and a "verify still open/funded + check payout for India" caveat.
- **Never trust a score blindly**: pay amounts, dates and eligibility change; every item links to the official page and is labelled guaranteed / cash bounty / varies / selective / prize. `catalog_verified_on` is shown on the dashboard and stored in `data/oss_matches.json`.

```powershell
python -X utf8 -m internship_agent oss                  # top ranked, live Opire + curated
python -X utf8 -m internship_agent oss --offline        # cached live feed + curated only
python -X utf8 -m internship_agent oss --kind bounty    # bounty | mentorship | fellowship | sponsored_project | hackathon
python -X utf8 -m internship_agent oss --live           # only live fetched bounties
```

The dashboard gets a **Paid open-source opportunities** section (filter by kind, score breakdown, caveats, apply links) and the digest includes the top `digest_items` picks when it sends. `run`/`score`/`dashboard` refresh `data/oss_matches.json` and embed the picks in `docs/`.

### Email digest

- Includes only **new, eligible** matches at or above `notify_min_score`, deduplicated by company + normalized title, capped at 20 per digest.
- When enabled (`[hackathons] include_in_digest = true`), the email lists the top hackathon picks (`digest_items`, default 3) with the prize pool first, mode/fee tags, dates, team size, eligibility and caveats; when enabled (`[paid_oss] include_in_digest = true`), it also lists the top paid-OSS picks with explicit pay-kind labels, competition, caveats and official links. No separate OSS-only or hackathon-only email is sent when there are no new internship matches.
- Every card states the year label ("2nd year eligible" or "Year not stated — verify"), source, matched skills, caveats ("Pay not stated — verify", "Company not on the reputable list", prior-experience/CGPA verify labels, soft flags) and ends with the anti-fraud reminder.
- **Only the items actually sent are marked notified** — including their cross-source duplicates; items beyond the digest limit stay pending for the next run.
- If no email credentials are configured (or sending fails), the digest is saved to `data/outbox/digest_<timestamp>.html` + `digest_latest.html` and **nothing is marked notified**, so pending matches are sent once email is configured.
- `--dry-run` writes the preview and does not send or mark anything.

### Interactive dashboard (`docs/index.html`)

The static page (GitHub Pages or `internship_agent web`) is a calm single-page dashboard that stays a single self-contained file with no CDN or trackers. It is structured as a narrow sidebar plus six navigable views: **Overview**, **Internships**, **Paid open-source**, **Hackathons**, **Career pages** and **How it works**. Newsreader headings pair with Inter interface text, warm neutral surfaces, one vermilion accent, quiet hairline borders and sentence-case labels. Fonts are bundled locally in `internship_agent/assets/fonts/` (with OFL licenses) and embedded at build time as WOFF2 data URIs, so the offline page renders identically without a font CDN. **Dark is the default**; the header toggle switches to light and persists the choice in `localStorage` (`ia-theme`).

- **View navigation instead of long scrolling** — the sidebar switches views in place (counts on Internships, Paid open-source and Hackathons), with the active view marked. On mobile the nav wraps into a clear top strip and content stacks into one column.
- **Overview** — five summary stats (matches, 2nd-year-eligible, paid OSS, hackathons near you, jobs tracked), top internships, top paid open-source picks, top hackathons, the profile used for ranking, and a short eligibility card with year/degree gate counts.
- **Hackathons** — upcoming events from Devpost, Devfolio, MLH, Unstop, DoraHacks, HackerEarth, Hack2skill, Kaggle and curated university tech fests (SIH + optional `data/techfests.json`), deduplicated across sources. Under the default policy **only events explicitly labelled Free are shown** (`free_only`); paid and fee-not-stated events are hidden and counted in the summary (`N paid + N fee-not-stated hidden`). Explicit eligibility mismatches (high-school-only, PhD/doctoral-only, postgraduate-only, professionals-only, startups-only, foreign-residency-only) are hidden; soft restrictions (women-only, 18+, India-residency, invite-only) stay with a caveat and invite-only is down-weighted. All themes count equally; events allowing solo or small teams (≤4) get a small boost; beginner-friendliness has minimal weight. **Prize pool is shown first** in a prominent block on every card that states one, followed by When / Where / Fee, tags for mode and cost, and an expandable details panel (score bars, team size, source, eligibility caveats, reasons). Filters: All / Near you / Online / In person / Hybrid / Free / Saved (paid/fee-not-stated filters appear only when `fee_policy = "show_all"`), sort by best fit, closing soonest or starting soonest. **Near you** means online events joinable from anywhere, or in-person/hybrid events in `home_country` (India by default); add `home_city` or `home_region` under `[hackathons]` to narrow it to your city/region. Events abroad are labelled “Outside India — not near you”. Sources refresh weekly per source (`refresh_days = 7`).
- **Search that covers all three lists** — one box filters internships, paid-OSS opportunities and hackathons (title, company/org, skills, themes, reasons); `/` focuses it from anywhere, `Esc` clears it, and the × button appears while a query is active. Searching from Overview jumps to the matching list view.
- **Filters with live counts** — Internships: All / 2nd year eligible / Remote / Official boards / Reputed / Paid stated / Saved; paid OSS: per-kind filters plus Saved; Hackathons: mode, cost, near-you and Saved — each with counts for the current query.
- **Year-gate transparency** — the Overview stats and Internships gate summary state the configured year gate (2nd year, graduating 2029), how many roles were filtered, and separate "2nd year eligible" from "Year not stated — verify" matches. The footer explains that year/degree labels are posting-language checks, not hiring guarantees.
- **Sorting** — matches: best match, newest, company A–Z; paid OSS: best fit, closing soonest, highest pay; hackathons: best fit, closing soonest, starting soonest.
- **Shortlist** — Save on any card in any list (localStorage, survives refreshes; the *Saved* filter gathers them). No account, no server.
- **Score tiles explain themselves** — select any score tile to open its breakdown bars (tap again to close); thresholds are defined in How it works.
- **Shareable state** — view, query, filters and sorts are mirrored into the URL hash (`#v=internships&f=remote&q=python`, or `#v=hackathons&hf=near&hs=deadline`), so a reload or shared link restores the same view.
- **How it works** — short panels spelling out both scoring formulas, the live paid-OSS weights (from `settings.weights`), hackathon score weights and labels, gate effects, every pay label and the hackathon fee/near-me caveats.
- **Scannable money** — paid-OSS cards show a large tabular-figure amount (`$1,500`) with its pay-kind label, followed by one quiet facts line; full payout wording stays in the caveats panel.
- **Quiet chrome** — one accent (actions/active/strong fit), sentence-case labels, 4px spacing grid, neutral chips, line-icon SVGs, focus rings for keyboard users, reduced-motion respected, light/dark theme persisted, and no text below 11px.

---

## Quick start

Requires **Python 3.11+** (3.12/3.13 recommended). Nothing else for the core agent.

```powershell
# 1. Build your profile from GitHub (public repos) + an optional LinkedIn export in data/inbox/
python -m internship_agent profile

# 2. Full run without sending email — writes digest preview + dashboard
python -m internship_agent run --dry-run

# 3. Rank paid open-source opportunities (curated + live Opire bounties)
python -m internship_agent oss --offline

# 4. Upcoming free hackathons (refreshes sources weekly; add --refresh to force now)
python -m internship_agent hackathons --refresh

# 5. Check status (profile, DB, email config, thresholds, paid OSS, hackathons)
python -m internship_agent status

# 6. View the dashboard locally at http://127.0.0.1:8765
python -m internship_agent web
```

On Windows PowerShell, prefix with `-X utf8` if your console uses a legacy code page: `python -X utf8 -m internship_agent status`. On Linux/macOS the `intern-agent` console script is also available if you run `pip install -e .` (optional; no third-party dependencies).

First run takes roughly 1-2 minutes (65 sources fetched concurrently, limited per-source timeouts). Later runs are similar; `score` alone is a few seconds.

### Your profile

- **GitHub** is fetched automatically for `profile.github_username` (set to `AbhishekAmarvalli` in `config.toml`): public profile, repos, languages, topics, project descriptions and the profile README. No token is required; an optional `GITHUB_TOKEN` raises the rate limit from 60 to 5,000 requests/hour. Transient network errors are retried up to 4 times.
- **LinkedIn**: the public URL is tried but usually answers HTTP 999. For reliable data, drop **any one** of these into `data/inbox/`:
  - `linkedin_profile.pdf` — LinkedIn → **Me** → **View profile** → **More** → **Save to PDF**
  - `linkedin_profile.txt` / `.md` — open your profile, `Ctrl+A`, `Ctrl+C`, paste into a text file (most reliable)
  - `linkedin_profile.json` — structured export with `name, headline, location, skills, experience, education, projects, summary`
  - Any filename containing `linkedin`, or starting with `resume`, with extension `.pdf`, `.txt`, `.md` or `.json` (newest wins). See [`data/inbox/README.md`](data/inbox/README.md).
- Everything in `data/inbox/` is git-ignored except the README, so raw exports are never committed.
- Merging: LinkedIn fills name/headline/location/summary/experience/education when present; skills are detected from LinkedIn text + GitHub project topics + README with the taxonomy in `internship_agent/taxonomy.py` (Python, Java, C++, SQL, Pandas, Machine Learning, LLM & Agents, Kotlin, DSA, …).

### Email alerts

Copy `.env.example` to `.env` (already git-ignored) and pick **one** option:

**Option A — Resend HTTPS API (recommended for GitHub Actions; works where SMTP is blocked or disconnected):**
1. Sign up at <https://resend.com> (free: 3,000 emails/month, 100/day, no card) with your Gmail address and verify it.
2. Create an API key at <https://resend.com/api-keys> (Sending access is enough).
3. In `.env`:
   ```ini
   MAIL_TO=abhishekamarvalli@gmail.com
   RESEND_API_KEY=re_xxxxxxxx
   ```
   Leave `MAIL_FROM` empty to use `Internship Agent <onboarding@resend.dev>`, or set it explicitly to `<onboarding@resend.dev>`. Without a custom domain, Resend only lets `onboarding@resend.dev` send to your own account address — which is exactly this use case.
4. `python -X utf8 -m internship_agent test-email` → you should receive a test message.

**Option B — Gmail SMTP (free, works best from your own machine/VM):**
1. Enable 2-Step Verification on your Google account.
2. Create an App Password at <https://myaccount.google.com/apppasswords>.
3. In `.env`:
   ```ini
   MAIL_TO=abhishekamarvalli@gmail.com
   MAIL_FROM=abhishekamarvalli@gmail.com
   SMTP_HOST=smtp.gmail.com
   SMTP_PORT=587
   SMTP_SECURITY=starttls
   SMTP_USER=abhishekamarvalli@gmail.com
   SMTP_PASS=your16charapppassword
   ```
4. `python -X utf8 -m internship_agent test-email` → you should receive a test message.

> **GitHub Actions + Gmail caveat:** GitHub-hosted runners are sometimes disconnected by Gmail during SMTP AUTH (`SMTPServerDisconnected: Connection unexpectedly closed`, also on port 465). Resend uses HTTPS and avoids this. If both `RESEND_API_KEY` and `SMTP_PASS` are set, Resend is tried first; if it fails the agent falls back to SMTP.

`SMTP_SECURITY` accepts `starttls` (port 587), `ssl` (port 465) or `auto`. Never commit `.env`; it is already listed in `.gitignore`. **On GitHub Actions the workflow defaults `MAIL_TO=abhishekamarvalli@gmail.com`, Gmail host/port/user, and leaves `MAIL_FROM` up to the provider** (Gmail uses `SMTP_USER`; Resend uses `onboarding@resend.dev`). Override with optional repository secrets `MAIL_TO`, `MAIL_FROM`, `SMTP_HOST`, `SMTP_PORT`, `SMTP_SECURITY`, `SMTP_USER` if needed.

> Note: the first digest for an already-notified match is never repeated, but if you switch from outbox-only to a real mailbox, **every pending match above the threshold will be sent once** — run `test-email` first and check `status`.

---

## Configuration (`config.toml`)

| Section / key | Default | Meaning |
|---|---|---|
| `[profile] github_username` | `AbhishekAmarvalli` | GitHub handle to read public repos from |
| `[profile] linkedin_url` | your profile URL | Tried best-effort (usually HTTP 999); export in `data/inbox/` is preferred |
| `[preferences] prefer_remote` | `true` | Applies the remote boost / remote restriction penalty |
| `remote_boost` | `5.0` | Points added to remote roles open to India/worldwide |
| `remote_restricted_penalty` | `20.0` | Points subtracted from remote roles tied to another region |
| `onsite_abroad_penalty` | `25.0` | Points subtracted from on-site/hybrid roles outside India |
| `allow_jobs_outside_india` | `true` | `true` = roles abroad are allowed (remote-restricted roles get `-20`; on-site roles are governed by the next key). `false` = India-eligible only |
| `allow_onsite_outside_india` | `false` | `false` = remote-only outside India (on-site/hybrid roles abroad rejected). `true` = also allow on-site/hybrid roles abroad with `-25` |
| `allow_paid_anywhere` | `true` | Paid roles are fine at any genuine company |
| `unpaid_only_reputable` | `true` | Unpaid roles allowed only for reputable companies |
| `min_reputation_for_unpaid` | `0.8` | Reputation threshold for unpaid roles |
| `excluded_companies` / `priority_companies` | `[]` | Company name substrings to always exclude / boost |
| `[eligibility] degree`, `year_of_study`, `graduation_year` | `"B.Tech CSE"`, `2`, `2029` | Student profile used by year and degree gates and labels |
| `[eligibility] year_gate` | `"reject_explicit"` | `reject_explicit` drops explicit year/batch mismatches; `warn` keeps them with a caveat; `off` disables the gate |
| `[eligibility] degree_gate` | `"related"` | `related` drops explicit non-CS/IT degree requirements; `off` disables the gate |
| `[eligibility] flag_prior_experience`, `flag_cgpa_cutoff` | `true`, `true` | Label-only verify caveats (never hard gates) |
| `[scoring] min_match_score` | `40` | Minimum score to count as a match (dashboard) |
| `notify_min_score` | `45` | Minimum score for email digest inclusion |
| `max_digest_items` / `max_dashboard_items` | `20` / `150` | Caps after dedupe |
| `freshness_grace_days` | `14` | Days before gentle score decay starts |
| `skill_weight` / `semantic_weight` / `role_weight` | `0.55 / 0.25 / 0.20` | Relevance weights (normalized if they don't sum to 1) |
| `[sources] greenhouse / lever / ashby` | 36 / 1 / 19 boards | Official ATS boards |
| `amazon`, `remotive`, `arbeitnow`, `remoteok`, `weworkremotely`, `himalayas`, `jobicy`, `workingnomads`, `useastra` | `true` | Toggle individual sources |
| `useastra_pages` | `["/data/internships", "/internships/region/india"]` | Astra listing pages scraped for the latest internships |
| `timeout_seconds`, `max_jobs_per_feed`, `max_details_per_board`, `arbeitnow_pages` | `25`, `500`, `60`, `2` | Politeness / runtime limits |
| `[embeddings] mode` | `"auto"` | `"off"` forces pure-Python TF-IDF; otherwise uses sentence-transformers if installed |
| `[llm] enabled` | `false` | Optional TinyLlama explanations (requires `llama-cpp-python` + a local GGUF) |
| `[notify] enabled`, `send_empty`, `timezone` | `true`, `false`, `Asia/Kolkata` | Digest behaviour and display timezone |
| `[web] host`, `port` | `127.0.0.1`, `8765` | Local dashboard server |
| `[paid_oss] enabled`, `include_in_digest`, `include_live_feeds` | `true`, `true`, `true` | Toggle the paid open-source module, digest picks, and live Opire fetch |
| `[paid_oss] min_score`, `max_dashboard_items`, `digest_items`, `cli_items` | `35`, `24`, `3`, `15` | Score floor and display caps |
| `[paid_oss] focus_skills`, `learning_goals`, `domains` | recorded questionnaire answers | Skills, learning goals and domains used for OSS ranking |
| `[paid_oss] location`, `experience_level`, `preferred_start` | `India`, `none`, `immediate` | Context for eligibility/project-grant gates |
| `[paid_oss] availability_term_hours`, `availability_break_hours`, `prefer_microtasks` | `10`, `20`, `true` | Weekly-hours limits and microtask preference used for time gates |
| `[paid_oss] skill_weight`, `learning_weight`, `money_weight`, `speed_weight`, `access_weight` | `0.35`, `0.25`, `0.20`, `0.12`, `0.08` | Ranking weights (normalized) |
| `[paid_oss] timeout_seconds` | `20` | Live Opire API timeout |
| `[hackathons] enabled`, `min_score` | `true`, `25` | Toggle the Hackathons section and set its score floor (0–100) |
| `[hackathons] max_dashboard_items`, `cli_items` | `60`, `15` | Best-fit card cap shown on the dashboard (all eligible near-you events are kept beyond the cap) and CLI list size |
| `[hackathons] home_country`, `home_city`, `home_region` | `"India"`, `""`, `""` | Home base for “Near you”: country-level by default; set city/region to narrow it |
| `[hackathons] timeout_seconds` | `20` | Per-request timeout for source fetches |
| `[hackathons] devpost`, `devpost_pages` | `true`, `6` | Devpost public hackathons API (open status, newest pages) |
| `[hackathons] devfolio`, `devfolio_detail_limit` | `true`, `24` | Devfolio `__NEXT_DATA__` listings plus detail pages (up to N) for venue/mode/fee enrichment |
| `[hackathons] mlh`, `mlh_season`, `mlh_detail_limit` | `true`, `""` (auto), `60` | MLH season markdown listings plus per-event `.md` pages for registration links/prizes; season auto-rolls to next year from August |
| `[hackathons] unstop`, `unstop_pages` | `true`, `2` | Unstop public hackathon search (newest first, 10 per page) |
| `[hackathons] dorahacks`, `dorahacks_pages` | `true`, `2` | DoraHacks public hackathon hub API (50 per page) |
| `[hackathons] hackerearth`, `hack2skill`, `hack2skill_records` | `true`, `true`, `100` | HackerEarth public compete JSON (hackathons only, upcoming) and Hack2skill innovator event list JSON |
| `[hackathons] kaggle`, `kaggle_limit` | `true`, `50` | Kaggle public active-competitions JSON (POST; no fee field, so hidden under free-only default) |
| `[hackathons] university_techfests` | `true` | Curated university tech fests (SIH) + optional `data/techfests.json` |
| `[hackathons] fee_policy` | `"free_only"` | `free_only` shows only events explicitly labelled Free; `show_all` shows paid and fee-not-stated events too |
| `[hackathons] eligibility_policy` | `"hide_mismatches"` | `hide_mismatches` hides explicit mismatches; `warn` keeps them with a caveat |
| `[hackathons] team_preference` | `"solo_or_small"` | `solo_or_small` boosts events allowing solo or ≤4-member teams; `any` is neutral |
| `[hackathons] beginner_preference` | `"no_preference"` | `no_preference` lowers the beginner weight; `beginner_friendly` restores it |
| `[hackathons] include_in_digest`, `digest_items` | `true`, `3` | Include top hackathon picks in the email digest when one is sent |
| `[hackathons] refresh_days` | `7` | Re-fetch each source only when its cache is older than this (weekly) |

Environment overrides (optional): `INTERN_AGENT_DATA_DIR`, `INTERN_AGENT_DOCS_DIR`, `INTERN_AGENT_HOME`. Credentials live only in `.env` / host secrets: `MAIL_TO`, `MAIL_FROM`, `SMTP_HOST`, `SMTP_PORT`, `SMTP_SECURITY`, `SMTP_USER`, `SMTP_PASS`, `RESEND_API_KEY`, `GITHUB_TOKEN`.

**Assuming you are based in India.** If that changes, edit the country/city regexes in `internship_agent/scoring/location_fit.py` and the penalties in `[preferences]`.

---

## Free hosting options

The code is host-agnostic. Pick either or both; they use the same `config.toml`, SQLite DB and `docs/` output.

### Option 1 — GitHub Actions (twice daily) + GitHub Pages (free dashboard)

The included [`.github/workflows/agent.yml`](.github/workflows/agent.yml) runs at **02:00 and 14:00 UTC** (7:30 AM and 7:30 PM IST) and on manual **Run workflow** from the Actions tab. It runs the unit tests, runs the agent, then commits `data/profile.json` and `docs/` back to the branch with `[skip ci]`. The SQLite database (`data/agent.db`, ~6 MB) is restored/saved with `actions/cache` instead of being committed, so the public git history stays small. If the cache is ever evicted, the next run simply refetches from scratch (notified state resets, so the first digest after that may repeat current matches).

1. Create a **public** GitHub repository (e.g. `internship-agent`) and push this project. Public is what you chose and what the included workflow is tuned for: free unlimited Actions minutes and free GitHub Pages; private repos still get 2,000 Actions minutes/month but Pages needs a paid plan. I can create the public repo and push with `gh` if you want.
2. In **Settings → Secrets and variables → Actions → New repository secret**, add **either**:
   - **`RESEND_API_KEY`** (recommended for GitHub-hosted runners; HTTPS). `MAIL_TO` already defaults to `abhishekamarvalli@gmail.com`, and `MAIL_FROM` stays empty so the agent uses `onboarding@resend.dev`; optionally override `MAIL_FROM` (and `MAIL_TO`) via repository secrets; or
   - **`SMTP_PASS`** (Gmail 16-character App Password) — the workflow defaults `SMTP_HOST=smtp.gmail.com`, `SMTP_PORT=587`, `SMTP_SECURITY=starttls`, `SMTP_USER=abhishekamarvalli@gmail.com`, `MAIL_TO=abhishekamarvalli@gmail.com`; Gmail uses `SMTP_USER` as the sender when `MAIL_FROM` is empty. Override any of them with optional secrets `SMTP_HOST`, `SMTP_PORT`, `SMTP_SECURITY`, `SMTP_USER`, `MAIL_TO`, `MAIL_FROM` if needed. If Gmail rejects the runner's login (`Connection unexpectedly closed`), switch to `RESEND_API_KEY`.
   - Never put the App Password or API key in repository files.
3. In **Settings → Pages**, set **Source: Deploy from a branch**, branch `main`, folder `/docs`. Your dashboard appears at `https://<username>.github.io/<repo>/`.
4. After adding your LinkedIn PDF locally (`data/inbox/` is git-ignored), run `python -X utf8 -m internship_agent profile` and commit/push `data/profile.json`. When Actions runs without the inbox export, it now **reuses LinkedIn-derived fields and skills from the committed `data/profile.json`** (marked `linkedin.status = "cached"`), so a cloud run does not wipe out your LinkedIn data.
5. Press **Run workflow** once to verify; check the run log, `docs/`, and your inbox.

**Caveats**
- GitHub cron is best-effort: scheduled runs can be delayed (occasionally by tens of minutes) during busy periods.
- GitHub automatically **disables scheduled workflows after 60 days without repository activity** and emails the owner. The workflow's own commits normally keep the repo active, but if you get that email just open the Actions tab and press **Run workflow** once (or push any commit) to re-enable it. `workflow_dispatch` always works manually.
- While email credentials are missing or sending fails, the workflow still runs and updates the dashboard; the digest preview stays in the runner's git-ignored `data/outbox/` and pending matches are not marked as notified, so they are sent once credentials work. Watch the run log for `Email not sent: ...`.
- Actions caches are free for public repos (10 GB limit, entries unused for 7 days are evicted; this agent saves ~6 MB twice a day). Cache eviction only means a fresh fetch and a reset notified list.

### Option 2 — Oracle Cloud Always Free VM

Included files: [`deploy/oracle-cloud-setup.sh`](deploy/oracle-cloud-setup.sh), [`deploy/systemd/internship-agent.service`](deploy/systemd/internship-agent.service), [`deploy/systemd/internship-agent.timer`](deploy/systemd/internship-agent.timer), [`deploy/crontab.example`](deploy/crontab.example), and [`deploy/Dockerfile`](deploy/Dockerfile) for other Docker hosts.

1. Create an Always Free compute instance with **Ubuntu 24.04** (Ampere A1 or AMD micro; Python 3.12 is preinstalled — Ubuntu 22.04 ships Python 3.10 which is too old for `tomllib`).
2. No inbound ports need to be opened: the agent only makes outbound HTTPS calls, and the dashboard server stays bound to `127.0.0.1`.
3. SSH in, then run:
   ```bash
   REPO_URL="https://github.com/<you>/<repo>.git" bash deploy/oracle-cloud-setup.sh
   ```
   (or copy the repo to the VM and run `bash deploy/oracle-cloud-setup.sh`).
   The script creates a `internship` service user, clones/updates the app under `/opt/internship-agent`, creates `.env` from the template, and installs + starts a systemd timer at 02:00/14:00 UTC.
4. Fill `/opt/internship-agent/.env` with `SMTP_PASS` or `RESEND_API_KEY`, then verify:
   ```bash
   sudo -u internship bash -c 'cd /opt/internship-agent && python3 -m internship_agent test-email'
   sudo -u internship bash -c 'cd /opt/internship-agent && python3 -m internship_agent run --dry-run'
   systemctl list-timers internship-agent.timer
   ```
5. Optional dashboard access over an SSH tunnel: `sudo -u internship bash -c 'cd /opt/internship-agent && python3 -m internship_agent web --port 8765'`, then locally `ssh -L 8765:127.0.0.1:8765 ubuntu@<vm-ip>` and open `http://127.0.0.1:8765`.
6. Prefer cron to systemd? Disable the timer (`sudo systemctl disable --now internship-agent.timer`) and install `deploy/crontab.example` for the `internship` user.

**Oracle notes**: outbound port 25 is blocked by default (we use 587/STARTTLS or Resend, so that is fine). No pip packages are needed. Oracle may reclaim idle Always Free compute instances under its idle-reclamation policy — a twice-daily job is low load; if reclamation worries you, keep a copy of `data/agent.db`, or mirror the run on GitHub Actions.

### Option 3 — Your own PC / any always-on machine

Run `python -m internship_agent run` twice a day with Windows Task Scheduler, cron, or launchd. This has no third-party dependency and is the most dependable fallback if any free cloud tier changes.

### Free hosting caveats

- **"Always free for life" is not a literal guarantee.** Oracle's Always Free tier can be changed and idle instances can be reclaimed; GitHub can change Actions/Pages limits and disables inactive schedules; free job-board APIs change or rate-limit. The project is designed so no single host is a dependency: same config, same database, run it on your own machine with `python -m internship_agent run`.
- The **software cost is genuinely $0**: stdlib-only core, no paid APIs, no required cloud LLM, free sources only.
- **GitHub Actions is the recommended primary**, with Oracle VM optional and local scheduling as fallback.

---

## Command reference

| Command | What it does |
|---|---|
| `python -m internship_agent run` | Full pipeline: profile → fetch → score → email digest → dashboard |
| `run --dry-run` | Same, but writes the digest preview only (no email, nothing marked notified) |
| `run --no-email` | Full pipeline without digest |
| `run --no-fetch` | Re-score cached jobs for new thresholds/preferences |
| `run --no-profile-refresh` | Reuse cached `data/profile.json` |
| `run --no-linkedin-refresh` / `--no-public-scrape` | Skip LinkedIn inbox/public URL steps |
| `run --offline` | No network at all: cached profile + cached jobs |
| `run --refresh-hackathons` | Force re-fetching hackathon sources now (ignores the weekly cache) |
| `profile [--offline --no-github --no-linkedin --no-public-scrape]` | Build/refresh `data/profile.json` |
| `fetch` | Fetch all enabled sources into SQLite (no scoring) |
| `score` | Re-score cached active jobs, rebuild dashboard (paid OSS and hackathons offline from cache/curated) |
| `oss [--offline] [--kind KIND] [--live] [--limit N] [--json]` | Rank paid open-source opportunities by skills + learning + money |
| `hackathons [--offline] [--refresh] [--near] [--mode online\|offline\|hybrid] [--cost free\|paid\|unknown] [--limit N] [--json]` | Rank upcoming hackathons from all nine sources by fit, near-you access and timing; free-only + hide-mismatch policies applied; `--refresh` ignores the weekly cache |
| `digest [--dry-run] [--limit N]` | Send/print the digest for unnotified matches (includes top hackathon and paid-OSS picks) |
| `dashboard [--offline] [--refresh-hackathons]` | Rebuild `docs/index.html`, `docs/matches.json`, `docs/matches.js` (refreshes paid OSS; uses cached hackathon results or rebuilds them offline) |
| `web [--host --port]` | Serve `docs/` locally |
| `test-email` | Send a test email to confirm credentials |
| `status` | Show profile, DB stats, email config, thresholds, source counts, paid OSS and hackathon summary |

Global flags: `--config PATH`, `-v/--verbose`, `--version`.

---

## Use as an OpenCode skill

The whole project is also packaged as an **OpenCode skill** with ID `internship-agent`.

- **Project-local skill:** [`.opencode/skills/internship-agent/SKILL.md`](.opencode/skills/internship-agent/SKILL.md) is discovered automatically when OpenCode runs in this repo (or any clone). Ask for it by name (`@internship-agent`) or just ask to run/fix the internship agent.
- **Canonical skill:** [`SKILL.md`](SKILL.md) at the repo root contains the full operating playbook and guardrails. The project-local copy points to it.
- **References:** `.opencode/skills/internship-agent/references/` holds `operations.md` (commands, pipeline, git/Actions playbook), `configuration.md` (every config key, scoring, gates, sources), and `troubleshooting.md` (common failures and fixes).
- The skill instructs the agent to never print `.env`/secret values, never commit ignored data, preview with `--dry-run` before sending, and keep the current remote-only-outside-India policy unless you ask to change it.

**Install globally (use from any OpenCode project):**

```powershell
git clone https://github.com/AbhishekAmarvalli/internship-agent.git "$HOME\.config\opencode\skills\internship-agent"
```

OpenCode discovers `~/.config/opencode/skills/internship-agent/SKILL.md`. If you keep a separate working copy, set `INTERNSHIP_AGENT_HOME` to that clone's path (or open OpenCode inside that clone) so the skill operates on the right files. Config changes apply live — no restart needed.

> The global skill clone still needs email credentials in its `.env` only for local sends; GitHub Actions uses repository secrets, which are never exposed to the skill.

---

## Tests

```bash
python -m unittest discover -s tests -t .
```

**185 unit tests**, standard library `unittest` only, all HTTP mocked — no network access needed. Coverage includes:

- hackathons: Devpost / Devfolio / MLH / Unstop / DoraHacks / HackerEarth / Hack2skill / Kaggle / techfests parser fixtures, date-range parsing, markdown-tolerant fee scanning and currency extraction, conservative country/near-me tiers (online, near, home country, abroad, unknown), cross-source dedupe with fee-conflict handling, free-only + hide-mismatch policies, team/beginner preferences, weekly per-source cache freshness and forced refresh, ranking gates/formula, offline cache fallback, disabled toggles and result persistence, dashboard/template assertions;
- paid OSS: curated catalog completeness/verification dates, Opire JSON parsing (cents → USD, spam filtering, competition), offline cache/failure fallback, skill/learning/money/speed/access scoring, time/eligibility/experience gates, expired deadline filtering, limits, CLI output, dashboard section, digest picks with HTML escaping, notify bookkeeping unchanged;
- text/date/normalisation utilities and remote-detection heuristics (boilerplate vs explicit role-level statements);
- taxonomy: skill detection, internship/graduate/tech role gates, reputation lookup, scam detection including anti-scam disclaimers and negated clauses;
- scoring: TF-IDF similarity, IDF weighting, location-fit classification, freshness decay, verification gates (unpaid rules, fee/URL exclusions, priority/excluded companies), score composition, remote-only outside India policy (remote-restricted allowed with penalty, on-site abroad blocked);
- source adapters: Greenhouse (detail fetch + failure tolerance), Lever, Ashby (`workplaceType` vs `isRemote`), Remotive, RemoteOK, Arbeitnow, We Work Remotely RSS, Jobicy, Himalayas, Working Nomads, Astra (embedded Next.js flight payload, stipend estimates, page-failure tolerance), Amazon Jobs (entity naming, "not a remote internship" text), cross-source dedupe;
- storage: upsert tier precedence, per-source deactivation, notification bookkeeping, runs history;
- digest: dedupe/limit, only-selected notification marking (including cross-source duplicates), outbox fallback, HTML escaping, disclaimer;
- email: Resend-first dispatch, sandbox sender default when `MAIL_FROM` is empty, HTTPS error reporting, SMTP fallback/from defaults, missing-credential handling;
- OpenCode skill packaging: root and project-local `SKILL.md` frontmatter, canonical link and reference files exist;
- profile: LinkedIn text/JSON parsing (fixture in `tests/fixtures/`), inbox file selection, public-URL blocked handling, GitHub parsing, GitHub+LinkedIn merge into the saved profile, and reusing LinkedIn data from the committed `profile.json` in a clean CI checkout;
- pipeline/config: TOML/env overrides, per-source deactivation and all-sources-failed cache retention.

`.github/workflows/tests.yml` runs the suite on Python 3.11, 3.12 and 3.13 for pushes and pull requests.

---

## Project layout

```
config.toml                  Main configuration (sources, thresholds, preferences)
SKILL.md                     Canonical OpenCode skill (full operating playbook)
.opencode/skills/internship-agent/
                             Project-local OpenCode skill + references/ (operations, configuration, troubleshooting)
.env.example                 Email / token template (.env is git-ignored)
internship_agent/
  cli.py                     argparse CLI (run, profile, fetch, score, digest, dashboard, hackathons, web, test-email, status)
  config.py                  Dataclasses, config.toml + .env loading
  taxonomy.py                Skills, reputation list, role gates, scam/pay detection
  textutil.py                HTML→text, dates, normalisation, remote detection
  http.py                    urllib helpers with retries, timeouts, gzip, size caps
  models.py                  Job, Match, Profile, SourceReport, OssOpportunity, Hackathon dataclasses
  storage.py                 SQLite schema and queries (jobs, matches, runs)
  pipeline.py                Profile → fetch → score → paid OSS → hackathons → digest → dashboard orchestration
  dashboard.py               Builds docs/ data (matches + paid OSS + hackathons) and writes the static page
  dashboard_template.py      Self-contained HTML/CSS/JS dashboard (sidebar views; no CDN/trackers)
  assets/fonts/              Self-hosted Newsreader + Inter WOFF2 files and OFL licenses (embedded at build)
  web.py                     Local static file server
  profile/                   github.py, linkedin.py, pdf_text.py, builder.py
  sources/                   ats.py (Greenhouse/Lever/Ashby), amazon.py, feeds.py, base.py
  scoring/                   keywords.py, similarity.py, verify.py, location_fit.py, rank.py, llm.py
  oss/                       catalog.py (verified paid OSS), feeds.py (live Opire), rank.py (scoring/gates)
  hackathons/                feeds.py (9 source fetchers + weekly cache), rank.py (policy filters, labels, score, dedupe, IO), techfests_data.py (curated SIH + data/techfests.json)
  notify/                    email.py (SMTP/Resend), digest.py (render/dedupe/send)
tests/                       unittest suite + fixtures (no network)
deploy/                      Oracle setup script, systemd units, crontab, Dockerfile
.github/workflows/           agent.yml (twice-daily run) and tests.yml (CI)
data/                        Runtime state: profile.json, agent.db, inbox/, outbox/ (inbox/outbox/raw ignored)
docs/                        Generated dashboard served by GitHub Pages
```

---

## Snapshot from the final live dry run (25 Dec 2026)

These numbers will change as boards update; they illustrate what to expect with the 2nd-year/2029 year gate and India remote-only location policy:

- **65/65 sources reachable**, 718 active internship-titled listings stored (the rest of the fetched rows are non-intern roles filtered out at ingestion).
- **Gates**: 200 rejected by the year gate (132 wrong graduation batch, 47 final/pre-final-year-only, 17 PhD/Master's/MBA-only, 3 other-year-only, 1 high-school), 148 by the degree gate, 132 as not a tech internship, 49 by the graduate-only title gate, and 186 on-site/hybrid roles outside India under the remote-only policy (`allow_onsite_outside_india = false`). **3 passed all hard gates.**
- **2 shown on the dashboard** (score ≥ 40); **1 crosses the digest threshold** (45). Both shown roles are from Astra, in India, with **"Year not stated — verify"**:
  1. **Konovo — Quality Assurance Intern** (Bangalore, India, on-site/hybrid, Astra) — **55.5**. Skills matched: Java, JavaScript, SQL, Git. Matches 4 of your skills; pay signal ₹35,000–₹60,000/month (estimated); company not on the reputable list — verify legitimacy; year not stated — verify. Crosses the digest threshold.
  2. **JLL — Intern - Tech & AI Automation** (Gurugram, India, on-site/hybrid, Astra) — **40.0**. Skills matched: LLM & Agents, Artificial Intelligence. Pay signal ₹40,000–₹75,000/month (estimated); year not stated — verify. Below the 45 digest threshold.
  - Third role passing all hard gates: **Labelbox — Cyber Security Intern (contract)** (remote, US-restricted, official Greenhouse board) — **23.2**, below the 40 dashboard threshold and also year-unstated.
- **No explicit "2nd year eligible" role in India/remote** appeared in this snapshot; many explicit 2nd-year/2029-compatible roles were on-site abroad (e.g. Amazon, Ramp, MongoDB) and were rejected by the location policy, not the year gate.
- The dry-run digest preview is in `data/outbox/digest_latest.html`; nothing was emailed or marked notified. On-site/hybrid roles in the US/Europe are intentionally rejected because you cannot work there on-site; remote roles outside India are welcome with the work-authorization caveat and penalty.
- This is why the agent's value is filtering + honest caveats, not flooding you with 100 "matches" you cannot take — and why unstated-year matches stay clearly marked for verification instead of being called guaranteed.

### Paid OSS snapshot (25 Dec 2026)

- **Curated catalog verified**: GSoC 2027 (contributor applications Mar 15–30; India stipends $750/$1,500/$3,000), LFX Mentorship Spring 2027 (applications Jan 8–Feb 7; stipend varies), LFX RV-Sparse PyTorch on RISC-V, C4GT DMP 2027 (₹1,00,000 stipend; 2027 dates TBA), MLH Fellowship Spring 2027 (20 h/week; stipend select), Outreachy May 2027 ($7,000; 30 h/week + eligibility criteria; dates TBA), Summer of Bitcoin 2027 (dates TBA), FOSS Hack 2027 (Feb 1–28; ₹5,00,000 prize pool; registrations open Jan 15), NLnet (Jan 3 2027 deadline), OpenSats (rolling).
- **Live Opire API**: 5 usable open rewards after filtering spam (`hcapcha`) — two agent402 `Example:` tasks at $100/$50 with 20–37 competing solvers, a Rust $42 task, a $100 task with no language/labels, and the Opire board itself. Competition is discounted in money fit so a crowded `Example:` task does not outrank GSoC/LFX.
- Every ranking is a snapshot; deadlines and payouts change. Re-run `oss` before acting and confirm on the official page.

### Hackathons snapshot (25 Dec 2026)

- **Sources (keyless public endpoints)**: Devpost (52 active listings), Devfolio (24), MLH season 2027 (66), Unstop (20), DoraHacks (3) → **165 active listings**, **138 eligible** after dedupe and score floor.
- **Dashboard payload**: **79 shown** — 60 best-fit cards plus all eligible near-you events beyond the cap (the dashboard summary and How-it-works note state the 79-of-138 slice). Shown slice: **33 near you**, **46 online**, **31 in person**, **2 hybrid**, **22 free**, **2 paid**, **55 fee not stated**. All eligible: 33 near, 66 online, 70 in person, 2 hybrid, 22 free, 2 paid, 114 fee not stated.
- **Fee labels stay conservative**: only listings that state a fee (e.g. Unstop `isPaid`/payment services, Devfolio detail “Registration Fee: Free”, MLH/Devpost wording) get Free/Paid; conflicting sources become “Sources disagree on the fee — verify on the official page”.
- **Example**: `hacksprint-3` (Devfolio) has no city/country fields, but its detail page states “Online Preliminary Round + Offline Final Round”, “Final Venue: Karpagam Academy of Higher Education (KAHE), Coimbatore, Tamil Nadu” and “Registration Fee: Free” → labelled **Hybrid · Near you · Free** rather than guessed.
- Counts change as sources refresh — run `python -X utf8 -m internship_agent hackathons --near --limit 5` to check live.

---

## Honest limitations & safety

- **Scoring is heuristic, not a guarantee.** TF-IDF + keywords + curated reputation/trust lists can miss good roles (e.g., a startup not on the list) and occasionally overrate one. Every digest item tells you its source, pay signal and caveats.
- **"Genuine" is best-effort.** Official ATS boards are trusted most; curated/aggregator listings get extra checks and a "verify on the company site" reminder. The agent cannot verify a company's legal existence.
- **Scam filtering is pattern-based.** It catches common fee/UPI/WhatsApp/guarantee patterns and neutralises standard anti-scam boilerplate, but new scam wording can slip through. **Never pay any registration, training, kit or deposit fee, never share Aadhaar/PAN/bank details before a written offer, and apply through the company's official careers page.**
- **Year/degree eligibility checks read posting language, not HR systems.** They cover common phrases (final-year, graduation batches, 1st–4th-year-only, PhD/Master's-only, degree fields), but unusual wording can be missed or misread. "Year not stated — verify" means the posting did not state a year; "2nd year eligible" means its stated criteria match yours, not that you will be hired or pass every unstated screen. Prior-experience and CGPA cut-offs are flagged for you to verify, not compared numerically. Re-check the official posting before applying.
- **Remote heuristics are imperfect.** "Remote" listings restricted to the US in their description (when not stated in the location field) may still be treated as global — check work authorization and time-zone requirements before applying.
- **India is assumed.** Location-fit regexes live in `internship_agent/scoring/location_fit.py`; adjust them if you are based elsewhere.
- **Freshness/expiry**: jobs missing from a source that answered are deactivated immediately; jobs from failed sources stay active up to 7 days. Always confirm the posting is still live.
- **LinkedIn** public scraping is blocked by LinkedIn (HTTP 999); the agent never bypasses authentication. Use the official "Save to PDF" or copy-paste export.
- **Email deliverability**: Gmail App Passwords require 2-Step Verification, and Gmail may disconnect GitHub-hosted runners during SMTP AUTH (use Resend there); Resend without a verified domain must send from `onboarding@resend.dev` to your own address.
- **No paid data, no scraping behind logins, no auto-applying.** The agent only reads public JSON APIs/RSS/HTML and suggests links for you to apply yourself.
- **Paid OSS is not guaranteed income.** Stipends vary by project; hackathon prizes are competitive; bounty payment depends on maintainer acceptance; Outreachy is aimed at people facing under-representation and requires 30 h/week; MLH's stipend is select and ~20 h/week; NLnet/OpenSats expect a technical proposal and track record. Eligibility (18+, student status, country, payout rails, full-time hours) must be checked on official pages. Never pay any fee to participate in a bounty or program.
- **Catalog dates go stale.** Facts were verified on 2026-12-25; some 2027 dates (C4GT, Summer of Bitcoin, Outreachy May cohort) are not yet published and are labelled TBA. Live Opire items can close, change reward or gain competition at any time.
- **Hackathon facts are source-stated, not guaranteed.** Listings are public data from Devpost, Devfolio, MLH, Unstop, DoraHacks, HackerEarth, Hack2skill, Kaggle and curated university tech fests; fees, dates, venues, prizes and eligibility can change after fetching. Under the default `free_only` policy a card is shown only when the source explicitly labels it **Free**; paid and fee-not-stated events (including HackerEarth and Kaggle, which do not expose a fee field) are hidden and counted in the summary. “Near you” is country-level by default (India) until you save a city/region; hybrid events with an online round may still require travel for finals, so read the mode/venue note and confirm on the official page before paying any registration fee. Sources refresh weekly per source (`refresh_days = 7`).

---

## Troubleshooting

| Symptom | Fix |
|---|---|
| `No profile yet` | Run `python -m internship_agent profile` first |
| `SMTP error: (535, …)` | Use a Gmail **App Password** (16 chars, no spaces), not your Google password; ensure 2-Step Verification is on and the password was created while signed in as `abhishekamarvalli@gmail.com` |
| `SMTP error: Connection unexpectedly closed` | Gmail disconnected during AUTH from the runner IP (both 587 and 465). Test locally with `test-email`; if it works only locally, switch GitHub Actions to **`RESEND_API_KEY`** (HTTPS) |
| Resend `403 ... domain is not verified` | Without a custom domain use the sandbox sender: leave `MAIL_FROM` empty or set `onboarding@resend.dev`, and send only to your Resend account's email address |
| `No email credentials yet` | Digest is in `data/outbox/digest_latest.html`; set `SMTP_PASS`/`SMTP_HOST`/`SMTP_USER` or `RESEND_API_KEY` in `.env` (or Actions secrets) |
| GitHub fetch failed / rate-limited | Transient errors are retried; set `GITHUB_TOKEN` (a fine-grained token with public read is enough) |
| Some `failed_sources` | Normal on flaky boards; those sources' old jobs remain for up to 7 days, other sources unaffected. Re-run `python -m internship_agent fetch` |
| No new matches in digest | `status` → `notify_ready`; check `notify_min_score` (45). Remote roles abroad are already allowed; set `allow_onsite_outside_india = true` only if you'd relocate |
| GitHub Pages 404 | Settings → Pages → Deploy from branch `main` / `docs`; wait a minute after the first run commits `docs/` |
| GitHub schedule stopped | Repo inactive for 60 days — press **Run workflow** once; or push a commit |
| Unicode/`cp1252` error on Windows | Use `python -X utf8 -m internship_agent …` |
| Oracle VM: `tomllib` missing / Python too old | Use Ubuntu 24.04 (Python 3.12); Ubuntu 22.04's 3.10 is not supported |
| Oracle VM can't send via port 25 | Port 25 is blocked; use `SMTP_PORT=587` + `SMTP_SECURITY=starttls`, or Resend |

---

## Privacy

- Public data only: GitHub public profile/repos, public ATS job boards, public remote job feeds.
- Your LinkedIn export and `.env` are git-ignored and stay on your machine/VM (never committed).
- The GitHub Actions workflow commits only `data/profile.json` and `docs/`; `data/agent.db` is persisted in the Actions cache and is git-ignored. **Before making the repository public, note that `data/profile.json` and your Pages dashboard are public** — today they contain your public GitHub profile data; after you add a LinkedIn export they will also contain LinkedIn fields (headline, location, summary, experience, education) and skills. The database, raw inbox exports, outbox previews and `.env` are never committed.
- Emails are sent directly from your machine/Actions runner via SMTP or Resend; no third-party analytics, no trackers in the digest or dashboard.
