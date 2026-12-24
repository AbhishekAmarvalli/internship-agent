"""Digest rendering + delivery tracking (new matches only, never duplicated)."""
from __future__ import annotations

import html
import logging
from datetime import datetime, timedelta, timezone
from typing import Any

from ..config import Config
from ..models import Profile
from ..storage import Store
from ..textutil import format_date_short, norm_company, norm_title, to_iso, utc_now
from .email import send_email

log = logging.getLogger(__name__)


def _local_tz(name: str):
    try:
        from zoneinfo import ZoneInfo  # type: ignore

        return ZoneInfo(name)
    except Exception:
        if name == "Asia/Kolkata":
            return timezone(timedelta(hours=5, minutes=30))
        return timezone.utc


def _dedupe_key(m: dict[str, Any]) -> tuple[str, str]:
    return (
        norm_company(str(m.get("company") or "")),
        norm_title(str(m.get("title") or "")),
    )


def dedupe_matches(matches: list[dict[str, Any]], limit: int | None = None) -> list[dict[str, Any]]:
    """Drop cross-source duplicates of the same role (company + title)."""
    seen: set[tuple[str, str]] = set()
    out: list[dict[str, Any]] = []
    for m in matches:
        key = _dedupe_key(m)
        if key in seen:
            continue
        seen.add(key)
        out.append(m)
        if limit is not None and len(out) >= limit:
            break
    return out


def _e(value: Any) -> str:
    return html.escape(str(value if value is not None else ""), quote=True)


def render_digest(
    profile: Profile,
    matches: list[dict[str, Any]],
    now: datetime,
    tz_name: str = "Asia/Kolkata",
) -> tuple[str, str, str]:
    """Return (subject, html_body, text_body)."""
    local = now.astimezone(_local_tz(tz_name))
    date_str = local.strftime("%b %d, %Y")
    n = len(matches)
    first_name = (profile.name or "there").split(" ")[0]
    subject = f"Internship Agent: {n} new match{'es' if n != 1 else ''} for you ({date_str})"

    # ---------------- plain text ----------------
    lines = [
        f"Hi {first_name},",
        "",
        f"Here {'are' if n != 1 else 'is'} {n} new internship match{'es' if n != 1 else ''} for you ({date_str}).",
        "",
    ]
    for i, m in enumerate(matches, 1):
        b = m.get("breakdown") or {}
        reasons = m.get("reasons") or []
        lines.append(f"{i}. [{m.get('score', 0):.0f}/100] {m.get('title', '')} — {m.get('company', '')}")
        meta = []
        if m.get("remote"):
            meta.append("Remote")
        if m.get("location"):
            meta.append(str(m.get("location")))
        if m.get("pay") == "paid":
            meta.append("Paid signal")
        elif m.get("pay") == "unpaid":
            meta.append("Unpaid")
        else:
            meta.append("Pay not stated")
        if meta:
            lines.append("   " + " · ".join(meta))
        for r in reasons[:4]:
            lines.append(f"   - {r}")
        if m.get("gaps"):
            lines.append("   Gaps to learn: " + ", ".join(m["gaps"][:5]))
        if m.get("url"):
            lines.append(f"   Apply: {m['url']}")
        lines.append("")
    lines += [
        "Verify every posting on the company's official careers page before applying.",
        "Never pay any registration / training / deposit fee, and never share Aadhaar/PAN/bank details before a written offer.",
        "",
        "— Internship Agent (automated, zero-cost, free open-source sources only)",
    ]
    text = "\n".join(lines)

    # ---------------- HTML ----------------
    cards: list[str] = []
    for m in matches:
        b = m.get("breakdown") or {}
        reasons = m.get("reasons") or []
        gaps = m.get("gaps") or []
        chips: list[str] = []
        chip = 'display:inline-block;padding:3px 9px;border-radius:999px;background:#eef0ec;color:#1c2b25;font-size:12px;margin:0 5px 5px 0;'
        chips.append(f'<span style="{chip}">{"Remote" if m.get("remote") else "On-site / hybrid"}</span>')
        if m.get("location"):
            chips.append(f'<span style="{chip}">{_e(m.get("location"))}</span>')
        pay = m.get("pay")
        if pay == "paid":
            chips.append(f'<span style="{chip}color:#0e6f5c;font-weight:600;">Paid signal</span>')
        elif pay == "unpaid":
            chips.append(f'<span style="{chip}color:#8a6a1c;">Unpaid</span>')
        else:
            chips.append(f'<span style="{chip}">Pay not stated — verify</span>')
        if m.get("tier") == "official":
            chips.append(f'<span style="{chip}color:#0e6f5c;">Official board</span>')

        reason_html = "".join(
            f'<li style="margin:0 0 4px 0;">{_e(r)}</li>' for r in reasons[:5]
        )
        gaps_html = ""
        if gaps:
            gaps_html = (
                '<p style="margin:8px 0 0 0;font-size:12.5px;color:#666;">'
                "Job also mentions (gaps to learn): " + _e(", ".join(gaps[:6])) + "</p>"
            )
        score = float(m.get("score") or 0)
        score_color = "#0e6f5c" if score >= 70 else ("#8a6a1c" if score >= 55 else "#555")
        url = str(m.get("url") or "")
        apply_html = (
            f'<a href="{_e(url)}" style="display:inline-block;margin-top:12px;padding:9px 16px;'
            'background:#0e6f5c;color:#ffffff;border-radius:8px;text-decoration:none;font-weight:600;'
            'font-size:13.5px;">View &amp; apply ↗</a>'
            if url else ""
        )
        cards.append(
            '<div style="background:#ffffff;border:1px solid #e4e1d8;border-radius:12px;padding:18px 20px;margin:0 0 14px 0;">'
            '<table role="presentation" width="100%" cellpadding="0" cellspacing="0"><tr>'
            f'<td width="62" valign="top"><div style="width:52px;height:52px;border-radius:12px;border:1px solid #e4e1d8;'
            f'text-align:center;line-height:1.1;padding-top:8px;color:{score_color};font-weight:700;font-size:18px;">{score:.0f}'
            '<div style="font-size:9px;letter-spacing:1px;color:#777;font-weight:500;text-transform:uppercase;">match</div></div></td>'
            '<td valign="top" style="padding-left:6px;">'
            f'<div style="font-size:16.5px;font-weight:700;line-height:1.3;color:#16181b;">{_e(m.get("title", ""))}</div>'
            f'<div style="font-size:13.5px;color:#5f646b;margin-top:2px;">{_e(m.get("company", ""))}</div>'
            "</td></tr></table>"
            f'<div style="margin-top:10px;">{"".join(chips)}</div>'
            f'<ul style="margin:10px 0 0 0;padding:0 0 0 18px;font-size:13.5px;line-height:1.55;color:#222;">{reason_html}</ul>'
            f"{gaps_html}{apply_html}"
            "</div>"
        )

    html_body = (
        '<!doctype html><html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
        f"<title>{_e(subject)}</title></head>"
        '<body style="margin:0;padding:0;background:#f5f4ef;">'
        '<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="background:#f5f4ef;">'
        '<tr><td align="center" style="padding:24px 12px;">'
        '<table role="presentation" width="640" cellpadding="0" cellspacing="0" style="width:100%;max-width:640px;">'
        '<tr><td style="padding:0 4px 14px 4px;">'
        '<div style="font-family:Georgia,serif;font-size:24px;font-weight:700;color:#16181b;">Internship Agent</div>'
        f'<div style="font-family:Arial,sans-serif;font-size:13px;color:#5f646b;margin-top:2px;">{n} new match{"es" if n != 1 else ""} · {_e(date_str)}</div>'
        "</td></tr>"
        '<tr><td style="font-family:Arial,sans-serif;font-size:14px;color:#222;padding:0 4px 14px 4px;line-height:1.55;">'
        f"Hi {_e(first_name)}, here {'are' if n != 1 else 'is'} your new verified internship match{'es' if n != 1 else ''}, "
        "ranked by skill overlap, semantic fit, source trust and company reputation.</td></tr>"
        f'<tr><td>{"".join(cards)}</td></tr>'
        '<tr><td style="font-family:Arial,sans-serif;font-size:12px;color:#6b6f75;line-height:1.6;padding:6px 4px 0 4px;">'
        "<p style=\"margin:0 0 6px 0;\"><strong>Verify before you apply.</strong> Scores are heuristic rankings, not guarantees. "
        "Always open the posting on the company's official careers page.</p>"
        "<p style=\"margin:0 0 6px 0;\">Never pay any registration, training, kit or deposit fee. Never share Aadhaar/PAN/bank details before a written offer.</p>"
        "<p style=\"margin:0;\">Sent by your own Internship Agent · zero-cost sources only · no trackers.</p>"
        "</td></tr>"
        "</table></td></tr></table></body></html>"
    )
    return subject, html_body, text


def send_digest(
    cfg: Config,
    store: Store,
    profile: Profile,
    *,
    dry_run: bool = False,
    limit: int | None = None,
    now: datetime | None = None,
) -> dict[str, Any]:
    """Build and send the digest for unnotified matches. Returns a summary dict."""
    now = now or utc_now()
    raw = store.get_matches(
        min_score=cfg.scoring.notify_min_score,
        eligible_only=True,
        unnotified_only=True,
    )
    selected = dedupe_matches(raw, limit=limit or cfg.scoring.max_digest_items)
    outbox = cfg.outbox_dir
    outbox.mkdir(parents=True, exist_ok=True)

    if not selected and not cfg.notify.send_empty:
        return {"status": "no_new_matches", "count": 0, "threshold": cfg.scoring.notify_min_score}

    subject, html_body, text_body = render_digest(profile, selected, now, cfg.notify.timezone)
    stamp = now.strftime("%Y%m%d_%H%M%S")
    dated = outbox / f"digest_{stamp}.html"
    dated.write_text(html_body, encoding="utf-8")
    (outbox / "digest_latest.html").write_text(html_body, encoding="utf-8")
    (outbox / "digest_latest.txt").write_text(text_body, encoding="utf-8")

    result: dict[str, Any] = {
        "count": len(selected),
        "threshold": cfg.scoring.notify_min_score,
        "subject": subject,
        "outbox_file": str(dated),
        "preview": str(outbox / "digest_latest.html"),
        "top": [
            {"score": m.get("score"), "title": m.get("title"), "company": m.get("company")}
            for m in selected[:5]
        ],
    }

    if dry_run:
        result["status"] = "dry_run"
        return result

    if not cfg.notify.enabled:
        result["status"] = "disabled"
        return result

    send_res = send_email(subject, html_body, text_body)
    if send_res.status in {"sent_smtp", "sent_resend"}:
        # Mark exactly what went out: the selected items plus their cross-source
        # duplicates. Items beyond the digest limit stay pending for next time.
        selected_keys = {_dedupe_key(m) for m in selected}
        sent_uids = [m["job_uid"] for m in raw if _dedupe_key(m) in selected_keys]
        store.mark_notified(sent_uids, to_iso(now))
        result["status"] = send_res.status
        result["detail"] = send_res.detail
        result["notified"] = len(sent_uids)
        return result

    result["status"] = "outbox_only"
    result["detail"] = send_res.detail or "Email is not configured yet — digest saved to disk."
    log.warning("Email not sent: %s", result["detail"])
    return result
