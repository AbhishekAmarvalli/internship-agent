# Troubleshooting reference

Always protect secrets: never print `.env` values or GitHub secret values; `gh secret list` (names only) is safe.

| Symptom | Cause / fix |
|---|---|
| `No profile yet` | Run `python -X utf8 -m internship_agent profile` first |
| `SMTP error: (535, ...)` | Use a Gmail **App Password** (16 chars, no spaces), not the Google password; 2-Step Verification must be on; confirm the App Password was created while signed in as `abhishekamarvalli@gmail.com` |
| `SMTP error: Connection unexpectedly closed` | Gmail disconnected during SMTP AUTH from the runner (both 587 and 465). Test locally with `.env` + `test-email`; if it works only locally, GitHub is blocking the runner → use `RESEND_API_KEY` |
| Resend `403 ... domain is not verified` | Without a custom domain, leave `MAIL_FROM` empty or set `onboarding@resend.dev`; send only to the Resend account's own email address |
| `No email credentials yet` | Digest is in `data/outbox/digest_latest.html`; set `RESEND_API_KEY` (or SMTP vars) in `.env` or Actions secrets. Pending matches remain unnotified |
| Email not sent / `outbox_only` | Read run log for `WARNING ... Email not sent: ...` and JSON `digest.detail`. Nothing was marked notified, so it will send next run after fixing credentials |
| Digest includes already-known items? | First digest after outbox→real mail (or after cache eviction/reset) sends every pending match above threshold once. Subsequently only new matches are sent |
| `GitHub fetch failed` / rate-limited | Transient errors retry up to 4 times; set optional `GITHUB_TOKEN` (public read is enough) |
| Some `failed_sources` | Normal on flaky boards; failed sources' old jobs stay up to 7 days; re-run `fetch` |
| No new matches in digest | Check `docs/matches.json` / `status`; thresholds `min_match_score = 40`, `notify_min_score = 45`; remote roles abroad already allowed. Do not loosen gates silently; propose a config change |
| LinkedIn public URL HTTP 999 | Expected — LinkedIn blocks public scraping. Put an export in `data/inbox/` and run `profile`. In CI, cached LinkedIn fields are reused from `profile.json` (`status = "cached"`) |
| LinkedIn data disappeared in cloud run | Check `data/profile.json` `sources.linkedin.status`; ensure the committed `profile.json` had LinkedIn data. Builder preserves `cached` when inbox/raw cache absent. Add raw export locally, run `profile`, commit profile |
| GitHub Pages 404 | Settings → Pages → Deploy from branch `main` / folder `/docs`; wait a minute after the first run commits `docs/`. Check pages build API and fetch `docs/matches.json` |
| GitHub schedule stopped | Repo inactive for 60 days → GitHub disables scheduled workflows; press **Run workflow** once or push a commit |
| Actions cache misses | Cache entries unused 7 days are evicted; a miss only refetches from scratch and resets notified state. Do not commit `data/agent.db*` as a workaround |
| `Unicode` / `cp1252` error on Windows | Always use `python -X utf8 -m internship_agent ...` |
| Oracle VM `tomllib` missing / Python too old | Use Ubuntu 24.04 (Python 3.12); Python 3.10 lacks `tomllib` |
| Oracle VM cannot send via port 25 | Port 25 blocked; use `SMTP_PORT=587` + `SMTP_SECURITY=starttls` or Resend |
| `gh run list --json ... --jq` fails on Windows PowerShell | Quote the jq expression or omit `--jq` and parse JSON via `ConvertFrom-Json` |
| `gh` API broken pipe on push/workflow run | Transient network issue; retry the command (the push may have succeeded — check `git status` / `git ls-remote`) |
| Run fails at commit step due to non-fast-forward | Bot committed meanwhile: `git pull --rebase origin main`, then push. Workflow itself tries `pull --rebase --autostash` |
| No paid projects / old paid data | Run `python -X utf8 -m internship_agent oss --refresh` (or online `oss`/`dashboard`). Offline mode only uses `data/paid_projects_cache.json`, optional legacy import `data/algora/*`, and the curated catalog; each failed live source falls back to its own cache and records `error`/`cached` in `live_feeds` |
| A paid source returns `status: ok, count: 0` | Expected for Code4rena/Sherlock when their public APIs expose only completed/finished rounds; pros/cons/limitations are documented in `README.md`. Do not fake open listings. If every source fails, check network/endpoint changes; don't bypass parsers |
| `live_feeds.algora_legacy` `empty` | No local import files in `data/algora/`. Algora live is intentionally skipped (pivoted in 2026 to recruiting); put downloaded/exported records in `data/algora/*.json|csv` per `data/algora/README.md`. Imported items are labelled legacy/unverified, never live |
| Paid inventory missing / dashboard table truncated | Full snapshot is local-only gitignored `data/paid_projects_inventory.json`; dashboard embeds up to `max_inventory_items` (default 500) rows and exports only embedded rows. The complete local snapshot is never committed. Increase the cap if needed while watching `docs/matches.js` size |
| Dashboard statuses not in CLI / other browser | Expected: browser statuses live only in `localStorage` key `ia-paid-status`; CLI statuses live in gitignored `data/paid_projects_state.json`. They do not sync — use `Export JSON`/`Export CSV` for a portable copy or `oss --set-status ITEM_ID STATUS` for CLI |
| Digest repeats paid picks / sends none | Paid picks are selected from `items` + `inventory`, max `digest_items` (3) **new** picks, capped to first-seen and not already notified/ignored/won/lost. `notified_at` is written only after an actual send (`sent_smtp`/`sent_resend`), not dry-run/outbox/disabled. A failed send leaves picks pending; check `data/paid_projects_state.json` |
| Item closed in CLI but still shown | CLI auto-close only trusts sources that refreshed successfully (`status: ok`; `empty` is authoritative for `algora_legacy`) and never closes items from failed/offline sources. Relisted items reopen with history; dashboard shows `Auto-closed from source` unless marked Won/Paid |
| Paid project shows unexpected USD/INR | FX is an offline estimate: static fiat table + stablecoins ≈ $1 + configurable `usd_inr_rate` / `fx_rate_date` (default `88.0` / `2026-12-25`); unknown tokens show only original currency. It is not live FX or tax advice; update `[paid_oss]` settings if the user requests |

## Safe diagnostic sequence

1. `git status --short` and `git log --oneline -4` — see uncommitted changes / recent bot commits.
2. `python -X utf8 -m internship_agent status` — local config/DB/email booleans.
3. `python -X utf8 -m unittest discover -s tests -t .` — confirm code/tests.
4. If workflow failed: `gh run view <id> --repo AbhishekAmarvalli/internship-agent --log` (filter readable lines; never print secrets).
5. If email failed: check workflow env includes `RESEND_API_KEY: ***` (masked) and log line `status`/`detail`; if `Connection unexpectedly closed`, switch to Resend.
6. If dashboard stale: compare Pages build status with latest commit; `score`/`dashboard` rebuilds locally; workflow commits `docs/`.
7. If DB state seems off: local `data/agent.db` does not receive cloud cache updates; run `fetch` locally or inspect live `docs/matches.json` stats.

## Emergency guardrails

- If a temporary diagnostic workflow was added to the public repo, remove the file, commit/push, and delete its runs (`gh run delete <id>`). Never add debug logging that prints secrets or decodable AUTH blobs.
- If a secret is accidentally exposed, tell the user to revoke/rotate it immediately at the provider (Resend, Google App Passwords) and update the GitHub secret. Do not attempt to scrub public git history alone.
- Never disable scam/fee gates or bypass LinkedIn authentication to make matches appear.
