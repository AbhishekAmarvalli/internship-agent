---
name: Internship Agent
description: Operate this repository's zero-cost AI internship matcher. Use when asked to find/rank internships, refresh GitHub or LinkedIn profile data, fetch or score jobs, preview/send the email digest, update the dashboard, change remote/location/pay/company policy, or troubleshoot GitHub Actions, Pages, Resend, Gmail SMTP, and the internship_agent code.
---

# Internship Agent

This project ships its canonical OpenCode skill at the repository root:
**[`../../../SKILL.md`](../../../SKILL.md)**. Read it before acting; the guardrails there are mandatory.

Run commands from the repository root (the directory containing `config.toml` and `internship_agent/`). On Windows prefix Python with `-X utf8`:

```powershell
python -X utf8 -m internship_agent status
python -X utf8 -m internship_agent run --dry-run
python -X utf8 -m internship_agent run --no-fetch --dry-run
python -X utf8 -m internship_agent hackathons --near --limit 5
python -X utf8 -m unittest discover -s tests -t .
```

Quick guardrails:

- Never print, commit, or paste `.env` / GitHub secret values. Never commit `data/agent.db*`, raw `data/inbox/` exports, outbox previews, or logs.
- Do not send a real email unless the user asks or the scheduled workflow is already configured; use `--dry-run` first.
- Listings are heuristic, not guaranteed genuine; surface caveats and never pay fees.
- Hackathons: show fee/mode/location only as the source states them (Free/Paid only when explicit, else “Fee not stated — verify”), and keep “near you” at India country level unless a home city/region is saved. See `../../../SKILL.md` §3c.
- Keep remote-only outside India (`allow_onsite_outside_india = false`) unless asked to change it.
- Keep the 2nd-year / graduating-2029 year gate and CS/IT degree gate strict (`[eligibility]`): mismatches filtered, unstated years marked "Year not stated — verify", never imply a guaranteed hire.
- Bot commits update `data/profile.json` and `docs/`; `git pull --rebase origin main` before pushing.

Supporting references (relative to this skill directory):

- [`references/operations.md`](references/operations.md) — commands, pipeline, files, git/Actions playbook
- [`references/configuration.md`](references/configuration.md) — config keys, scoring, gates, sources
- [`references/troubleshooting.md`](references/troubleshooting.md) — common failures and fixes

Live endpoints: [repo](https://github.com/AbhishekAmarvalli/internship-agent) · [dashboard](https://abhishekamarvalli.github.io/internship-agent/)
