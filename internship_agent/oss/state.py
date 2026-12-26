"""Local persistent state for the paid-project inventory.

Tracks ``first_seen`` / ``last_seen`` (freshness + digest de-duplication),
notify-once markers, and the user's local application status workflow:

    new -> saved / ignored / applied -> submitted -> won_paid / lost_closed

All of this lives in the gitignored local file
``data/paid_projects_state.json``; it is never committed or published.
Statuses shown on the static dashboard are stored in the browser's
localStorage. Auto-close only happens when a source was fetched successfully
and a previously open project is no longer listed there.
"""
from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from typing import Any, Iterable

from ..config import Config
from ..textutil import utc_now

USER_STATUSES: tuple[str, ...] = (
    "new",
    "saved",
    "ignored",
    "applied",
    "submitted",
    "won_paid",
    "lost_closed",
)
USER_STATUS_LABELS: dict[str, str] = {
    "new": "New",
    "saved": "Saved",
    "ignored": "Ignored",
    "applied": "Applied",
    "submitted": "Submitted",
    "won_paid": "Won / Paid",
    "lost_closed": "Lost / Closed",
}
_STATUS_SYNONYMS: dict[str, str] = {
    "new": "new",
    "saved": "saved",
    "ignore": "ignored",
    "ignored": "ignored",
    "applied": "applied",
    "apply": "applied",
    "submitted": "submitted",
    "submit": "submitted",
    "won": "won_paid",
    "paid": "won_paid",
    "won_paid": "won_paid",
    "won/paid": "won_paid",
    "won-paid": "won_paid",
    "lost": "lost_closed",
    "closed": "lost_closed",
    "lost_closed": "lost_closed",
    "lost/closed": "lost_closed",
    "lost-closed": "lost_closed",
}
AUTO_CLOSE_FROM = {"new", "saved", "applied", "submitted"}


def normalize_user_status(status: str) -> str:
    key = (status or "").strip().lower()
    if key not in _STATUS_SYNONYMS:
        raise ValueError(
            f"Unknown status {status!r}; use one of: {', '.join(USER_STATUSES)}"
        )
    return _STATUS_SYNONYMS[key]


def empty_state() -> dict[str, Any]:
    return {"version": 1, "updated_at": None, "items": {}}


def load_state(cfg: Config) -> dict[str, Any]:
    path = Path(cfg.paid_projects_state_path)
    if not path.exists():
        return empty_state()
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return empty_state()
    if not isinstance(data, dict):
        return empty_state()
    items = data.get("items")
    if not isinstance(items, dict):
        items = {}
    data["items"] = {str(k): v for k, v in items.items() if isinstance(v, dict)}
    data.setdefault("version", 1)
    data.setdefault("updated_at", None)
    return data


def save_state(cfg: Config, state: dict[str, Any], now: datetime | None = None) -> Path:
    now = now or utc_now()
    path = Path(cfg.paid_projects_state_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    state["updated_at"] = now.isoformat()
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(state, indent=1, ensure_ascii=False), encoding="utf-8")
    tmp.replace(path)
    return path


def _find_entry(state: dict[str, Any], *, key: str = "", item_id: str = "") -> tuple[str, dict[str, Any]] | None:
    items = state.get("items") or {}
    if key and key in items and isinstance(items[key], dict):
        return key, items[key]
    if item_id:
        if item_id in items and isinstance(items[item_id], dict):
            return item_id, items[item_id]
        for k, entry in items.items():
            if isinstance(entry, dict) and str(entry.get("id") or "") == str(item_id):
                return str(k), entry
    return None


def _history_push(entry: dict[str, Any], *, at: str, old: str, new: str, note: str = "", auto: bool = False) -> None:
    history = entry.get("history")
    if not isinstance(history, list):
        history = []
    history.append({"at": at, "from": old, "to": new, "note": note, "auto": bool(auto)})
    entry["history"] = history[-40:]


def update_state_with_items(
    state: dict[str, Any],
    items: Iterable[dict[str, Any]],
    now: datetime,
    *,
    authoritative_sources: set[str] | None = None,
) -> dict[str, Any]:
    """Merge the current open inventory rows into *state* (in place).

    *items* are ranked row dicts (open, non-expired). Entries previously open
    whose source was fetched successfully this run but which are no longer
    present are auto-closed; sources that failed/used cache are left untouched.
    """
    now_iso = now.isoformat()
    rows = list(items)
    state_items = state.setdefault("items", {})
    open_keys: set[str] = set()

    for row in rows:
        item_id = str(row.get("id") or "")
        dedupe_key = str(row.get("dedupe_key") or "")
        key = dedupe_key or item_id
        if not key:
            continue
        found = _find_entry(state, key=key, item_id=item_id)
        if found is None:
            entry = {
                "key": key,
                "id": item_id,
                "dedupe_key": dedupe_key,
                "title": str(row.get("title") or ""),
                "org": str(row.get("org") or ""),
                "url": str(row.get("apply_url") or row.get("url") or ""),
                "source": str(row.get("source") or ""),
                "source_category": str(row.get("source_category") or ""),
                "first_seen": now_iso,
                "last_seen": now_iso,
                "source_status": "open",
                "auto_status": "open",
                "user_status": "new",
                "status_updated_at": now_iso,
                "notified_at": None,
                "notes": "",
                "history": [
                    {"at": now_iso, "from": "", "to": "new", "note": "First seen in inventory", "auto": True}
                ],
            }
            state_items[key] = entry
        else:
            old_key, entry = found
            if old_key != key:
                state_items.pop(old_key, None)
                state_items[key] = entry
            entry.setdefault("first_seen", now_iso)
            entry.setdefault("user_status", "new")
            entry.setdefault("notified_at", None)
            entry.setdefault("notes", "")
            if not isinstance(entry.get("history"), list):
                entry["history"] = []
            was_status = str(entry.get("source_status") or "open")
            was_auto = str(entry.get("auto_status") or "")
            entry.update(
                {
                    "key": key,
                    "id": item_id,
                    "dedupe_key": dedupe_key,
                    "title": str(row.get("title") or entry.get("title") or ""),
                    "org": str(row.get("org") or entry.get("org") or ""),
                    "url": str(row.get("apply_url") or row.get("url") or entry.get("url") or ""),
                    "source": str(row.get("source") or entry.get("source") or ""),
                    "source_category": str(row.get("source_category") or entry.get("source_category") or ""),
                    "last_seen": now_iso,
                    "source_status": "open",
                    "auto_status": "open",
                }
            )
            if was_status == "closed":
                _history_push(
                    entry,
                    at=now_iso,
                    old=was_auto or "closed",
                    new="open",
                    note="Listed again as open at source",
                    auto=True,
                )
        open_keys.add(key)

    if authoritative_sources:
        for key, entry in list(state_items.items()):
            if not isinstance(entry, dict):
                continue
            if key in open_keys:
                continue
            if str(entry.get("source_status") or "open") != "open":
                continue
            entry_source = str(entry.get("source") or "")
            if entry_source not in authoritative_sources:
                continue
            old_status = str(entry.get("user_status") or "new")
            entry["source_status"] = "closed"
            entry["auto_status"] = "closed_from_source"
            entry["closed_at"] = now_iso
            entry["last_seen"] = entry.get("last_seen") or now_iso
            if old_status in AUTO_CLOSE_FROM:
                entry["user_status"] = "lost_closed"
                entry["status_updated_at"] = now_iso
                _history_push(
                    entry,
                    at=now_iso,
                    old=old_status,
                    new="lost_closed",
                    note="Auto-closed: no longer open/listed at source",
                    auto=True,
                )
            else:
                _history_push(
                    entry,
                    at=now_iso,
                    old="open",
                    new="closed",
                    note="Auto-closed: no longer open/listed at source",
                    auto=True,
                )

    state["updated_at"] = now_iso
    return state


def apply_state_to_rows(rows: Iterable[dict[str, Any]], state: dict[str, Any]) -> None:
    """Attach first_seen/last_seen/source_status to ranked rows (in place)."""
    for row in rows:
        found = _find_entry(
            state,
            key=str(row.get("dedupe_key") or ""),
            item_id=str(row.get("id") or ""),
        )
        if found is None:
            continue
        _, entry = found
        row["first_seen"] = entry.get("first_seen") or row.get("first_seen")
        row["last_seen"] = entry.get("last_seen") or row.get("last_seen")
        row["source_status"] = entry.get("source_status") or row.get("source_status") or "open"
        row["auto_status"] = entry.get("auto_status") or row.get("auto_status") or ""


def _state_entry_public(entry: dict[str, Any]) -> dict[str, Any]:
    return {
        "key": entry.get("key"),
        "id": entry.get("id"),
        "dedupe_key": entry.get("dedupe_key"),
        "title": entry.get("title"),
        "org": entry.get("org"),
        "url": entry.get("url"),
        "source": entry.get("source"),
        "first_seen": entry.get("first_seen"),
        "last_seen": entry.get("last_seen"),
        "source_status": entry.get("source_status"),
        "auto_status": entry.get("auto_status"),
        "user_status": entry.get("user_status"),
        "status_label": USER_STATUS_LABELS.get(str(entry.get("user_status") or "new"), str(entry.get("user_status") or "new")),
        "status_updated_at": entry.get("status_updated_at"),
        "notified_at": entry.get("notified_at"),
        "notes": entry.get("notes") or "",
        "history": list(entry.get("history") or [])[-12:],
    }


def state_counts(state: dict[str, Any], *, open_only: bool = False) -> dict[str, int]:
    counts = {s: 0 for s in USER_STATUSES}
    total = 0
    for entry in (state.get("items") or {}).values():
        if not isinstance(entry, dict):
            continue
        if open_only and str(entry.get("source_status") or "open") != "open":
            continue
        status = str(entry.get("user_status") or "new")
        counts[status] = counts.get(status, 0) + 1
        total += 1
    counts["total"] = total
    return counts


def select_digest_picks(
    oss_results: dict[str, Any] | None,
    state: dict[str, Any],
    cfg: Config,
    now: datetime | None = None,
) -> list[dict[str, Any]]:
    """Top-N new personal picks: open, never notified, not ignored/closed."""
    now = now or utc_now()
    if not oss_results or not cfg.paid_oss.enabled or not cfg.paid_oss.include_in_digest:
        return []
    limit = max(0, int(cfg.paid_oss.digest_items))
    if limit <= 0:
        return []
    picks: list[dict[str, Any]] = []
    seen: set[str] = set()
    # `items` is the capped top personal list; fall back to the full ranked
    # inventory so a new pick below the top-24 cap can still reach the digest.
    candidates: list[dict[str, Any]] = []
    for key in ("items", "inventory"):
        for it in oss_results.get(key) or []:
            if not isinstance(it, dict):
                continue
            ident = str(it.get("id") or it.get("dedupe_key") or "")
            if not ident or ident in seen:
                continue
            seen.add(ident)
            candidates.append(it)
    candidates.sort(key=lambda r: (-float(r.get("score") or 0.0),))
    for item in candidates:
        if item.get("expired"):
            continue
        found = _find_entry(
            state,
            key=str(item.get("dedupe_key") or ""),
            item_id=str(item.get("id") or ""),
        )
        if found is not None:
            _, entry = found
            if entry.get("notified_at"):
                continue
            if str(entry.get("user_status") or "new") in {"ignored", "lost_closed", "won_paid"}:
                continue
        picks.append(dict(item))
        if len(picks) >= limit:
            break
    return picks


def mark_picks_notified(
    cfg: Config,
    picks: Iterable[dict[str, Any]],
    now: datetime | None = None,
    *,
    state: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Record notify-once markers for the digest picks and save state."""
    now = now or utc_now()
    now_iso = now.isoformat()
    own_state = state is None
    state = state if state is not None else load_state(cfg)
    state_items = state.setdefault("items", {})
    changed = False
    pick_list = list(picks)
    for pick in pick_list:
        item_id = str(pick.get("id") or "")
        dedupe_key = str(pick.get("dedupe_key") or "")
        key = dedupe_key or item_id
        found = _find_entry(state, key=key, item_id=item_id)
        if found is None:
            entry = {
                "key": key,
                "id": item_id,
                "dedupe_key": dedupe_key,
                "title": str(pick.get("title") or ""),
                "org": str(pick.get("org") or ""),
                "url": str(pick.get("apply_url") or pick.get("url") or ""),
                "source": str(pick.get("source") or ""),
                "source_category": str(pick.get("source_category") or ""),
                "first_seen": pick.get("first_seen") or now_iso,
                "last_seen": pick.get("last_seen") or now_iso,
                "source_status": "open",
                "auto_status": "open",
                "user_status": "new",
                "status_updated_at": now_iso,
                "notified_at": None,
                "notes": "",
                "history": [],
            }
            state_items[key] = entry
        else:
            old_key, entry = found
            if old_key != key:
                state_items.pop(old_key, None)
                state_items[key] = entry
        if not entry.get("notified_at"):
            entry["notified_at"] = now_iso
            _history_push(
                entry,
                at=now_iso,
                old="",
                new="digest_notified",
                note="Included in email digest",
                auto=True,
            )
            changed = True
    state["last_digest_at"] = now_iso
    state["last_digest_picks"] = [
        {"id": str(p.get("id") or ""), "title": str(p.get("title") or ""), "at": now_iso}
        for p in pick_list
    ]
    if changed or own_state:
        save_state(cfg, state, now)
    return state


def set_user_status(
    cfg: Config,
    item_id: str,
    status: str,
    *,
    note: str = "",
    now: datetime | None = None,
) -> dict[str, Any]:
    """Set a local workflow status for a tracked project by id or dedupe key."""
    now = now or utc_now()
    now_iso = now.isoformat()
    normalized = normalize_user_status(status)
    state = load_state(cfg)
    found = _find_entry(state, key=str(item_id), item_id=str(item_id))
    if found is None:
        key = str(item_id)
        entry = {
            "key": key,
            "id": key,
            "dedupe_key": "",
            "title": "",
            "org": "",
            "url": "",
            "source": "",
            "source_category": "",
            "first_seen": now_iso,
            "last_seen": now_iso,
            "source_status": "open",
            "auto_status": "open",
            "user_status": "new",
            "status_updated_at": now_iso,
            "notified_at": None,
            "notes": "",
            "history": [],
        }
        state.setdefault("items", {})[key] = entry
    else:
        _, entry = found
    old_status = str(entry.get("user_status") or "new")
    entry["user_status"] = normalized
    entry["status_updated_at"] = now_iso
    if note:
        entry["notes"] = str(note)[:1000]
    if old_status != normalized or note:
        _history_push(entry, at=now_iso, old=old_status, new=normalized, note=note, auto=False)
    save_state(cfg, state, now)
    return _state_entry_public(entry)


def list_tracked(
    cfg: Config,
    *,
    status: str | None = None,
    open_only: bool = False,
) -> list[dict[str, Any]]:
    state = load_state(cfg)
    wanted = normalize_user_status(status) if status else None
    out: list[dict[str, Any]] = []
    for entry in (state.get("items") or {}).values():
        if not isinstance(entry, dict):
            continue
        if open_only and str(entry.get("source_status") or "open") != "open":
            continue
        if wanted and str(entry.get("user_status") or "new") != wanted:
            continue
        out.append(_state_entry_public(entry))
    out.sort(key=lambda e: str(e.get("first_seen") or ""), reverse=True)
    return out
