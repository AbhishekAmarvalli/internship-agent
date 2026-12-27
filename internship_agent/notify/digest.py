"""Digest rendering + delivery tracking (new matches only, never duplicated)."""
from __future__ import annotations

import html
import logging
from datetime import datetime, timedelta, timezone
from typing import Any

from ..config import Config
from ..hackathons import load_hackathon_results
from ..models import Profile
from ..oss import load_oss_results
from ..oss.state import load_state, mark_picks_notified, select_digest_picks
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


def _split_reasons(m: dict[str, Any]) -> tuple[list[str], list[str]]:
    """Separate ordinary reasons from warning/caveat lines (without duplication)."""
    plain: list[str] = []
    warns: list[str] = []
    for raw in m.get("reasons") or []:
        text = str(raw)
        if text.startswith("⚠"):
            text = text.lstrip("⚠").strip()
            if text and text not in warns:
                warns.append(text)
        elif text:
            plain.append(text)
    b = m.get("breakdown") or {}
    for caveat in b.get("eligibility_caveats") or []:
        text = str(caveat).strip()
        if text and text not in warns:
            warns.append(text)
    return plain, warns


_PAY_KIND_LABEL = {
    "guaranteed": "Stipend if accepted",
    "bounty": "Cash bounty",
    "varies": "Pay varies — verify",
    "select": "Stipend may be selective",
    "prize": "Prize, not guaranteed",
}


def render_digest(
    profile: Profile,
    matches: list[dict[str, Any]],
    now: datetime,
    tz_name: str = "Asia/Kolkata",
    oss_picks: list[dict[str, Any]] | None = None,
    hack_picks: list[dict[str, Any]] | None = None,
) -> tuple[str, str, str]:
    """Return (subject, html_body, text_body)."""
    local = now.astimezone(_local_tz(tz_name))
    date_str = local.strftime("%b %d, %Y")
    n = len(matches)
    first_name = (profile.name or "there").split(" ")[0]
    subject = f"Internship Agent: {n} new match{'es' if n != 1 else ''} for you ({date_str})"
    picks = list(oss_picks or [])
    if picks:
        subject += f" + {len(picks)} paid OSS pick{'s' if len(picks) != 1 else ''}"
    hacks = list(hack_picks or [])
    if hacks:
        subject += f" + {len(hacks)} hackathon pick{'s' if len(hacks) != 1 else ''}"

    # ---------------- plain text ----------------
    lines = [
        f"Hi {first_name},",
        "",
        f"Here {'are' if n != 1 else 'is'} {n} new internship match{'es' if n != 1 else ''} for you ({date_str}).",
        "",
    ]
    for i, m in enumerate(matches, 1):
        b = m.get("breakdown") or {}
        plain_reasons, warn_reasons = _split_reasons(m)
        lines.append(f"{i}. [{m.get('score', 0):.0f}/100] {m.get('title', '')} — {m.get('company', '')}")
        meta = []
        year_label = str(b.get("year_label") or "").strip()
        if year_label:
            meta.append(year_label)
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
        for r in plain_reasons[:4]:
            lines.append(f"   - {r}")
        for w in warn_reasons[:4]:
            lines.append(f"   ! {w}")
        if m.get("gaps"):
            lines.append("   Gaps to learn: " + ", ".join(m["gaps"][:5]))
        if m.get("url"):
            lines.append(f"   Apply: {m['url']}")
        lines.append("")
    if picks:
        lines += [
            "PAID OPEN-SOURCE PICKS (ranked by skills, learning, money):",
            "",
        ]
        for i, p in enumerate(picks, 1):
            lines.append(f"O{i}. [{float(p.get('score') or 0):.0f}/100] {p.get('title', '')} — {p.get('org', '')}")
            pay_label = p.get("pay_kind_label") or _PAY_KIND_LABEL.get(str(p.get("pay_kind")), "Pay varies — verify")
            lines.append(f"   {p.get('kind_label', p.get('kind', ''))} · {pay_label}")
            if p.get("pay_text"):
                lines.append(f"   Pay: {p['pay_text']}")
            meta = []
            if p.get("effort_label"):
                meta.append(str(p["effort_label"]))
            if p.get("skill_level_label"):
                meta.append(str(p["skill_level_label"]))
            if p.get("trust_level_label"):
                meta.append(str(p["trust_level_label"]))
            if meta:
                lines.append("   " + " · ".join(meta))
            when = p.get("deadline_text") or p.get("timeline") or ""
            if when:
                lines.append(f"   When: {when}")
            if p.get("competition_known") is False:
                note = p.get("competition_text") or "Competition count not published"
                lines.append(f"   Competition/activity: {note} (not a verified solver count)")
            elif p.get("competition"):
                lines.append(f"   Competition: {p['competition']} solvers/applicants shown")
            for r in (p.get("reasons") or [])[:3]:
                lines.append(f"   - {r}")
            if p.get("requirements"):
                lines.append(f"   Caveats: {'; '.join(p['requirements'][:3])}")
            for c in (p.get("caveats") or []):
                lines.append(f"   ! {c}")
            lines.append(f"   Info/apply: {p.get('apply_url') or p.get('url', '')}")
            lines.append("")
    if hacks:
        lines += [
            "TOP HACKATHON PICKS (upcoming, explicitly free, best fit):",
            "",
        ]
        for i, h in enumerate(hacks, 1):
            lines.append(f"H{i}. [{float(h.get('score') or 0):.0f}/100] {h.get('title', '')} — {h.get('org', '')}")
            if h.get("prize_text"):
                lines.append(f"   Prize: {h['prize_text']}")
            meta = [str(h.get("mode_label") or ""), str(h.get("cost_label") or "")]
            meta = [m for m in meta if m]
            if h.get("near_me"):
                meta.append("Near you")
            if meta:
                lines.append("   " + " · ".join(meta))
            when = h.get("date_text") or h.get("deadline_text") or h.get("status_label") or ""
            if when:
                lines.append(f"   When: {when}")
            if h.get("team_text"):
                lines.append(f"   Team: {h['team_text']}")
            if h.get("eligibility_note"):
                lines.append(f"   Eligibility: {h['eligibility_note']}")
            for c in (h.get("caveats") or [])[:3]:
                lines.append(f"   ! {c}")
            lines.append(f"   Open: {h.get('apply_url') or h.get('url', '')}")
            lines.append("")
    lines += [
        "Verify every posting on the company's official careers page before applying.",
        "Paid OSS pay/dates/eligibility change often — always verify on the official program page and never pay any fee.",
        "Never pay any registration / training / deposit fee, and never share Aadhaar/PAN/bank details before a written offer.",
        "",
        "— Internship Agent (automated, zero-cost, free open-source sources only)",
    ]
    text = "\n".join(lines)

    # ---------------- HTML ----------------
    cards: list[str] = []
    for m in matches:
        b = m.get("breakdown") or {}
        plain_reasons, warn_reasons = _split_reasons(m)
        gaps = m.get("gaps") or []
        chips: list[str] = []
        chip = 'display:inline-block;padding:3px 9px;border-radius:999px;background:#eef0ec;color:#1c2b25;font-size:12px;margin:0 5px 5px 0;'
        year_fit = str(b.get("year_fit") or "")
        year_label = str(b.get("year_label") or "").strip()
        if year_label and year_fit in {"eligible", "unstated", "mismatch"}:
            ystyle = ("color:#245c45;font-weight:600;border:1px solid #245c45;background:transparent;"
                      if year_fit == "eligible" else
                      "color:#8a6218;" if year_fit == "mismatch" else "color:#5f646b;")
            chips.append(f'<span style="{chip}{ystyle}">{_e(year_label)}</span>')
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
            f'<li style="margin:0 0 4px 0;">{_e(r)}</li>' for r in plain_reasons[:5]
        )
        reason_html += "".join(
            f'<li style="margin:0 0 4px 0;color:#8a6218;">{_e(w)}</li>' for w in warn_reasons[:4]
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

    hack_html = ""
    if hacks:
        hack_cards: list[str] = []
        hchip = (
            'display:inline-block;padding:3px 9px;border-radius:999px;background:#eef0ec;'
            'color:#1c2b25;font-size:12px;margin:0 5px 5px 0;'
        )
        for h in hacks:
            score = float(h.get("score") or 0)
            score_color = "#0e6f5c" if score >= 70 else ("#8a6a1c" if score >= 55 else "#555")
            prize_html = (
                '<p style="margin:8px 0 0 0;font-size:14px;line-height:1.4;color:#16181b;">'
                f'<strong>Prize:</strong> {_e(h.get("prize_text"))}</p>'
                if h.get("prize_text") else ""
            )
            meta = [str(h.get("mode_label") or ""), str(h.get("cost_label") or "")]
            if h.get("near_me"):
                meta.append("Near you")
            if h.get("team_text"):
                meta.append(str(h.get("team_text")))
            hchips = "".join(
                f'<span style="{hchip}">{_e(m)}</span>' for m in meta if m
            )
            when = h.get("date_text") or h.get("deadline_text") or h.get("status_label") or ""
            when_html = (
                f'<p style="margin:4px 0 0 0;font-size:13px;color:#222;"><strong>When:</strong> {_e(when)}</p>'
                if when else ""
            )
            elig_html = (
                f'<p style="margin:4px 0 0 0;font-size:12.5px;color:#555;">Eligibility: {_e(h.get("eligibility_note"))}</p>'
                if h.get("eligibility_note") else ""
            )
            cav_html = (
                '<p style="margin:6px 0 0 0;font-size:12.5px;color:#8a6218;">'
                + _e("; ".join(str(c) for c in (h.get("caveats") or [])[:3])) + "</p>"
                if h.get("caveats") else ""
            )
            url = str(h.get("apply_url") or h.get("url") or "")
            link = (
                f'<a href="{_e(url)}" style="display:inline-block;margin-top:10px;padding:8px 14px;'
                'background:#0e6f5c;color:#ffffff;border-radius:8px;text-decoration:none;font-weight:600;'
                'font-size:13px;">Open event ↗</a>'
                if url else ""
            )
            hack_cards.append(
                '<div style="background:#ffffff;border:1px solid #e4e1d8;border-radius:12px;padding:15px 18px;margin:0 0 12px 0;">'
                '<table role="presentation" width="100%" cellpadding="0" cellspacing="0"><tr>'
                f'<td width="56" valign="top"><div style="width:48px;height:48px;border-radius:11px;border:1px solid #e4e1d8;'
                f'text-align:center;line-height:1.1;padding-top:7px;color:{score_color};font-weight:700;font-size:16px;">{score:.0f}'
                '<div style="font-size:8.5px;letter-spacing:1px;color:#777;font-weight:500;text-transform:uppercase;">fit</div></div></td>'
                '<td valign="top" style="padding-left:6px;">'
                f'<div style="font-size:15.5px;font-weight:700;line-height:1.3;color:#16181b;">{_e(h.get("title", ""))}</div>'
                f'<div style="font-size:13px;color:#5f646b;margin-top:2px;">{_e(h.get("org", ""))}</div>'
                "</td></tr></table>"
                f"{prize_html}"
                f'<div style="margin-top:8px;">{hchips}</div>'
                f"{when_html}{elig_html}{cav_html}{link}"
                "</div>"
            )
        hack_html = (
            '<tr><td style="font-family:Arial,sans-serif;padding:14px 4px 8px 4px;">'
            '<div style="font-family:Georgia,serif;font-size:19px;font-weight:700;color:#16181b;">Top hackathon picks</div>'
            '<div style="font-size:12.5px;color:#6b6f75;margin-top:2px;line-height:1.5;">'
            "Upcoming events that are explicitly labelled Free, fit your skills and allow solo or small teams. "
            "Verify dates, fee, venue and eligibility on the official page.</div>"
            "</td></tr>"
            f'<tr><td>{"".join(hack_cards)}</td></tr>'
        )

    oss_html = ""
    if picks:
        oss_cards: list[str] = []
        chip_style = (
            'display:inline-block;padding:3px 9px;border-radius:999px;background:#eef0ec;'
            'color:#1c2b25;font-size:12px;margin:0 5px 5px 0;'
        )
        for p in picks:
            score = float(p.get("score") or 0)
            score_color = "#0e6f5c" if score >= 70 else ("#8a6a1c" if score >= 55 else "#555")
            pay_label = p.get("pay_kind_label") or _PAY_KIND_LABEL.get(str(p.get("pay_kind")), "Pay varies — verify")
            chips = [
                f'<span style="{chip_style}">{_e(p.get("kind_label") or p.get("kind") or "")}</span>',
                f'<span style="{chip_style}color:#0e6f5c;font-weight:600;">{_e(pay_label)}</span>',
            ]
            if p.get("live"):
                chips.append(f'<span style="{chip_style}">Live bounty</span>')
            if p.get("competition_known") is False:
                comp_note = p.get("competition_text") or "Competition count not published"
                chips.append(f'<span style="{chip_style}">{_e(comp_note)}</span>')
            elif p.get("competition"):
                chips.append(f'<span style="{chip_style}">{int(p["competition"])} solvers competing</span>')
            for label_key in ("effort_label", "skill_level_label", "trust_level_label"):
                if p.get(label_key):
                    chips.append(f'<span style="{chip_style}">{_e(p[label_key])}</span>')
            reasons_html = "".join(
                f'<li style="margin:0 0 4px 0;">{_e(r)}</li>' for r in (p.get("reasons") or [])[:3]
            )
            pay_line = (
                f'<p style="margin:8px 0 0 0;font-size:13px;color:#222;"><strong>Pay:</strong> {_e(p.get("pay_text", ""))}</p>'
                if p.get("pay_text") else ""
            )
            notes_line = (
                '<p style="margin:6px 0 0 0;font-size:12.5px;color:#8a6218;">'
                + _e(" · ".join(str(c) for c in (p.get("caveats") or [])))
                + "</p>"
                if p.get("caveats") else ""
            )
            when = p.get("deadline_text") or p.get("timeline") or ""
            when_line = (
                f'<p style="margin:3px 0 0 0;font-size:13px;color:#222;"><strong>When:</strong> {_e(when)}</p>'
                if when else ""
            )
            reqs = p.get("requirements") or []
            caveat_line = (
                '<p style="margin:8px 0 0 0;font-size:12.5px;color:#666;">Caveats: '
                + _e("; ".join(str(x) for x in reqs[:3])) + "</p>"
                if reqs else ""
            )
            url = str(p.get("apply_url") or p.get("url") or "")
            link = (
                f'<a href="{_e(url)}" style="display:inline-block;margin-top:10px;padding:8px 14px;'
                'background:#0e6f5c;color:#ffffff;border-radius:8px;text-decoration:none;font-weight:600;'
                'font-size:13px;">Open / apply ↗</a>'
                if url else ""
            )
            oss_cards.append(
                '<div style="background:#ffffff;border:1px solid #e4e1d8;border-radius:12px;padding:15px 18px;margin:0 0 12px 0;">'
                '<table role="presentation" width="100%" cellpadding="0" cellspacing="0"><tr>'
                f'<td width="56" valign="top"><div style="width:48px;height:48px;border-radius:11px;border:1px solid #e4e1d8;'
                f'text-align:center;line-height:1.1;padding-top:7px;color:{score_color};font-weight:700;font-size:16px;">{score:.0f}'
                '<div style="font-size:8.5px;letter-spacing:1px;color:#777;font-weight:500;text-transform:uppercase;">fit</div></div></td>'
                '<td valign="top" style="padding-left:6px;">'
                f'<div style="font-size:15.5px;font-weight:700;line-height:1.3;color:#16181b;">{_e(p.get("title", ""))}</div>'
                f'<div style="font-size:13px;color:#5f646b;margin-top:2px;">{_e(p.get("org", ""))}</div>'
                "</td></tr></table>"
                f'<div style="margin-top:9px;">{"".join(chips)}</div>'
                f"{pay_line}{when_line}"
                f'<ul style="margin:9px 0 0 0;padding:0 0 0 18px;font-size:13px;line-height:1.5;color:#222;">{reasons_html}</ul>'
                f"{notes_line}{caveat_line}{link}"
                "</div>"
            )
        oss_html = (
            '<tr><td style="font-family:Arial,sans-serif;padding:14px 4px 8px 4px;">'
            '<div style="font-family:Georgia,serif;font-size:19px;font-weight:700;color:#16181b;">Paid open-source picks</div>'
            '<div style="font-size:12.5px;color:#6b6f75;margin-top:2px;line-height:1.5;">Ranked by skills, learning and money. '
            "Stipends if accepted, cash bounties, selective stipends and prizes are labelled separately — verify pay, "
            "eligibility and deadlines on the official page before investing time.</div>"
            "</td></tr>"
            f'<tr><td>{"".join(oss_cards)}</td></tr>'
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
        f"{hack_html}"
        f"{oss_html}"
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
    oss_results: dict[str, Any] | None = None,
    hackathon_results: dict[str, Any] | None = None,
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

    # Collect picks before the early return so a digest with no new internship
    # matches can still include hackathon (and paid OSS) picks when send_empty
    # is on; callers that only want "new matches" still get no_new_matches.
    oss_picks: list[dict[str, Any]] = []
    if cfg.paid_oss.enabled and cfg.paid_oss.include_in_digest and cfg.paid_oss.digest_items > 0:
        source = oss_results if oss_results is not None else load_oss_results(cfg)
        if source:
            # Top N NEW personal picks only: first seen since the last digest,
            # never notified before, not ignored/closed. Persisted notify-once
            # markers are written only after the email is actually sent.
            oss_picks = select_digest_picks(source, load_state(cfg), cfg, now=now)

    hack_picks: list[dict[str, Any]] = []
    if cfg.hackathons.enabled and cfg.hackathons.include_in_digest and cfg.hackathons.digest_items > 0:
        hsource = hackathon_results if hackathon_results is not None else load_hackathon_results(cfg)
        if hsource:
            hack_picks = [
                it for it in (hsource.get("items") or []) if not it.get("expired")
            ][: int(cfg.hackathons.digest_items)]

    if not selected and not cfg.notify.send_empty:
        return {
            "status": "no_new_matches",
            "count": 0,
            "threshold": cfg.scoring.notify_min_score,
            "oss_pick_count": len(oss_picks),
            "hack_pick_count": len(hack_picks),
        }

    subject, html_body, text_body = render_digest(
        profile, selected, now, cfg.notify.timezone,
        oss_picks=oss_picks, hack_picks=hack_picks,
    )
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
        "oss_picks": [
            {"score": p.get("score"), "title": p.get("title"), "org": p.get("org")}
            for p in oss_picks
        ],
        "hack_picks": [
            {
                "score": h.get("score"),
                "title": h.get("title"),
                "org": h.get("org"),
                "prize_text": h.get("prize_text", ""),
            }
            for h in hack_picks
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
        if oss_picks:
            mark_picks_notified(cfg, oss_picks, now)
        result["status"] = send_res.status
        result["detail"] = send_res.detail
        result["notified"] = len(sent_uids)
        result["oss_notified"] = len(oss_picks)
        return result

    result["status"] = "outbox_only"
    result["detail"] = send_res.detail or "Email is not configured yet — digest saved to disk."
    log.warning("Email not sent: %s", result["detail"])
    return result
