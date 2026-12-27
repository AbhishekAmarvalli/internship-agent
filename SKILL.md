---
name: Internship Agent
description: Operate, configure, troubleshoot, and extend this repository's zero-cost AI internship matcher. Use when asked to find or rank internships, refresh GitHub/LinkedIn profile data, fetch or score jobs, preview or send the email digest, update the dashboard, change remote/location/pay/company policies, or debug GitHub Actions, GitHub Pages, Resend, Gmail SMTP, and the internship_agent codebase.
---

# Internship Agent (OpenCode skill)

This repository is both a working internship-matching agent and an OpenCode skill.
Use this skill to operate it safely for Abhishek (2nd-year B.Tech CSE, India-based, remote preferred).

- **Public repo:** https://github.com/AbhishekAmarvalli/internship-agent
- **Dashboard:** https://abhishekamarvalli.github.io/internship-agent/
- **Project-local skill copy:** `.opencode/skills/internship-agent/SKILL.md` points back to this file.
- **Supporting references** (in `.opencode/skills/internship-agent/references/`):
  - `operations.md` — commands, pipeline steps, data files, git/Actions playbook
  - `configuration.md` — all config keys, scoring formulas (jobs + paid OSS), location policy, sources, gates
  - `troubleshooting.md` — common failures and exact fixes

## Locate the workspace

The project root contains `pyproject.toml`, `config.toml`, `internship_agent/`, `tests/`, and `docs/`.

- If `INTERNSHIP_AGENT_HOME` is set, use that directory.
- Otherwise, if the current working directory contains `pyproject.toml` and `internship_agent/`, use it.
- If this skill was installed by cloning the whole repo to `~/.config/opencode/skills/internship-agent`, that clone's root is the project root.
- Run CLI commands **from the project root**. On Windows always use `python -X utf8` (the console may be cp1252):

```powershell
python -X utf8 -m internship_agent status
```

## Hard rules

1. **Never expose secrets.** Never print, echo, commit, or paste values from `.env` or GitHub secrets (`SMTP_PASS`, `RESEND_API_KEY`, `GITHUB_TOKEN`, etc.). Check `gh secret list` for **names only**. Never add `set -x` or SMTP debug logging around credentials.
2. **Never commit ignored data.** `.env`, `data/inbox/*` (except `README.md`), `data/agent.db*`, `data/oss_live.json`, `data/oss_matches.json`, `data/paid_projects_*.json` (cache, full inventory snapshot, local workflow state), `data/algora/*` (except `README.md`), `data/hackathons_cache.json`, `data/hackathons_matches.json`, `data/outbox/`, `data/raw/`, `logs/`, `models/`, and `*.log` are git-ignored. Only `data/profile.json` and `docs/` are committed runtime outputs.
3. **Do not send real email unless the user asks or a scheduled workflow is already configured.** Prefer `run --dry-run` first; it writes previews and marks nothing notified. `test-email` also sends a real message.
4. **Jobs are not guaranteed genuine.** Never claim a listing is verified. Show caveats (pay not stated, company not on reputable list, work-authorization caveat). Never pay any fee; apply via the official careers page. The agent never auto-applies and never bypasses logins/anti-bot blocks.
5. **Keep the location policy unless asked to change it.** Current policy: India-based; remote roles outside India are allowed with a penalty and caveat; on-site/hybrid roles outside India are rejected.
6. **Keep the core dependency-free.** Core runtime must stay Python 3.11+ standard library only. Optional extras (`pypdf`, `sentence-transformers`, `llama-cpp-python`) are optional; TF-IDF must always work without them.
7. **The repo is public.** `data/profile.json` and `docs/` are world-readable. Do not add personal data from inbox exports or secrets there beyond what the profile builder already produces.
8. **Keep eligibility gates honest.** The configured profile is 2nd-year B.Tech CSE, started 2025, graduating 2029. Keep `year_gate = "reject_explicit"` (drop final/pre-final-year-only, 1st/3rd/4th-year-only, PhD/Master's/MBA-only, high-school, and wrong-graduating-batch roles) and `degree_gate = "related"` unless the user explicitly changes policy. Exception per user policy: recent-grad / 2025–2026-batch-only postings are **kept with a caveat** ("Recent-grad role — verify") instead of rejected; 2027-batch-only and other explicit year mismatches are still rejected. Never weaken gates or inflate labels to manufacture matches. Unstated years stay visible as **"Year not stated — verify"**; use **"2nd year eligible"** only when the posting's stated criteria accept 2nd year / 2029. Prior-experience and CGPA checks are label-only verify caveats. The full dashboard requires score ≥ 40 and the digest ≥ 45.
9. **Never invent hackathon facts.** Show fee, mode, dates and location only as the source states them. Label a hackathon **Free** or **Paid** only when the listing/platform explicitly says so; otherwise use **"Fee not stated — verify on the official page"**. Default policy (`fee_policy = "free_only"`) **shows only events explicitly labelled Free**; paid and fee-not-stated events are hidden and counted (`hidden_paid`, `hidden_fee_unknown`). `eligibility_policy = "hide_mismatches"` hides explicit mismatches (high-school-only, PhD/doctoral-only, postgraduate-only, professionals-only, startups-only, foreign-residency-only); soft restrictions (women-only, 18+, India-residency, invite-only) stay with a caveat and invite-only is down-weighted. All themes count equally; solo or small teams (≤4) get a small boost; beginner-friendliness has minimal weight; **prize pool is shown first** on cards. Sources: Devpost, Devfolio, MLH, Unstop, DoraHacks, HackerEarth, Hack2skill, Kaggle and curated university tech fests (SIH + optional `data/techfests.json`), refreshed weekly per source (`refresh_days = 7`; `--refresh-hackathons` forces). Show online vs in-person/hybrid from the source (flag hybrid when an online preliminary round pairs with an offline final). “Near you” is offline/hybrid in `home_country` (India default) — country-level when no `home_city`/`home_region` is saved; never invent a city. Keep the default near-me policy unless the user asks to change it.
10. **Keep paid-project discovery honest.** Never present legacy local Algora imports as live, never scrape unvetted escrow mirrors, and never treat a platform listing as guaranteed funding. Keep source toggles, original currency, offline USD/INR rate + date estimates (labelled), “(estimated)” effort, skill-level/portfolio labels, trust/funding/scam caveats and India payout/KYC/crypto-tax caveats. Hide only explicit eligibility mismatches; keep ambiguous ones with caveats. Full inventory snapshots (`data/paid_projects_inventory.json`), per-source cache, CLI workflow state (`data/paid_projects_state.json`) and local `data/algora/*` imports are local/gitignored and must never be committed; the dashboard embeds a capped slice and stores statuses only in browser `localStorage` (`ia-paid-status`). Never auto-apply or auto-post a draft proposal — drafts are copyable text the user submits manually. Digest paid picks are the top `digest_items` (3) new picks, notified once, and marked only after an actual send.

## Default playbooks

### 1. Orient / status

```powershell
git status --short
python -X utf8 -m internship_agent status
```

`status` reports profile, DB stats, email-configured booleans (not secret values), thresholds, source counts, eligibility gates, paid-OSS summary and hackathon summary. Also read `docs/matches.json` (`eligibility`, `stats`, `matches`, `paid_oss`, `hackathons`) for the live dashboard state; note `year_filtered_out`, `degree_filtered_out`, `year_eligible_matches`, `year_unstated_matches`, per-match `yearFit` / `yearLabel` / `caveats`, and `hackathons.summary` / `hackathons.items`.

### 2. Refresh the profile

- GitHub public profile, repos, languages and topics are fetched automatically from `config.toml`.
- For LinkedIn, the user must save an export into `data/inbox/` (for example `linkedin_profile.pdf`, or `.txt` / `.md` / `.json`; newest matching file wins). The public LinkedIn URL returns HTTP 999 and is best-effort only.
- Run:
  ```powershell
  python -X utf8 -m internship_agent profile
  ```
  Verify `sources.linkedin.status` in `data/profile.json`:
  - `ok` — parsed from the inbox export;
  - `cached` — no inbox export available (e.g. clean CI checkout), so LinkedIn-derived fields and skills were preserved from the committed `profile.json`; never drop them;
  - `missing` — no LinkedIn data yet.
- Commit only `data/profile.json` (the raw export stays git-ignored).

### 3. Fetch, score, preview, then send

```powershell
# Full dry run: profile -> fetch 65 sources -> score -> preview digest -> rebuild dashboard
python -X utf8 -m internship_agent run --dry-run

# Re-score cached jobs only (after changing preferences/thresholds)
python -X utf8 -m internship_agent run --no-fetch --dry-run

# Real digest (only when the user asks, or through the scheduled workflow)
python -X utf8 -m internship_agent digest
```

After a dry run, inspect the JSON summary and:

- `data/outbox/digest_latest.html` / `digest_latest.txt` — what would be emailed;
- `docs/index.html`, `docs/matches.json`, `docs/matches.js` — dashboard;
- `sources_ok` vs `sources_total`, `eligible`, `shown`, `digest.count`, `digest.status`, `digest.detail`, `digest.notified`.

`digest --dry-run` and `digest --limit N` also exist. If sending fails, `status` is `outbox_only` / `error`, **nothing is marked notified**, and pending items will be sent once email works. `run --offline`, `run --no-email`, `run --no-profile-refresh`, `run --no-linkedin-refresh`, `run --no-public-scrape` are available; see `operations.md`.

### 3b. Discover paid projects (`oss`)

```powershell
python -X utf8 -m internship_agent oss                  # refresh live/curated sources, top personal picks
python -X utf8 -m internship_agent oss --refresh        # explicit manual refresh (same online path)
python -X utf8 -m internship_agent oss --offline        # per-source caches + legacy import + curated only
python -X utf8 -m internship_agent oss --inventory --limit 50   # full inventory, not just personal picks
python -X utf8 -m internship_agent oss --kind bounty --live
python -X utf8 -m internship_agent oss --json --limit 50
python -X utf8 -m internship_agent oss --draft ITEM_ID  # comment draft; never auto-posted
python -X utf8 -m internship_agent oss --set-status ITEM_ID applied --note "posted on platform"
python -X utf8 -m internship_agent oss --list-tracked --status-filter applied
```

- **Two layers.** The curated catalog (`internship_agent/oss/catalog.py`, facts `verified_on = 2026-12-25`) covers mentorship, fellowships, sponsored grants and prize hackathons. Live keyless sources (`oss/feeds.py`) cover: Opire (all open rewards, unpaginated), Superteam Earn (listings + detail), Cantina (bounties + audit contests), Code4rena audits, Sherlock contests, Bugcrowd public engagements, Immunefi directory (embedded Next.js payload), plus optional local legacy Algora import from `data/algora/*.json|*.csv` (`parse_algora_records` / `load_algora_legacy_imports`). Each source has its own `[paid_oss]` toggle, all `true` in `config.toml`.
- **Algora live is deliberately skipped.** Its public bounty routes/APIs returned 404/redirect home after the 2026 pivot to technical recruiting; never scrape unvetted GitHub “escrowed” mirrors. Local legacy imports are marked legacy/unverified/not live, merged into inventory, and caveated for staleness/funding.
- **Known source gaps (documented, don't silently fake):** HackerOne directory GraphQL is unresolved so it is omitted (security category = Bugcrowd + Immunefi). Sherlock's public contest feed currently returns only `FINISHED` items and Code4rena's API only `Completed` audits — open-state parsers exist and return `[]` gracefully when nothing is open (`status: ok, count: 0`). Cantina currently supplies live audit contests.
- **Cache/failure:** each live source caches under `data/paid_projects_cache.json` (git-ignored; legacy `data/oss_live.json` remains compatible). A failed live fetch falls back to that source's cache; `--offline` uses caches only and never touches the network. Source statuses are `ok | empty | cached | skipped_offline | disabled | error`; Algora legacy import status is `ok | empty | error | disabled`. Manual refresh = run `oss` online or pass `--refresh`; the pipeline refreshes every run.
- **Ranking (`oss/rank.py` + `oss/enrich.py`):** score = `100 * (0.35*skill + 0.25*learning + 0.20*money + 0.12*speed + 0.08*access) * gate_multiplier`, then sort by score desc, **expected-reward heuristic** desc (field `net_expected_usd` kept for compatibility: `pay_usd_est * competition_odds * pay_certainty * effort_factor` — reward × odds × certainty × effort, not net profit), freshness desc. `competition_odds = 1 / (1 + effective_competition/4)`: exact published competitor count when `competition_known=true` (including 0); otherwise a neutral placeholder of 8 (not a floor) plus a caveat (Bugcrowd, Immunefi, Code4rena, Sherlock, curated, or when a listing only exposes an activity proxy such as submissions/findings). Opire uses the distinct union of trying + claiming users, and `Example:` demo rows are hidden. Gate penalties: time over break limit, conditional eligibility, project grant needing experience. Keep the pay labels accurate: `guaranteed` means "stipend if accepted" (selection itself is competitive), never guaranteed selection; prizes/pools are not guaranteed payouts. Low-fit items stay in the full inventory even when below `min_score`.
- **Pay / FX / estimates:** label every stated reward by pay kind (stipend if accepted, cash bounty, security bounty, audit prize pool, grant, paid contract, paid trial, swag/kudos/points…), preserve original currency, add USD + `≈ ₹… INR est.` using offline `usd_inr_rate` / `fx_rate_date` (default `88.0` / `2026-12-25`, editable; not live FX), mark unknown tokens unconverted, keep any reward `> 0` with min/range/max/pool basis. Curated INR amounts convert via the offline rate (C4GT ₹1,00,000 → $1,136.36; FOSS Hack ₹5,00,000 pool → $5,681.82) and GSoC's $1,500 is caveated as the medium-tier India estimate. Stablecoins (including USDG) need no redundant USD suffix. Bugcrowd `Points - $X` ranges are labelled max-cash-only with a caveat (only the top band is cash); Bugcrowd internal `Test-PE-*` listings are filtered, duplicate title suffixes and VDP labels are cleaned up. Superteam prize/pool listings ("prize pool", "winners", "revenue share", "up to $") are labelled `prize` / pool, not guaranteed bounties. Effort inferred from text/timeframe is always labelled `(estimated)`; skill level (beginner/intermediate/advanced), portfolio value, trust level (verified platform / community / unverified), funding proof, repo activity, clarity, scam signals are shown. Eligibility: explicit non-India mismatches hidden; ambiguous or India-payout/KYC/crypto-tax concerns stay with caveats. Freshness: `freshness_days` default 30 using explicit update timestamps; live boards without one count as observed open this refresh; curated/legacy are not hidden for staleness. Dedupe/merge by repo+issue/URL (fallback title/org) keeping all `sources` and reward summaries; a merged row prefers a real known competitor count over an unknown-source activity proxy.
- **Outputs:** full local inventory snapshot `data/paid_projects_inventory.json` (all open items, git-ignored; not committed), `data/oss_matches.json` (git-ignored cache with `items`, `inventory`, `inventory_total`, `live_feeds`, `settings`), `docs/matches.json` → `paid_oss` (`items` capped at `max_dashboard_items = 24`; `inventory` capped at `max_inventory_items = 500`), `status.paid_oss`, and digest picks. Pipeline refreshes after scoring jobs.
- **Local workflow (`oss/state.py`):** statuses `New → Saved / Ignored / Applied → Submitted → Won/Paid` or `Lost/Closed`, stored in git-ignored `data/paid_projects_state.json` for CLI (`--set-status`, `--list-tracked`, `--status-filter`, `--note`) and separately in browser `localStorage` (`ia-paid-status`) for the dashboard. `apply_state_to_rows` adds `first_seen`/`last_seen`/`source_status`/`auto_status`; auto-close runs only for sources that refreshed successfully (`ok`/`empty` for legacy) and only moves active statuses (not won/lost/ignored) to `lost_closed`; relisted items reopen with history. Drafts via Python `build_proposal_draft` / dashboard `proposalDraft` include problem understanding, proposed approach, test plan, time estimate and verification questions — copy only, user submits.
- **Digest:** `select_digest_picks` draws from `items` + `inventory`, excludes ignored/won/lost/expired/already-notified, dedupes, sorts by score, takes at most `digest_items = 3`; marks `notified_at` via `mark_picks_notified` only after `sent_smtp` / `sent_resend` (never dry-run/outbox/disabled), so each new pick is emailed once. Digest includes pay kind, effort/skill/trust, competition and caveats.
- Paid-project user preferences remain in `[paid_oss]` (skills `Python, ML/AI, SQL/pandas, Java, C/C++`; term 5–10 h/week, break 10–20 h/week; immediate; microtasks preferred; remote from India; no prior paid OSS experience; any paid work). Keep these unless the user asks.

### 3c. Upcoming hackathons (dashboard section)

```powershell
python -X utf8 -m internship_agent hackathons                 # refresh sources, print top 15
python -X utf8 -m internship_agent hackathons --near --limit 5
python -X utf8 -m internship_agent hackathons --mode online --cost free --json
python -X utf8 -m internship_agent hackathons --offline       # cached per-source listings only
```

- Sources (`internship_agent/hackathons/feeds.py`): nine keyless public sources — Devpost hackathons API, Devfolio `__NEXT_DATA__` + detail pages, MLH season markdown + per-event `.md`, Unstop public search, DoraHacks hub API, HackerEarth compete JSON, Hack2skill innovator list, Kaggle active competitions (POST), and curated SIH/university tech fests + optional `data/techfests.json`. Per-source cache lives in `data/hackathons_cache.json` (git-ignored); ranked output in `data/hackathons_matches.json` (git-ignored) and `docs/matches.json` → `hackathons`.
- Facts are conservative: fee is `free`/`paid` only with explicit listing wording (Unstop flags/payment, Devfolio detail/FAQ, MLH/Devpost text), otherwise `unknown` → “Fee not stated — verify on the official page”. Mode comes from the listing (online, offline/in person, hybrid); Devfolio descriptions like “Online Preliminary Round + Offline Final Round” become hybrid with the stated final venue. Conflicting sources become unknown with “Sources disagree on the fee”.
- Near-me tiers: `online` (join from anywhere, not near), `near` (offline/hybrid in `home_country`, narrowed to `home_city`/`home_region` only when saved), `home_country` (offline/hybrid in India but outside saved city/region), `abroad`, `unknown` (location not stated — verify). With the current empty `home_city`/`home_region`, any India offline/hybrid event counts as near with a “No home city is saved — verify travel” caveat.
- Ranking (`internship_agent/hackathons/rank.py`): 0–100 from skills 0.34, relevance 0.16, access 0.22, cost 0.12, timing 0.09, beginner 0.07, then gate multipliers for invite-only (0.55) and passed registration/ended dates (0.5). Explicit eligibility mismatches (high-school-only, PhD/doctoral-only, postgraduate-only, professionals-only, startups-only, foreign-residency-only) are hidden under default `eligibility_policy = "hide_mismatches"`; soft restrictions (women-only, 18+, India-residency, invite-only) stay with caveats.
- Dashboard payload caps at 60 best-fit cards (`max_dashboard_items`) plus every eligible near-you event beyond the cap; `summary.eligible` vs `summary.shown` explains the slice. When enabled, the digest includes the top `digest_items` (3) hackathon picks in any digest that sends; no hackathon-only email is sent.
- Cross-source dedupe merges same normalized title with compatible dates; the richer listing becomes primary and `also_on` records the other platform(s).

### 4. Change ranking or policy

- Edit `config.toml` (documented in `configuration.md`). Eligibility lives in `[eligibility]`: `degree = "B.Tech CSE"`, `year_of_study = 2`, `graduation_year = 2029`, `year_gate = "reject_explicit"`, `degree_gate = "related"`, `flag_prior_experience = true`, `flag_cgpa_cutoff = true`. Never change hard safety or year/degree gates silently to manufacture matches; explain the trade-off. CGPA and prior-experience flags are label-only by design.
- After changing thresholds/preferences:
  ```powershell
  python -X utf8 -m internship_agent run --no-fetch --dry-run
  ```
- If code changed, run tests:
  ```powershell
  python -X utf8 -m unittest discover -s tests -t .
  python -X utf8 -m compileall -q internship_agent tests
  ```
- The suite is **219** stdlib-only tests with all HTTP mocked; it should pass without network (Windows: `python -X utf8 -m unittest discover -s tests -t .`). Update `README.md` if behavior/config/snapshot changes.

### 5. Email setup and delivery

Current recommendation for GitHub Actions is **Resend HTTPS API**; Gmail SMTP works locally but GitHub-hosted runners are often disconnected by Gmail during AUTH (`Connection unexpectedly closed`).

- **Resend:** set repository secret `RESEND_API_KEY`; leave `MAIL_FROM` empty so the sandbox sender `onboarding@resend.dev` is used; mail goes to `abhishekamarvalli@gmail.com`. Resend is tried first if both providers are configured.
- **Gmail SMTP:** set `SMTP_PASS` (Gmail App Password) locally or as a repo secret; workflow defaults host/port/user/recipient. `MAIL_FROM` must be empty or `abhishekamarvalli@gmail.com`; `_send_smtp` falls back to `SMTP_USER`.
- Set secrets via the GitHub UI or `gh secret set <NAME> --repo AbhishekAmarvalli/internship-agent`; never ask the user to paste a secret into chat.
- To verify delivery, read the workflow log for `status: sent_resend` / `sent_smtp`, `detail`, and `notified` — never print credentials or decoded AUTH data.
- See `troubleshooting.md` for SMTP disconnect, Resend 403 domain errors, missing credentials, and outbox fallback.

### 6. GitHub Actions, Pages, and pushing

- Bot runs auto-commit `data/profile.json` and `docs/` with `[skip ci]`; the SQLite DB, hackathon cache, `data/oss_live.json`, `data/paid_projects_cache.json` and `data/paid_projects_state.json` live in `actions/cache` (key prefix `agent-db-`), not git (full inventory snapshots are rebuilt locally). Always `git pull --rebase origin main` before pushing if the bot may have committed.
- Schedule: `0 2,14 * * *` UTC = **7:30 AM / 7:30 PM IST**; also `workflow_dispatch` inputs `dry_run`, `skip_email`.
- Trigger and verify:
  ```powershell
  gh workflow run agent.yml --repo AbhishekAmarvalli/internship-agent --ref main
  gh run list --repo AbhishekAmarvalli/internship-agent --workflow agent.yml --limit 1 --json databaseId,status,conclusion,url
  gh run watch <databaseId> --repo AbhishekAmarvalli/internship-agent --exit-status --interval 10
  gh run view <databaseId> --repo AbhishekAmarvalli/internship-agent --log
  ```
- Pages source is branch `main`, folder `/docs`. Verify `gh api repos/AbhishekAmarvalli/internship-agent/pages/builds/latest --jq '{status,error,updated_at}'` and fetch `docs/matches.json` from the Pages URL.
- Keep temporary diagnostic workflows out of `main`; remove them and delete their runs when done. Never print secret characters/traits in public logs.
- `gh` is authenticated as `AbhishekAmarvalli` with `repo` + `workflow` scopes. Pushing to `main` triggers the test workflow on Python 3.11/3.12/3.13.
- GitHub disables scheduled workflows after 60 days without repo activity; the bot's own commits normally keep it active. Cache eviction only resets notified state.

### 7. Maintenance notes

- Source adapters and taxonomy/gates live under `internship_agent/` (`sources/`, `scoring/`, `profile/`, `notify/`, `oss/`, `hackathons/`, `storage.py`, `taxonomy.py`, `pipeline.py`). Paid OSS discovery lives under `oss/`: `catalog.py` (curated verified programs), `feeds.py` (live sources, per-source caches, local Algora legacy import), `enrich.py` (FX/INR, pay/effort/skill/trust/scam/eligibility labels, dedupe/merge, draft proposals), `rank.py` (collect/merge/freshness/ranking/inventory snapshot), `state.py` (local statuses, auto-close, digest pick selection/notifications). Tests: `tests/test_paid_oss.py` (legacy scoring contract) and `tests/test_paid_projects.py` (new discovery feature). Hackathons have fetchers/cache under `hackathons/feeds.py`, scoring/dedupe under `hackathons/rank.py`; its tests are `tests/test_hackathons.py`.
- `docs/` is generated; do not hand-edit generated dashboard files.
- `data/agent.db` is local state; after cloud runs, local DB may lag the remote cache — run `fetch`/`score` locally if you need fresh local data.
- For a clean-room test of cached LinkedIn behavior, keep `data/profile.json` but remove `data/inbox/linkedin_profile.*` and `data/raw/linkedin.json`; `profile` should report `linkedin.status = "cached"`.
- Optional backends: `requirements-optional.txt` (`pypdf`, `sentence-transformers`, `llama-cpp-python`). TF-IDF is the default fallback and requires nothing.

### 8. Dashboard behavior (`docs/index.html`)

Regenerate with `python -X utf8 -m internship_agent dashboard --offline` (or `run`); never hand-edit `docs/`. The page is a single self-contained file (no CDN) with `internship_agent/dashboard_template.py` as the source template:

- **Calm navigable dashboard** chosen by the user: a sidebar (wraps into a top strip on mobile) switches six views in place — Overview, Internships, Paid open-source, Hackathons, Career pages, How it works. Newsreader headings + Inter interface, warm neutral surfaces, single vermilion accent, quiet chrome, sentence case, no emoji/gradients/glows. `.sidebar` needs `min-width: 0` so the mobile nav wraps instead of widening the grid. **Dark is default**; the header toggle switches light and persists in `localStorage` under `ia-theme` (inline head script avoids flash). Fonts are self-hosted in `internship_agent/assets/fonts/` (with OFL licenses) and embedded as base64 WOFF2 data URIs by `dashboard._embedded_font_css()` at build time — never add a font CDN.
- One search box covering internships, paid OSS **and** hackathons (`/` focuses, `Esc` clears; searching from Overview jumps to Internships, from Hackathons stays in Hackathons); filters with live counts (matches include **2nd year eligible** plus Remote / Official boards / Reputed / Paid stated / Saved; hackathons include Near you / Online / In person / Hybrid / Free / Paid / Fee not stated / Saved), sort menus (matches: best/newest/company; OSS: best fit/closing soonest/highest pay; hackathons: best fit/closing soonest/starting soonest).
- Hackathon cards show source-stated **Where**, **Fee** and **When** lines, mode/cost/timing tags, an expandable breakdown (6 bars: skill fit, relevance, access, cost, timing, beginner), eligibility/near-me notes, caveats and source links. The summary line states the slice (e.g. “Showing 79 of 79 shown (best fit + all near you) · 138 eligible upcoming”), and How it works shows the live hackathon weights plus the fee/near-me label legend. With `home_city`/`home_region` empty, offline/hybrid events in India count as near you with the country-level caveat.
- Year-gate transparency: Overview stats + Internships gate summary show the configured year and how many roles were filtered; cards show **"2nd year eligible"** (only when explicitly stated) or **"Year not stated — verify"**; How it works explains year/degree gates and label-only experience/CGPA caveats.
- State (view, query, filters, sorts) mirrors into the URL hash (`#v=internships&q=...&f=remote`, or `#v=hackathons&hf=near&hs=deadline`) via `history.replaceState`; Save buttons shortlist items in `localStorage` under `ia-saved` with a Saved filter shared across the lists.
- Score tiles toggle their breakdown bars; How it works renders the live weights from `settings.weights` (plus hackathon weights) and the pay-label legend. OSS cards keep one quiet facts line and move payout wording/caveats into the details panel.
- **Full paid-project inventory in the Paid open-source view:** below top picks, a paginated table (`inventory_page_size`, default 30; static `#inv-search` etc. so typing keeps focus) with source/category/reward/freshness/competition/local-status filters and sorts (fit, expected-reward heuristic, sticker reward, freshness, deadline, crowding). `Export JSON` / `Export CSV` (`#inv-export-json` / `#inv-export-csv`) download embedded rows with browser-local statuses; `#inv-fx-note` states the offline FX rate/date. Status selects (`data-paid-status`) persist in `localStorage` key `ia-paid-status`; `Draft proposal` opens `#draft-modal` with `#draft-text` from JS `proposalDraft` (mirrors Python `build_proposal_draft`; copy only, never posts). `renderInventory` renders the table; source state auto-closed rows show as Lost/Closed unless already Won/Paid. Full local snapshot lives in gitignored `data/paid_projects_inventory.json`, not committed.
- Editable test anchors in `tests/test_paid_oss.py` must survive template rewrites: the string `Paid open-source opportunities`, `id="oss-matches"`, `renderOssCard`, and `docs/matches.js` starting with `window.AGENT_DATA = `. `tests/test_paid_projects.py` adds inventory hooks (`renderInventory`, `proposalDraft`, `ia-paid-status`, `#inv-search`, `#inv-source`, `#inv-category`, `#inv-reward`, `#inv-fresh`, `#inv-comp`, `#inv-status`, `#inv-page-size`, `#inv-prev`, `#inv-next`, `#inv-pages`, `#inv-body`, `#inv-export-json`, `#inv-export-csv`, `#inv-fx-note`, `#draft-modal`, `#draft-text`, `#draft-close`, `linked PR`, `Auto-closed from source`, `Original reward`). `tests/test_dashboard.py` also asserts embedded fonts / no font CDN / dark default tokens, `Hackathons`, `data-view-panel="hackathons"`, and `renderHackCard`.
- After editing the template: extract the inline `<script>` and run `node --check`, regenerate `docs/` (now ≈ 2.0 MB `matches.js` with the embedded inventory; keep below a few MB by tuning `max_inventory_items` if needed), then `python -X utf8 -m unittest discover -s tests -t .` (219 tests).

## Known live deployment (verify with `status` / Actions before relying on it)

- Repo is **public**; Actions runs twice daily and commits `data/profile.json` + `docs/`.
- First real digest was delivered via **Resend** (`sent_resend`) after Gmail SMTP was disconnected from the GitHub runner. An old `SMTP_PASS` secret may still exist; Resend takes precedence.
- LinkedIn export has not been added yet at last check; `data/profile.json` currently reports LinkedIn `missing`.
- Current snapshot (25 Dec 2026 live dry run with year/degree gates + calm sidebar dashboard): 65/65 sources reachable, 718 active jobs, **3 passed all hard gates, 2 shown** (both year-unstated via Astra): Konovo — Quality Assurance Intern 55.5 (crosses digest threshold 45) and JLL — Intern - Tech & AI Automation 40.0. Labelbox — Cyber Security Intern 23.2 is below the dashboard threshold. Gates: year 200, degree 148, tech_role 132, graduate_only 49, location-blocked abroad 186. Digest preview written to outbox, nothing emailed or marked notified. Always re-check live counts.
- Hackathons snapshot (25 Dec 2026): 165 active listings → **138 eligible**, **79 shown** on the dashboard (60 best-fit + all eligible near-you events beyond the cap): 33 near you, 46 online, 31 in person, 2 hybrid, 22 free, 2 paid, 55 fee not stated. All eligible: 33 near, 66 online, 70 in person, 2 hybrid, 22 free, 2 paid, 114 fee not stated. Sources: Devpost 52, Devfolio 24, MLH 66, Unstop 20, DoraHacks 3. `hacksprint-3` parses as Hybrid · Near you (Coimbatore, Tamil Nadu, India) · Free from its Devfolio detail page.
- Paid-project inventory snapshot (27 Dec 2026 live refresh): **436 open projects** (427 eligible at `min_score = 35`; 24 personal cards) - Bugcrowd 293, Immunefi 88, Cantina 35, curated 12, Opire 5, Superteam 3; Code4rena 0 and Sherlock 0 (their public feeds only returned completed/finished items), Algora legacy `empty` (no local files). All 8 sources configured; `live_feeds`: 7 `ok` + `algora_legacy` `empty`. Top 24 cards: curated 9, Bugcrowd 6, Cantina 4, Opire 3, Superteam 1, Immunefi 1; security bounties still 11 of 24 but unknown-competition cards dropped from 10 Bugcrowd to 6 after the 8-competitor floor. Internal Bugcrowd `Test-PE-*` filtered; duplicate titles/VDP labels fixed; 27 max-cash points ranges caveated. Inventory is still security-heavy (~95%) because of source mix. Dashboard embeds all 436 (under the 500 cap) with 30 rows/page; `docs/matches.js` ≈ 2.0 MB, `docs/index.html` ≈ 386 KB. Re-check live counts before quoting; counts change every run.
- Current preferences: `allow_jobs_outside_india = true`, `allow_onsite_outside_india = false`, `remote_boost = 5`, `remote_restricted_penalty = 20`, `onsite_abroad_penalty = 25`, `min_match_score = 40`, `notify_min_score = 45`.
