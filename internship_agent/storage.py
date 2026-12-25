"""SQLite persistence for jobs, matches and run history."""
from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from typing import Any, Iterable

from .models import Job, Match
from .textutil import utc_now_iso

SCHEMA = """
CREATE TABLE IF NOT EXISTS jobs (
  uid TEXT PRIMARY KEY,
  source TEXT NOT NULL,
  source_tier TEXT NOT NULL,
  company TEXT NOT NULL,
  title TEXT NOT NULL,
  location TEXT DEFAULT '',
  remote INTEGER DEFAULT 0,
  url TEXT DEFAULT '',
  apply_url TEXT DEFAULT '',
  description TEXT DEFAULT '',
  tags TEXT DEFAULT '[]',
  salary TEXT DEFAULT '',
  posted_at TEXT,
  first_seen TEXT NOT NULL,
  last_seen TEXT NOT NULL,
  active INTEGER DEFAULT 1
);
CREATE INDEX IF NOT EXISTS idx_jobs_active ON jobs(active);

CREATE TABLE IF NOT EXISTS matches (
  job_uid TEXT PRIMARY KEY,
  score REAL DEFAULT 0,
  eligible INTEGER DEFAULT 0,
  reject_reason TEXT DEFAULT '',
  breakdown TEXT DEFAULT '{}',
  reasons TEXT DEFAULT '[]',
  gaps TEXT DEFAULT '[]',
  pay_status TEXT DEFAULT 'unknown',
  notified_at TEXT,
  updated_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_matches_score ON matches(score DESC);

CREATE TABLE IF NOT EXISTS runs (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  started_at TEXT NOT NULL,
  finished_at TEXT,
  status TEXT DEFAULT 'running',
  summary TEXT DEFAULT '{}'
);
"""

TIER_RANK = {"official": 3, "curated": 2, "aggregator": 1}
DESC_LIMIT = 6000


def _truncate_desc(text: str) -> str:
    text = text or ""
    return text if len(text) <= DESC_LIMIT else text[: DESC_LIMIT - 1] + "…"


class Store:
    def __init__(self, db_path: str | Path) -> None:
        self.path = Path(db_path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(str(self.path), timeout=30)
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA journal_mode=DELETE")
        self.conn.execute("PRAGMA synchronous=NORMAL")
        self.conn.executescript(SCHEMA)
        self.conn.commit()

    def close(self) -> None:
        try:
            self.conn.commit()
            self.conn.close()
        except sqlite3.Error:
            pass

    # ------------------------------------------------------------------ jobs
    def upsert_jobs(self, jobs: Iterable[Job], now_iso: str | None = None) -> dict[str, int]:
        now_iso = now_iso or utc_now_iso()
        existing = {
            row["uid"]: row
            for row in self.conn.execute(
                "SELECT uid, source_tier, description, tags, salary FROM jobs"
            )
        }
        inserted = updated = 0
        for job in jobs:
            job.first_seen = job.first_seen or now_iso
            job.last_seen = now_iso
            row = existing.get(job.uid)
            if row is None:
                self.conn.execute(
                    """INSERT INTO jobs (uid, source, source_tier, company, title, location,
                       remote, url, apply_url, description, tags, salary, posted_at,
                       first_seen, last_seen, active)
                       VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,1)""",
                    (
                        job.uid, job.source, job.source_tier,
                        job.company[:200], job.title[:300], job.location[:200],
                        1 if job.remote else 0, job.url[:1000], (job.apply_url or job.url)[:1000],
                        _truncate_desc(job.description), json.dumps(job.tags[:30]),
                        job.salary[:200], job.posted_at, job.first_seen, job.last_seen,
                    ),
                )
                inserted += 1
            else:
                old_rank = TIER_RANK.get(row["source_tier"], 0)
                new_rank = TIER_RANK.get(job.source_tier, 0)
                if new_rank >= old_rank:
                    # Same or better source: refresh listing metadata (remote flag,
                    # location, salary, description, ...) while keeping first_seen.
                    desc = job.description or row["description"] or ""
                    tags = job.tags[:30] if job.tags else None
                    if tags is None:
                        try:
                            tags = json.loads(row["tags"] or "[]")
                        except json.JSONDecodeError:
                            tags = []
                    salary = job.salary or row["salary"] or ""
                    self.conn.execute(
                        """UPDATE jobs SET source=?, source_tier=?, company=?, title=?,
                           location=?, remote=?, url=?, apply_url=?, description=?, tags=?,
                           salary=?, posted_at=COALESCE(?, posted_at), last_seen=?, active=1
                           WHERE uid=?""",
                        (
                            job.source, job.source_tier, job.company[:200], job.title[:300],
                            job.location[:200], 1 if job.remote else 0, job.url[:1000],
                            (job.apply_url or job.url)[:1000], _truncate_desc(desc),
                            json.dumps(tags), salary[:200], job.posted_at,
                            job.last_seen, job.uid,
                        ),
                    )
                else:
                    # A less trustworthy source also lists this role: only touch
                    # last_seen, and fill in missing description/salary.
                    self.conn.execute(
                        """UPDATE jobs SET last_seen=?, active=1,
                           description=CASE WHEN description='' THEN ? ELSE description END,
                           salary=CASE WHEN salary='' THEN ? ELSE salary END
                           WHERE uid=?""",
                        (job.last_seen, _truncate_desc(job.description), job.salary[:200], job.uid),
                    )
                updated += 1
        self.conn.commit()
        return {"inserted": inserted, "updated": updated}

    def deactivate_missing(self, seen_before_iso: str) -> int:
        cur = self.conn.execute(
            "UPDATE jobs SET active=0 WHERE active=1 AND last_seen < ?",
            (seen_before_iso,),
        )
        self.conn.commit()
        return cur.rowcount or 0

    def deactivate_missing_for_sources(self, seen_before_iso: str, sources: Iterable[str]) -> int:
        """Deactivate jobs from sources that were fetched successfully this run
        but no longer list the job (closed or changed)."""
        total = 0
        for source in set(sources):
            cur = self.conn.execute(
                "UPDATE jobs SET active=0 WHERE active=1 AND source=? AND last_seen < ?",
                (source, seen_before_iso),
            )
            total += cur.rowcount or 0
        self.conn.commit()
        return total

    def get_jobs(self, active_only: bool = True) -> list[Job]:
        sql = "SELECT * FROM jobs"
        if active_only:
            sql += " WHERE active=1"
        sql += " ORDER BY last_seen DESC"
        out: list[Job] = []
        for r in self.conn.execute(sql):
            try:
                tags = json.loads(r["tags"] or "[]")
            except json.JSONDecodeError:
                tags = []
            out.append(
                Job(
                    uid=r["uid"], source=r["source"], source_tier=r["source_tier"],
                    company=r["company"], title=r["title"], location=r["location"] or "",
                    remote=bool(r["remote"]), url=r["url"] or "",
                    apply_url=r["apply_url"] or r["url"] or "",
                    description=r["description"] or "", tags=tags if isinstance(tags, list) else [],
                    salary=r["salary"] or "", posted_at=r["posted_at"],
                    first_seen=r["first_seen"], last_seen=r["last_seen"],
                    active=bool(r["active"]),
                )
            )
        return out

    def get_job(self, uid: str) -> Job | None:
        r = self.conn.execute("SELECT * FROM jobs WHERE uid=?", (uid,)).fetchone()
        if not r:
            return None
        try:
            tags = json.loads(r["tags"] or "[]")
        except json.JSONDecodeError:
            tags = []
        return Job(
            uid=r["uid"], source=r["source"], source_tier=r["source_tier"],
            company=r["company"], title=r["title"], location=r["location"] or "",
            remote=bool(r["remote"]), url=r["url"] or "",
            apply_url=r["apply_url"] or r["url"] or "", description=r["description"] or "",
            tags=tags if isinstance(tags, list) else [], salary=r["salary"] or "",
            posted_at=r["posted_at"], first_seen=r["first_seen"], last_seen=r["last_seen"],
            active=bool(r["active"]),
        )

    # --------------------------------------------------------------- matches
    def save_matches(self, matches: Iterable[Match], now_iso: str | None = None) -> int:
        now_iso = now_iso or utc_now_iso()
        rows = []
        for m in matches:
            rows.append(
                (
                    m.job_uid, float(m.score), 1 if m.eligible else 0,
                    (m.reject_reason or "")[:300], json.dumps(m.breakdown),
                    json.dumps(m.reasons), json.dumps(m.gaps), m.pay_status, now_iso,
                )
            )
        self.conn.executemany(
            """INSERT INTO matches (job_uid, score, eligible, reject_reason, breakdown,
               reasons, gaps, pay_status, updated_at)
               VALUES (?,?,?,?,?,?,?,?,?)
               ON CONFLICT(job_uid) DO UPDATE SET
                 score=excluded.score, eligible=excluded.eligible,
                 reject_reason=excluded.reject_reason, breakdown=excluded.breakdown,
                 reasons=excluded.reasons, gaps=excluded.gaps,
                 pay_status=excluded.pay_status, updated_at=excluded.updated_at""",
            rows,
        )
        self.conn.commit()
        return len(rows)

    def get_matches(
        self,
        *,
        min_score: float = 0.0,
        eligible_only: bool = True,
        unnotified_only: bool = False,
        limit: int | None = None,
        active_only: bool = True,
    ) -> list[dict[str, Any]]:
        sql = """
            SELECT m.*, j.source, j.source_tier, j.company, j.title, j.location,
                   j.remote, j.url, j.apply_url, j.salary, j.posted_at, j.first_seen,
                   j.last_seen, j.tags, j.description
            FROM matches m JOIN jobs j ON j.uid = m.job_uid
            WHERE m.score >= ?
        """
        params: list[Any] = [float(min_score)]
        if eligible_only:
            sql += " AND m.eligible = 1"
        if unnotified_only:
            sql += " AND m.notified_at IS NULL"
        if active_only:
            sql += " AND j.active = 1"
        sql += " ORDER BY m.score DESC, j.first_seen DESC"
        if limit:
            sql += " LIMIT ?"
            params.append(int(limit))
        out: list[dict[str, Any]] = []
        for r in self.conn.execute(sql, params):
            item = dict(r)
            for key in ("breakdown", "reasons", "gaps", "tags"):
                try:
                    item[key] = json.loads(item.get(key) or ("{}" if key == "breakdown" else "[]"))
                except json.JSONDecodeError:
                    item[key] = {} if key == "breakdown" else []
            item["remote"] = bool(item.get("remote"))
            item["eligible"] = bool(item.get("eligible"))
            out.append(item)
        return out

    def mark_notified(self, uids: Iterable[str], now_iso: str | None = None) -> int:
        now_iso = now_iso or utc_now_iso()
        ids = [(now_iso, u) for u in uids]
        self.conn.executemany(
            "UPDATE matches SET notified_at=? WHERE job_uid=? AND notified_at IS NULL",
            ids,
        )
        self.conn.commit()
        return len(ids)

    # ------------------------------------------------------------------ runs
    def start_run(self, started_at: str | None = None) -> int:
        cur = self.conn.execute(
            "INSERT INTO runs (started_at, status) VALUES (?, 'running')",
            (started_at or utc_now_iso(),),
        )
        self.conn.commit()
        return int(cur.lastrowid)

    def finish_run(self, run_id: int, status: str, summary: dict[str, Any], finished_at: str | None = None) -> None:
        self.conn.execute(
            "UPDATE runs SET finished_at=?, status=?, summary=? WHERE id=?",
            (finished_at or utc_now_iso(), status, json.dumps(summary), run_id),
        )
        self.conn.commit()

    def recent_runs(self, limit: int = 5) -> list[dict[str, Any]]:
        rows = self.conn.execute(
            "SELECT * FROM runs ORDER BY id DESC LIMIT ?", (limit,)
        ).fetchall()
        out = []
        for r in rows:
            item = dict(r)
            try:
                item["summary"] = json.loads(item.get("summary") or "{}")
            except json.JSONDecodeError:
                item["summary"] = {}
            out.append(item)
        return out

    # ----------------------------------------------------------------- stats
    def gate_counts(self) -> dict[str, int]:
        """Count active rejected jobs per pre-score gate (year, degree, ...)."""
        counts: dict[str, int] = {}
        rows = self.conn.execute(
            "SELECT m.breakdown FROM matches m JOIN jobs j ON j.uid = m.job_uid "
            "WHERE j.active = 1 AND m.eligible = 0"
        ).fetchall()
        for row in rows:
            try:
                b = json.loads(row["breakdown"] or "{}")
            except (json.JSONDecodeError, TypeError):
                b = {}
            gate = b.get("gate") if isinstance(b, dict) else ""
            if gate:
                counts[str(gate)] = counts.get(str(gate), 0) + 1
        return counts

    def stats(self, notify_min_score: float = 45.0) -> dict[str, int]:
        # Match counts only consider jobs that are still active, so deactivated
        # listings cannot inflate eligible / notify-ready numbers.
        active = " FROM matches m JOIN jobs j ON j.uid = m.job_uid "
        one = lambda sql, *p: int(self.conn.execute(sql.replace("{active}", active), p).fetchone()[0])  # noqa: E731
        return {
            "jobs_total": one("SELECT COUNT(*) FROM jobs"),
            "jobs_active": one("SELECT COUNT(*) FROM jobs WHERE active=1"),
            "eligible_matches": one("SELECT COUNT(*){active}WHERE m.eligible=1 AND j.active=1"),
            "shown_matches": one("SELECT COUNT(*){active}WHERE m.eligible=1 AND j.active=1 AND m.score >= ?", 0.0),
            "notify_ready": one(
                "SELECT COUNT(*){active}WHERE m.eligible=1 AND j.active=1 AND m.score >= ? AND m.notified_at IS NULL",
                float(notify_min_score),
            ),
            "notified": one("SELECT COUNT(*){active}WHERE m.notified_at IS NOT NULL AND j.active=1"),
        }
