# Operations reference

Run all commands from the repository root. On Windows PowerShell use `python -X utf8 -m ...` to avoid cp1252 issues. Requires Python 3.11+; core uses stdlib only.

## Command map

| Command | Purpose |
|---|---|
| `python -X utf8 -m internship_agent run` | Full pipeline: profile → fetch → score → email digest → dashboard |
| `run --dry-run` | Full pipeline, writes digest preview only; sends nothing, marks nothing notified |
| `run --no-email` | Full pipeline without the digest |
| `run --no-fetch` | Re-score cached jobs (use after changing thresholds/preferences) |
| `run --no-profile-refresh` | Reuse cached `data/profile.json` |
| `run --no-linkedin-refresh` / `run --no-public-scrape` | Skip LinkedIn inbox/URL steps |
| `run --offline` | No network: cached profile + cached jobs |
| `profile [--offline --no-github --no-linkedin --no-public-scrape]` | Build/refresh `data/profile.json` |
| `fetch` | Fetch all enabled sources into SQLite; no scoring |
| `score` | Re-score cached active jobs and rebuild dashboard (OSS offline from cache/curated) |
| `oss [--offline] [--kind KIND] [--live] [--limit N] [--json]` | Rank paid open-source opportunities (curated + live Opire) by skills/learning/money/speed/access |
| `hackathons [--offline] [--near] [--mode MODE] [--cost COST] [--limit N] [--json]` | Rank upcoming hackathons from Devpost, Devfolio, MLH, Unstop and DoraHacks; labels mode, fee and near-me |
| `digest [--dry-run] [--limit N]` | Send/render digest for unnotified eligible matches; includes top paid-OSS picks (not hackathons) |
| `dashboard [--offline]` | Rebuild `docs/index.html`, `docs/matches.json`, `docs/matches.js`; refresh paid OSS, reuse cached hackathon results or rebuild them offline |
| `web [--host --port]` | Serve `docs/` locally (default `127.0.0.1:8765`) |
| `test-email` | Send a real test email (only when the user asks) |
| `status` | Profile, DB, email-configured booleans, thresholds, source status, paid OSS, hackathon summary |

Global flags: `--config PATH`, `-v/--verbose`, `--version`.

## Pipeline and data flow

```
GitHub public API (profile + repos)  ─┐
LinkedIn export in data/inbox/       ├─► data/profile.json
LinkedIn public URL (usually HTTP 999)┘          │
                                                  ▼
65 free sources (Greenhouse 36, Ashby 19, Lever 1, Amazon 1, 7 remote feeds, Astra)
        │
        ▼
SQLite data/agent.db ──► verify → hard gates → score → dedupe
        │                        │
        │                        ├─► digest email (Resend or SMTP) / outbox preview
        │                        └─► static dashboard docs/
        ▼
data/outbox/digest_<ts>.{html,txt} + digest_latest.{html,txt}
```

- `fetch` inserts/updates jobs, filters non-internship titles at ingestion, and deactivates jobs missing from sources that answered successfully. Jobs from failed sources remain active up to 7 days.
- `score` evaluates active jobs, applies eligibility gates, computes scores, dedupes (company + normalized title), and rebuilds the dashboard.
- `digest` sends only **new, eligible** matches at or above `notify_min_score`, max `max_digest_items` (20), and marks only actually-sent items (plus their cross-source duplicates) as notified. Failed/outbox-only runs mark nothing notified.
- `--dry-run` (run/digest) does not send and marks nothing. Previews are written to `data/outbox/`.
- `run`/`score`/`dashboard` also build paid-OSS rankings (`internship_agent/oss/`): curated verified catalog + live Opire bounties (or cached/offline). Results go to `data/oss_matches.json` (git-ignored), `docs/matches.json` → `paid_oss` (sliced to `max_dashboard_items`), the dashboard section, and the digest's top picks. `run --offline`/`oss --offline` make no network calls; live feed failures fall back to cache or curated-only. Catalog facts verified 2026-12-25 — re-check deadlines/pay before quoting.
- Hackathons (`internship_agent/hackathons/`): `run`/`dashboard`/`hackathons` fetch Devpost, Devfolio, MLH, Unstop and DoraHacks public listings (or reuse cache offline), rank them 0–100 and write `data/hackathons_matches.json` (git-ignored) + `docs/matches.json` → `hackathons` (and the dashboard Hackathons view). Payload is capped at `max_dashboard_items` best-fit cards plus all eligible near-you events. Fee is `unknown` unless the listing explicitly states Free/Paid; mode is online/in person/hybrid/unknown; near-you is offline/hybrid in `home_country` (India default), narrowed only when `home_city`/`home_region` are saved. Hackathons are not included in the email digest.

## Important files and folders

| Path | Committed? | Notes |
|---|---|---|
| `internship_agent/` | yes | Core package (CLI, pipeline, storage, taxonomy, sources, scoring, profile, notify, dashboard) |
| `tests/` | yes | 100+ stdlib `unittest` tests, HTTP mocked, no network needed |
| `config.toml` | yes | User preferences, thresholds, source lists, embeddings/LLM/notify/web config |
| `config.toml` / env | yes / no | `.env` is git-ignored; `.env.example` is the template |
| `data/profile.json` | yes (public) | Built profile; includes LinkedIn fields when available; safe to commit |
| `data/inbox/` | only `README.md` | Raw LinkedIn exports are git-ignored |
| `data/agent.db*` | no | SQLite runtime state; cached by GitHub Actions, not committed |
| `data/oss_live.json`, `data/oss_matches.json` | no | Paid-OSS live feed cache and ranked results; git-ignored |
| `data/hackathons_cache.json`, `data/hackathons_matches.json` | no | Hackathon per-source cache and ranked results; git-ignored |
| `data/outbox/`, `data/raw/` | no | Previews and raw cache; git-ignored |
| `docs/` | yes (public) | Static dashboard generated by `dashboard`/`score`/`run`; GitHub Pages source `/docs` |
| `.github/workflows/agent.yml` | yes | Twice-daily run + manual dispatch; caches DB; commits profile + docs |
| `.github/workflows/tests.yml` | yes | Tests on Python 3.11, 3.12, 3.13 |
| `deploy/` | yes | Oracle Always Free setup script, systemd units, crontab example, Dockerfile |
| `.opencode/skills/internship-agent/` | yes | Project-local OpenCode skill + references |
| `SKILL.md` | yes | Canonical OpenCode skill used by root-level skill installs |

## Standard verification workflow

Before reporting a code change done:

```powershell
python -X utf8 -m unittest discover -s tests -t .
python -X utf8 -m compileall -q internship_agent tests
```

Optional YAML check if a local YAML parser exists (not required at runtime):

```powershell
python -X utf8 -c "import yaml; yaml.safe_load(open('.github/workflows/agent.yml', encoding='utf-8')); print('YAML_OK')"
```

Then run a practical check:

```powershell
python -X utf8 -m internship_agent status
python -X utf8 -m internship_agent run --dry-run
```

Inspect `docs/matches.json` `stats` and `matches`, plus `data/outbox/digest_latest.txt`. Do not send real email during verification unless asked.

## Git and GitHub Actions playbook

The repo is public and automated runs may push bot commits (`chore: update internship matches [skip ci]`) that change `data/profile.json` and `docs/`.

```powershell
# 1. Sync first
git pull --rebase origin main

# 2. Stage only intended files (never use broad adds that could pick up ignored data after changing .gitignore)
git add path/to/changed/files
git commit -m "type: concise message"

# 3. Rebase/push (bot may have committed meanwhile)
git pull --rebase origin main
git push origin main
```

Manual workflow run and verification:

```powershell
gh workflow run agent.yml --repo AbhishekAmarvalli/internship-agent --ref main
gh run list --repo AbhishekAmarvalli/internship-agent --workflow agent.yml --limit 1 --json databaseId,status,conclusion,url
gh run watch <databaseId> --repo AbhishekAmarvalli/internship-agent --exit-status --interval 10
gh run view <databaseId> --repo AbhishekAmarvalli/internship-agent --log
```

Workflow details:

- Schedule: `0 2,14 * * *` UTC = 7:30 AM / 7:30 PM IST (GitHub cron can be delayed).
- Dispatch inputs: `dry_run` and `skip_email` booleans.
- Steps: checkout → Python 3.12 → restore `data/agent.db` cache (`agent-db-<run_id>-<attempt>`, restore prefix `agent-db-`) → unit tests → agent run with repository secrets → save DB cache → commit `data/profile.json` + `docs/` with `[skip ci]`.
- Secrets: `RESEND_API_KEY` (preferred), `SMTP_PASS` (Gmail App Password fallback), optional overrides `MAIL_TO`, `MAIL_FROM`, `SMTP_HOST`, `SMTP_PORT`, `SMTP_SECURITY`, `SMTP_USER`, and automatic `GITHUB_TOKEN`. Only names may be listed: `gh secret list --repo AbhishekAmarvalli/internship-agent`.
- Pages: branch `main`, folder `/docs`, URL https://abhishekamarvalli.github.io/internship-agent/. Check pages build: `gh api repos/AbhishekAmarvalli/internship-agent/pages/builds/latest`.
- Cache eviction/reset only causes refetch and notified-state reset. Never commit `data/agent.db*` to keep public history small.
- No scheduled run after 60 days of repo inactivity; a manual workflow run or push re-enables it.
- Do not leave temporary diagnostic workflows on `main`; if one is needed, delete the workflow file and its runs afterward. Never print secret values, even character-class traits, in public logs.

## Deployment notes

- **Primary:** GitHub Actions + GitHub Pages. **Optional fallback:** Oracle Cloud Always Free VM (`deploy/oracle-cloud-setup.sh`, `deploy/systemd/internship-agent.{service,timer}`, `deploy/crontab.example`, `deploy/Dockerfile`). Fill `/opt/internship-agent/.env` on the VM; use Python 3.12 (Ubuntu 24.04).
- Oracle idle instances may be reclaimed; keep a copy of `data/agent.db` or rely on GitHub Actions.
- `python -X utf8 -m internship_agent web` serves the dashboard locally at `http://127.0.0.1:8765`.
- If running a long-lived `web` server in background, verify port 8765 and stop it when done.
