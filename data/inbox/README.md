# Drop your LinkedIn profile export here

The agent reads **any** of these files from this folder (newest wins):

| File | How to get it |
|---|---|
| `linkedin_profile.pdf` | LinkedIn → **Me** → **View profile** → **More** → **Save to PDF** |
| `linkedin_profile.txt` | Open your LinkedIn profile, press `Ctrl+A` → `Ctrl+C`, paste into a text file |
| `linkedin_profile.md` | Same as above, Markdown is fine |
| `linkedin_profile.json` | Optional structured export (`{name, headline, skills, experience, education, ...}`) |

Any filename containing `linkedin` and ending in `.pdf`, `.txt`, `.md` or `.json` is picked up.

- PDF parsing uses `pypdf` if installed (`pip install -r requirements-optional.txt`); otherwise a
  built-in best-effort extractor is used. Plain `.txt` is the most reliable.
- The public LinkedIn URL is also tried as a fallback, but LinkedIn usually blocks it (HTTP 999).
  That is expected and never breaks a run.
- This folder is git-ignored, so your raw export is never committed.

After adding a file run:

```bash
python -m internship_agent profile
```
