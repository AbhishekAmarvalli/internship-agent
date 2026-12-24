"""Email delivery helpers: SMTP (Gmail app password) or Resend HTTPS API."""
from __future__ import annotations

import json
import logging
import os
import smtplib
import ssl
import urllib.error
import urllib.request
from dataclasses import dataclass
from email.message import EmailMessage
from email.utils import formatdate, make_msgid

log = logging.getLogger(__name__)


@dataclass
class SendResult:
    status: str  # sent_smtp | sent_resend | not_configured | error
    detail: str = ""


def email_config_status() -> dict[str, object]:
    smtp_ok = bool(os.environ.get("SMTP_HOST") and os.environ.get("SMTP_USER") and os.environ.get("SMTP_PASS"))
    resend_ok = bool(os.environ.get("RESEND_API_KEY"))
    return {
        "smtp_configured": smtp_ok,
        "resend_configured": resend_ok,
        "mail_to": os.environ.get("MAIL_TO", ""),
        "mail_from": os.environ.get("MAIL_FROM", "") or os.environ.get("SMTP_USER", ""),
    }


def _send_smtp(subject: str, html: str, text: str, to_addr: str) -> SendResult:
    host = os.environ.get("SMTP_HOST", "").strip()
    user = os.environ.get("SMTP_USER", "").strip()
    password = os.environ.get("SMTP_PASS", "")
    from_addr = os.environ.get("MAIL_FROM", "").strip() or user
    try:
        port = int(os.environ.get("SMTP_PORT", "587") or 587)
    except ValueError:
        port = 587
    security = (os.environ.get("SMTP_SECURITY", "starttls") or "starttls").strip().lower()
    if security == "auto":
        security = "ssl" if port == 465 else "starttls"

    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = from_addr
    msg["To"] = to_addr
    msg["Date"] = formatdate(localtime=True)
    msg["Message-ID"] = make_msgid(domain="internship-agent.local")
    msg.set_content(text)
    msg.add_alternative(html, subtype="html")

    context = ssl.create_default_context()
    try:
        if security == "ssl":
            with smtplib.SMTP_SSL(host, port, context=context, timeout=30) as smtp:
                smtp.login(user, password)
                smtp.send_message(msg)
        else:
            with smtplib.SMTP(host, port, timeout=30) as smtp:
                smtp.ehlo()
                if security == "starttls":
                    smtp.starttls(context=context)
                    smtp.ehlo()
                smtp.login(user, password)
                smtp.send_message(msg)
        return SendResult("sent_smtp", f"Sent via {host}:{port}")
    except Exception as exc:
        log.error("SMTP send failed: %s", exc)
        return SendResult("error", f"SMTP error: {exc}")


def _send_resend(subject: str, html: str, text: str, to_addr: str) -> SendResult:
    api_key = os.environ.get("RESEND_API_KEY", "").strip()
    from_addr = os.environ.get("MAIL_FROM", "").strip() or "Internship Agent <onboarding@resend.dev>"
    payload = json.dumps({"from": from_addr, "to": [to_addr], "subject": subject, "html": html, "text": text}).encode("utf-8")
    req = urllib.request.Request(
        "https://api.resend.com/emails",
        data=payload,
        method="POST",
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
            "User-Agent": "internship-agent/1.0",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            body = resp.read().decode("utf-8", errors="replace")
            if resp.status in (200, 201, 202):
                return SendResult("sent_resend", f"Sent via Resend ({body[:120]})")
            return SendResult("error", f"Resend HTTP {resp.status}: {body[:200]}")
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")[:250]
        log.error("Resend send failed: HTTP %s %s", exc.code, detail)
        return SendResult("error", f"Resend HTTP {exc.code}: {detail}")
    except Exception as exc:
        log.error("Resend send failed: %s", exc)
        return SendResult("error", f"Resend error: {exc}")


def send_email(subject: str, html: str, text: str) -> SendResult:
    """Send an email using Resend or SMTP. Never raises."""
    cfg = email_config_status()
    to_addr = str(cfg["mail_to"] or "").strip()
    if not to_addr:
        return SendResult("not_configured", "MAIL_TO is not set (put it in .env)")
    if cfg["resend_configured"]:
        res = _send_resend(subject, html, text, to_addr)
        if res.status == "sent_resend":
            return res
        if not cfg["smtp_configured"]:
            return res
        log.info("Resend failed; trying SMTP fallback")
    if cfg["smtp_configured"]:
        return _send_smtp(subject, html, text, to_addr)
    return SendResult("not_configured", "No email credentials yet (set SMTP_HOST/SMTP_USER/SMTP_PASS or RESEND_API_KEY in .env)")
