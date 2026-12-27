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

## Eligibility (`[eligibility]`)

| Key | Current value | Meaning |
|---|---|---|
| `degree` | `"B.Tech CSE"` | Degree label shown in dashboard/CLI eligibility summary |
| `year_of_study` | `2` | Current year of study used for explicit-year labels and mismatches |
| `graduation_year` | `2029` | Graduation batch (started 2025, 4-year B.Tech); other explicit batches are mismatches |
| `year_gate` | `"reject_explicit"` | `reject_explicit` drops explicit year/batch mismatches; `warn` keeps them with a caveat; `off` disables the gate |
| `degree_gate` | `"related"` | `related` drops explicit non-CS/IT degree requirements (law, business, design, mechanical, …); `off` disables the gate |
| `flag_prior_experience` | `true` | Adds a verify caveat when a posting asks for prior internship/experience; never a hard gate |
| `flag_cgpa_cutoff` | `true` | Adds a verify caveat when a posting mentions CGPA/GPA; label only (no CGPA value captured), never a hard gate |

Year-gate logic (`assess_year_eligibility` in `taxonomy.py`): explicit final/pre-final-year-only, 1st/3rd/4th-year-only, PhD/Master's/MBA-only, high-school-only and wrong-graduation-batch language is a **mismatch**. Open-ended windows including 2029 ("2027 or later", "from 2028 onwards", "between 2028 and 2030") and preferred-not-required years are accepted, not rejected. Explicit acceptance of 2nd year / 2029 / all years yields **"2nd year eligible"**; no year statement stays visible as **"Year not stated — verify"**. Do not imply a guaranteed hire or treat "Year not stated" as verified eligibility.

Dashboard/digest data fields: `eligibility`, `year_eligible_matches`, `year_unstated_matches`, `year_filtered_out`, `degree_filtered_out`, `filtered_by_gate`, and per-match `yearFit`, `yearLabel`, `yearReason`, `yearEvidence`, `priorExperience`, `cgpaCutoff`, `caveats`.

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
3. Year mismatch when `year_gate = "reject_explicit"`: final/pre-final-year-only, other-year-only (1st/3rd/4th), PhD/Master's/MBA-only, high-school-only, or explicit graduation batch other than 2029. Unstated years are kept as "Year not stated — verify".
4. Degree mismatch when `degree_gate = "related"`: explicit non-CS/IT degree field (law, business, design, mechanical, civil, …); optional/preferred degrees and "any discipline" pass.
5. Not a tech role — title patterns plus description fallback for ambiguous titles like `Research Intern` or `Data Intern`.
6. Scam/fee red flags: registration / processing / security-deposit / training / kit fee, UPI/personal transfer/crypto payment, guaranteed placement/income, "contact only on WhatsApp/Telegram", or "no experience required + pay promise".
7. Suspicious URL: non-`http(s)`, shorteners (`bit.ly`, ...), or raw IP addresses.
8. Company matches `excluded_companies`.
9. Unpaid at a company not reputable enough (when `unpaid_only_reputable = true`).
10. Location policy: on-site/hybrid outside India rejected when `allow_onsite_outside_india = false`; remote-restricted roles abroad allowed only when `allow_jobs_outside_india = true` (with `-20`).

Anti-scam boilerplate (e.g. "we will never ask you to pay a fee", "recruiters will never ask for bank details") is neutralized clause-by-clause before flags, so honest disclaimers do not trigger flags while a real request in a later sentence still does. Soft flags (free email contact, Aadhaar/PAN/bank docs mentioned) remain warnings in the digest.

## Sources (`[sources]` — 65 free, keyless)

| Source | Count | Tier |
|---|---|---|
| Greenhouse official ATS boards (`greenhouse` list) | 36 | official |
| Ashby official boards (`ashby` list) | 19 | official |
| Lever official board (`palantir`) | 1 | official |
| Amazon Jobs search API (`base_query=intern`) | 1 | official |
| Remotive, We Work Remotely, Himalayas, Jobicy, Working Nomads, RemoteOK | 6 | curated |
| Astra (`useastra` / `useastra_pages`, public listing HTML) | 1 | curated |
| Arbeitnow | 1 | aggregator |

Astra notes: no JSON API; the adapter parses the internships embedded in the server-rendered listing pages (defaults: `/data/internships` and `/internships/region/india`), skips `is_expired` rows, builds the URL as `https://useastra.in/internships/<publicSlug>`, and formats stipends with `(estimated)` when they come from Astra's estimate fields. Networking keys: `timeout_seconds = 25`, `max_jobs_per_feed = 500`, `max_details_per_board = 60`, `arbeitnow_pages = 2`. A failing source is isolated and listed in `sources_failed` in `docs/matches.json`; old jobs from failed sources stay active up to 7 days. LinkedIn public URL is best-effort and normally returns HTTP 999 — never a failure of the run.

## Profile and inbox (`[profile]`)

- `github_username = "AbhishekAmarvalli"` — public GitHub profile/repos/topics/README, no token required (optional `GITHUB_TOKEN` raises limits 60 → 5,000/hour).
- `linkedin_url = "https://www.linkedin.com/in/abhishekamarvalli/"` — best-effort only.
- `inbox_dir = "data/inbox"` — put any one of `linkedin_profile.pdf`, `.txt`, `.md`, `.json` (or any filename containing `linkedin` or starting with `resume`; newest wins). Raw exports are git-ignored.
- LinkedIn merge fills name/headline/location/summary/experience/education when present; skills are detected from LinkedIn + GitHub text with `internship_agent/taxonomy.py` (Python, Java, C++, SQL, Pandas, Machine Learning, LLM & Agents, Kotlin, DSA, ...).
- If no inbox export is available (e.g. clean CI checkout), the builder preserves LinkedIn-derived fields/skills from committed `data/profile.json` and records `sources.linkedin.status = "cached"`, `source = "profile.json"`. Never replace cached data with empty data.

## Paid open-source & paid-project discovery (`[paid_oss]`)

Recorded preferences: skills `Python, ML/AI, SQL/pandas, Java, C/C++`; 5–10 h/week during term; 10–20 h/week during breaks; start immediately; prefer microtasks (days); remote from India only; no paid OSS experience yet; minimum compensation "any paid work" (learning + first paid experience focus).

### Keys

| Key | Default | Meaning |
|---|---|---|
| `enabled` | `true` | Turn the paid-project module on/off |
| `include_in_digest` | `true` | Include new paid picks in sent digests (only when new internship matches send) |
| `include_live_feeds` | `true` | Fetch live paid-project sources; `false` uses caches/legacy + curated catalog only |
| `min_score` | `35.0` | Minimum fit score for personal-pick cards (full inventory keeps lower-fit items) |
| `max_dashboard_items` / `digest_items` / `cli_items` | `24` / `3` / `15` | Personal-pick caps; digest sends at most 3 new picks per digest |
| `max_inventory_items` / `inventory_page_size` / `freshness_days` | `500` / `30` / `30` | Dashboard inventory embed cap, default table page size, stale window in days |
| `usd_inr_rate` / `fx_rate_date` / `fx_rate_note` | `88.0` / `"2026-12-25"` / offline note | Configurable offline USD→INR estimate rate + date label (not live FX); shown in UI/CLI |
| `timeout_seconds` | `20` | Per-request timeout for live paid-project feeds |
| `opire` | `true` | Live Opire open rewards (all open tasks; endpoint is unpaginated) |
| `superteam` | `true` | Live Superteam Earn listings + detail pages (plus `superteam_limit = 100`, `superteam_detail_limit = 40`) |
| `cantina` | `true` | Live Cantina public bounties/audit contests (`cantina_limit = 100`) |
| `code4rena` | `true` | Live Code4rena audits (open states only; `code4rena_pages = 3`) |
| `sherlock` | `true` | Live Sherlock contests (running/open states only; `sherlock_pages = 2`) |
| `bugcrowd` | `true` | Live Bugcrowd public bug-bounty engagements (`bugcrowd_pages = 15`) |
| `immunefi` | `true` | Live Immunefi directory parsed from its embedded Next.js payload |
| `algora_legacy` | `true` | Read optional local legacy Algora imports from `data/algora/*.json|*.csv` (never a live feed) |
| `focus_skills` | Python, ML/AI, SQL/pandas, Java, C/C++ | Extra skills considered a match alongside profile skills |
| `learning_goals` | ML/AI research, backend/APIs, data engineering, cloud/DevOps, security/privacy, systems/C++ | Learning-fit goals |
| `domains` | AI/ML tools, developer tools, data & analytics, databases/infra, security/privacy, science/health/social good, web/full-stack | Domain-fit labels |
| `location` / `experience_level` / `preferred_start` | `India` / `none` / `immediate` | Context for gates (experience gate applies when `experience_level` is `none`/empty and a project grant needs a track record) |
| `availability_term_hours` / `availability_break_hours` | `10` / `20` | Weekly-hour limits; full-time/30h roles trigger a time gate |
| `prefer_microtasks` | `true` | Boosts microtask pace when true |
| `skill_weight` / `learning_weight` / `money_weight` / `speed_weight` / `access_weight` | `0.35 / 0.25 / 0.20 / 0.12 / 0.08` | Weights, normalized to sum to 1 |

Dataclass defaults for some live toggles are `False`, but the shipped `config.toml` sets all 8 toggles `true`. Keep shipped config and tests aligned.

### Paid-project sources (`oss/feeds.py`)

| Source | Transport / endpoint | Notes and filters |
|---|---|---|
| Opire | `https://app.opire.dev/api/backend/rewards` keyless JSON | All open rewards in one response; `pendingPrice` USD cents; competition = max(claimers, trying) with claim/linked-PR counts; spam/abuse filtered; `data/oss_live.json` legacy cache + per-source cache fallback |
| Superteam Earn | `https://earn.superteam.fun/api/listings?limit=100` + listing detail HTML (JSON in `props.pageProps.listing`) | Open listings only; deadline/past filtering; bounty/grant/project classified; sponsor verified flag + caveat when unverified; explicit non-India region hidden, ambiguous kept with caveat; India payout/KYC/crypto-tax caveat |
| Cantina | `https://api.cantina.xyz/api/v0/opportunities?limit=100&kind=public_bounty,public_contest&status=live` | Live `public_bounty` / `public_contest`; prize pot, currency, deadline, asset scope; KYC required, submission fee, restricted `joined` caveats; only explicit `updatedAt` treated as update timestamp (creation date kept as `published_at`); spam filtered |
| Code4rena | `https://code4rena.com/api/v1/audits?perPage=100&page=1` | Parses open/active/live/upcoming/scheduled/judging states; current API only returns `Completed` audits, so gracefully `[]` with hidden closed count; proof-of-concept/known-findings/code-access caveats |
| Sherlock | `https://audits.sherlock.xyz/api/contests?page=N` | Open-state parser (`RUNNING`/active etc.) with prize pool, best-efforts/KYC caveats; current public API only returned `FINISHED` items → graceful `[]` |
| Bugcrowd | `https://bugcrowd.com/engagement_listings.json?category=bug_bounty&page=N&sort_by=promoted&sort_direction=desc` | Public open engagements only; demo/banned/private/closed and internal `Test-PE-*` QA listings filtered; duplicate title suffixes / VDP labels cleaned; cash range vs non-cash points/swag labelled, with `Points - $X` marked max-cash-only + caveat; service/industry metadata; spam filtered; `competition_known=false` |
| Immunefi | `https://immunefi.com/bug-bounty/` Next.js flight payload | Decodes `self.__next_f.push` chunks + JSON array; active only (paused/closed and stale beyond freshness window filtered); max bounty in cents → USD, vault balance, platform-reported total paid/response time, KYC/invite-only/pay-to-submit caveats; no JSON API |
| Algora legacy | Local `data/algora/*.json` / `*.csv` only | Optional import merged into inventory; labelled `algora_legacy`, not live, trust community/unverified; accepted fields documented in `data/algora/README.md`; claim count and linked PRs parsed; legacy stale items stay caveated rather than hidden |

Live fetch failure or offline mode falls back to each source's cache; no cache → that source contributes nothing. `live_feeds[source].status` is `ok`, `empty`, `cached`, `skipped_offline`, `disabled` or `error` (plus `files`/`records`/`errors`/`hidden` counts where relevant).

**Deliberately excluded / gated:** Algora live (pivoted in 2026 to technical recruiting; bounty/API routes 404/redirect — no unvetted escrow mirrors), HackerOne (directory GraphQL unresolved; security covered by Bugcrowd + Immunefi).

### Paid-project score and ranking

```
raw = 100 * (skill_w*skill_fit + learning_w*learning_fit + money_w*money_fit
             + speed_w*speed_fit + access_w*access_fit)
score = clamp(raw * gate_multiplier, 0, 100)
expected_reward_heuristic = pay_usd_est * competition_odds * pay_certainty * effort_factor
competition_odds = 1 / (1 + effective_competition/4)
effective_competition = competition when competition_known else 8  # neutral placeholder, not a floor
```

- `skill_fit`: weighted profile skills found in title/org/description/skills/pay/timeline text (≈4 weighted skills = 1.0).
- `learning_fit`: matched learning goals (patterns over text, 2 goals = full) + small domain bonus.
- `money_fit`: `0.55*pay_certainty + 0.45*amount_fit*competition_odds`; certainty guaranteed 1.0, bounty 0.8, varies 0.65, select 0.55, prize 0.4.
- `speed_fit`: pace (microtask 1.0, cohort 0.55, project 0.35), intensity (flexible 1.0, part-time 0.8, unknown 0.6, full-time 0.3), availability (open 1.0, upcoming 0.85, tba 0.45), weekly-hours fit (≤ term 1.0, ≤ break 0.45, above break 0.05, unknown 0.75/0.5).
- `access_fit`: remote, India eligibility (yes 1.0, check 0.75, conditional 0.25), student-friendly, no experience required.
- `gate_multiplier`: time gate ×0.72 (hours above break limit, e.g. 30 h/week), eligibility gate ×0.85 (conditional India eligibility, e.g. Outreachy), experience gate ×0.85 (project grant needing track record when `experience_level = "none"`). Freedom-tech entries ×0.75.
- `net_expected_usd`: compatibility field storing the expected-reward heuristic (reward × odds × pay certainty × effort factor), used for ordering and the inventory column. It is not net profit after expenses and not guaranteed income.
- **Sort order**: `score` (personal fit) desc → `net_expected_usd` desc → freshness days asc → deadline/title. Expired deadlines are flagged and excluded from `build_oss_results`; items still reading TBA/upcoming are marked in the UI. `catalog_verified_on` currently `2026-12-25`.

### Enrichment, labels and filters (`oss/enrich.py`)

- **Pay**: every stated reward is labelled by pay kind (stipend if accepted, cash bounty, security bug bounty, audit contest prize pool, grant, paid contract, paid trial, swag/kudos/points, varies, prize). `guaranteed` means paid if accepted, not guaranteed selection; prize pools/winner shares are labelled `prize` and caveated. Original currency always shown (`$250`, `100 EUR`, `25,000 USDC`); USD estimate from a static offline fiat table (EUR/GBP/INR) + stablecoins ≈$1; INR estimate via `usd_inr_rate`/`fx_rate_date` labelled `≈ ₹… INR est.`; unknown tokens show original currency only. Minimum/range/max/pool basis shown; rewards > 0 kept; no stated reward labelled “Reward not stated — verify on platform”. All caveats are shown on cards and inventory rows.
- **Effort / skill / portfolio**: effort inferred from timeframes or text is always `(estimated)` (microtask <2h, short, day, days, week, multi-week); skill level beginner/intermediate/advanced with reason; portfolio value low/medium/high.
- **Trust/scam**: levels `verified_platform`, `community` (legacy imports), `unverified`; funding proof, repo activity, clarity label, scam signals. Spam/abuse and obvious unfunded-escrow/unverified mirror patterns hidden; remaining unknowns caveated. Never claim a listing is guaranteed genuine.
- **Eligibility**: explicit non-India residency/region hard mismatches hidden; ambiguous wording kept with caveat; India payout/KYC/crypto-tax caveats attached per category; legacy Algora always caveated.
- **Freshness**: only explicit update timestamps count; `freshness_days` default 30; expired/closed/assigned excluded by parsers; boards without update timestamps (Opire, Bugcrowd, Code4rena, Sherlock, Cantina) count as observed open this refresh; curated/legacy never hidden for staleness.
- **Competition**: verified solver/applicant/claimer counts shown (Opire counts distinct users trying + claiming; `Example:` demo rows hidden); linked PRs and claims counted; crowded tasks discounted in `competition_odds`. When the source does not publish a competitor count (Bugcrowd, Immunefi, Code4rena, Sherlock, curated) or only publishes an activity proxy (Cantina findings, Superteam submissions, Code4rena/Sherlock participants), `competition_known = false`, a caveat is added, the raw proxy stays visible only as labelled activity, and ranking uses the neutral placeholder of 8 competitors — never treat unknown as zero. Older caches missing `competition_known` are migrated on load for these sources. Dedupe/merge prefers a known count over an activity proxy.
- **Dedupe/merge**: normalised GitHub issue key (`github:owner/repo#N`), URL key, or title/org text key; merged row keeps primary id/source, lists all `sources` and `reward_summaries`, `source_meta.merged_sources`.

### Inventory, state and digest (`oss/rank.py`, `oss/state.py`)

- Outputs: full snapshot `data/paid_projects_inventory.json` (gitignored; all open items, not capped), ranked cache `data/oss_matches.json` (gitignored), local state `data/paid_projects_state.json` (gitignored), per-source cache `data/paid_projects_cache.json` (gitignored), optional legacy imports `data/algora/*` (gitignored except `README.md`).
- Dashboard payload: `paid_oss.items` sliced to `max_dashboard_items`; `paid_oss.inventory` sliced to `max_inventory_items`; `inventory_total` is the full open count; `settings` includes weights, FX rate/date/note, freshness, inventory page size/cap, source toggles.
- **CLI workflow**: `--set-status ITEM_ID STATUS [--note TEXT]`, `--list-tracked [--status-filter STATUS]`, `--draft ITEM_ID`, `--inventory`; canonical statuses `new`, `saved`, `ignored`, `applied`, `submitted`, `won_paid`, `lost_closed`; synonyms (`won`, `paid`, `apply`, `closed`, …) normalized. State stores `first_seen`, `last_seen`, `source_status`, `auto_status`, `user_status`, `notified_at`, `notes`, `history` (last 40).
- **Dashboard workflow**: statuses live only in browser `localStorage` key `ia-paid-status`; draft modal builds a copyable comment draft from JS `proposalDraft`; export buttons download embedded rows with browser statuses as JSON/CSV. Nothing is auto-applied or posted.
- **Auto-close**: only for sources that refreshed successfully (`ok`; `empty` for Algora legacy is also authoritative) and only for entries whose `source_status` is `open` and whose user status is in `{new, saved, applied, submitted}` → `lost_closed`; won/ignored stay, history is appended; relisted items reopen with history. Failed/offline sources never close anything.
- **Digest**: selects up to `digest_items` (3) new picks from `items` + `inventory`, excluding `expired`, user status in `{ignored, lost_closed, won_paid}`, and entries already `notified_at`; dedupes and sorts by score desc; marks `notified_at` only after actual `sent_smtp` / `sent_resend` (not dry-run, outbox-only, disabled or no-new-mail). Includes pay/effort/skill/trust/competition/caveats/links. No separate paid-only email.

### Known limitations

- Algora live is closed/pivoted; only local legacy imports are accepted and are never live.
- HackerOne is not implemented (unresolved directory GraphQL).
- Code4rena and Sherlock public endpoints currently expose only completed/finished contests; open-state parsing is ready but returns empty until endpoints list open rounds.
- FX/INR values are offline estimates with a fixed configured rate/date; crypto/stablecoin payouts to India carry KYC, tax/TDS and platform-availability risk — not tax advice.
- Platform-reported funding/metrics can be stale; always verify on the official page before working.

## Hackathons (`[hackathons]`)

Upcoming hackathons aggregated from nine keyless public sources for the dashboard and the digest's top picks: Devpost (`devpost.com/api/hackathons?status[]=open`), Devfolio (listing `__NEXT_DATA__` plus `https://{slug}.devfolio.co/` detail pages), MLH season markdown (`https://www.mlh.com/seasons/{season}/events.md` plus per-event `.md`; season auto-rolls to next year from August), Unstop (`unstop.com/api/public/opportunity/search-new?opportunity=hackathons`), DoraHacks (`dorahacks.io/api/v1/hub/hackathons`), HackerEarth compete listings, Hack2skill innovator list, Kaggle active competitions, plus curated SIH/university tech fests + optional `data/techfests.json`. Per-source cache: `data/hackathons_cache.json`; ranked output: `data/hackathons_matches.json` (both git-ignored). `--offline` uses the cache only and never touches the network.

| Key | Default | Meaning |
|---|---|---|
| `enabled` | `true` | Toggle the Hackathons section |
| `min_score` | `25.0` | Minimum hackathon score shown |
| `max_dashboard_items` | `60` | Best-fit card cap on the dashboard; every eligible near-you event is kept beyond the cap |
| `cli_items` | `15` | Default rows printed by `hackathons` |
| `home_country` / `home_city` / `home_region` | `"India"` / `""` / `""` | Home base for “Near you”; empty city means country-level near me (India offline/hybrid counts as near, with a caveat) |
| `timeout_seconds` | `20.0` | Per-request timeout |
| `fee_policy` | `"free_only"` | Hide paid events and events whose fee is unknown; other value shows all eligible events with labels |
| `eligibility_policy` | `"hide_mismatches"` | Hide explicit hard eligibility mismatches (high-school/PhD/postgraduate/professional/startup/foreign-only); keep ambiguous restrictions with caveats |
| `team_preference` | `"solo_or_small"` | Boost solo/small-team-friendly events (all themes equal) |
| `beginner_preference` | `"no_preference"` | No beginner preference by default |
| `include_in_digest` / `digest_items` | `true` / `3` | Include top hackathon picks in digests that send (never a hackathon-only email) |
| `refresh_days` | `7` | Per-source cache freshness (weekly; `--refresh-hackathons` forces refresh) |
| `devpost` / `devpost_pages` | `true` / `6` | Devpost open hackathons API pages |
| `devfolio` / `devfolio_detail_limit` | `true` / `24` | Devfolio listings + up to N detail pages for venue/mode/fee enrichment |
| `mlh` / `mlh_season` / `mlh_detail_limit` | `true` / `""` / `60` | MLH season listings + up to N event pages (registration link, prizes); empty season = auto |
| `unstop` / `unstop_pages` | `true` / `2` | Unstop search pages (10 per page, newest first) |
| `dorahacks` / `dorahacks_pages` | `true` / `2` | DoraHacks hub pages (50 per page) |
| `hackerearth` | `true` | HackerEarth compete listings |
| `hack2skill` / `records` | `true` / `100` | Hack2skill innovator list (`hack2skill_records`) |
| `kaggle` / `kaggle_limit` | `true` / `50` | Kaggle active competitions (POST listings) |
| `university_techfests` | `true` | Curated SIH + university tech fests + optional `data/techfests.json` |

### Hackathon labels and score

- **Mode**: `online`, `offline` (in person), `hybrid`, or `unknown`; Devfolio `is_online`/`is_hybrid` and description wording (“Online Preliminary Round + Offline Final Round”) are read before defaulting. Unknown mode is labelled “Format not stated — verify”.
- **Fee**: `free` or `paid` only when the listing/platform explicitly states it (Unstop `isPaid`/payment services, Devfolio detail/FAQ fee text, MLH/Devpost wording); otherwise `unknown` → **“Fee not stated — verify on the official page”**. The symbolised/currency amount is shown only when parsed (e.g. Unstop `₹299`, Devfolio `€25`). When merged sources disagree, cost becomes `unknown` with “Sources disagree on the fee — verify on the official page”.
- **Near me**: `online` (join from anywhere — not counted as near), `near` (offline/hybrid in home country; city-matched when `home_city` is set, region-matched when `home_region` is set), `home_country` (in country but outside saved city/region), `abroad`, `unknown` (location not stated). Hybrid abroad shows an online-option note. Devfolio description venue hints (e.g. “Final Venue: Karpagam Academy of Higher Education (KAHE), Coimbatore, Tamil Nadu”) resolve country/venue instead of guessing.
- **Score (0–100)**:
  ```
  raw = 100 * (0.34*skills + 0.16*relevance + 0.22*access + 0.12*cost
               + 0.09*timing + 0.07*beginner)
  score = clamp(raw * multiplier, 0, 100)
  ```
  `access` rewards free/online/near-you and Indian eligibility; gates reduce score for invite-only (`×0.55`) and passed registration or ended events (`×0.5`). Under `eligibility_policy = "hide_mismatches"`, explicit hard mismatches (high-school-only, PhD/doctoral-only, postgraduate-only, professionals-only, startups-only, foreign-residency-only) are hidden; soft restrictions (women-only, 18+, India-residency, invite-only) stay with verify caveats.
- **Dates/status**: `upcoming`, `in_progress` (no registration deadline, event running), `reg_closed`, `unknown` or `ended`; the card lists registration deadline vs event dates and days left. Expired events stay out of eligible results.
- **Dedupe**: same normalized title with compatible dates (prefer end dates within ±21 days) merges across sources; richer listing becomes primary and `also_on` records the other platforms. Dashboard payload carries `items` (sliced), `summary.eligible` (all eligible before the slice), `summary.shown`, `summary.near/online/offline/free/paid/fee_unknown`, `sources` and `settings.weights`.
- **Honesty**: facts come from public listings and can change; every card says verify dates, fee, venue and eligibility on the official page. Never invent a fee, city or deadline.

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

- Tests: `python -X utf8 -m unittest discover -s tests -t .` — 219 stdlib `unittest` tests, HTTP mocked, no network needed; CI on Python 3.11, 3.12, 3.13. Paid-project discovery tests live in `tests/test_paid_projects.py` (legacy contract in `tests/test_paid_oss.py`), hackathon tests in `tests/test_hackathons.py`; dashboard assertions in `tests/test_dashboard.py`.
- Core deps: none beyond Python 3.11+ standard library.
- Optional: `pypdf` (LinkedIn PDF parsing), `sentence-transformers` (embeddings), `llama-cpp-python` (local LLM). They are listed in `requirements-optional.txt`; absence must always fall back gracefully (TF-IDF, no LLM).
