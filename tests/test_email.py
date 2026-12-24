"""Tests for email delivery selection (Resend vs SMTP) and sender defaults."""
from __future__ import annotations

import json
import os
import unittest
from unittest.mock import patch
from urllib.error import HTTPError

from internship_agent.notify.email import SendResult, _send_smtp, send_email


class _FakeResponse:
    status = 200

    def __init__(self, body: bytes = b'{"id":"email_123"}') -> None:
        self._body = body

    def read(self) -> bytes:
        return self._body

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        return False


class EmailDispatchTests(unittest.TestCase):
    def test_resend_only_uses_sandbox_sender_when_mail_from_empty(self) -> None:
        env = {
            "MAIL_TO": "abhishekamarvalli@gmail.com",
            "RESEND_API_KEY": "re_test_key",
        }
        with patch.dict(os.environ, env, clear=True), patch(
            "internship_agent.notify.email.urllib.request.urlopen",
            return_value=_FakeResponse(),
        ) as mocked:
            res = send_email("Subject", "<p>Hi</p>", "Hi")

        self.assertEqual(res.status, "sent_resend")
        self.assertIn("Sent via Resend", res.detail)
        req = mocked.call_args.args[0]
        self.assertEqual(req.full_url, "https://api.resend.com/emails")
        self.assertEqual(req.get_header("Authorization"), "Bearer re_test_key")
        payload = json.loads(req.data.decode("utf-8"))
        self.assertEqual(payload["from"], "Internship Agent <onboarding@resend.dev>")
        self.assertEqual(payload["to"], ["abhishekamarvalli@gmail.com"])
        self.assertEqual(payload["subject"], "Subject")
        self.assertEqual(payload["html"], "<p>Hi</p>")
        self.assertEqual(payload["text"], "Hi")

    def test_resend_explicit_mail_from_is_used(self) -> None:
        env = {
            "MAIL_TO": "abhishekamarvalli@gmail.com",
            "RESEND_API_KEY": "re_test_key",
            "MAIL_FROM": "Internship Agent <alerts@example.com>",
        }
        with patch.dict(os.environ, env, clear=True), patch(
            "internship_agent.notify.email.urllib.request.urlopen",
            return_value=_FakeResponse(),
        ) as mocked:
            res = send_email("Subject", "<p>Hi</p>", "Hi")

        self.assertEqual(res.status, "sent_resend")
        payload = json.loads(mocked.call_args.args[0].data.decode("utf-8"))
        self.assertEqual(payload["from"], "Internship Agent <alerts@example.com>")

    def test_resend_preferred_when_both_configured(self) -> None:
        env = {
            "MAIL_TO": "abhishekamarvalli@gmail.com",
            "RESEND_API_KEY": "re_test_key",
            "SMTP_HOST": "smtp.gmail.com",
            "SMTP_USER": "abhishekamarvalli@gmail.com",
            "SMTP_PASS": "abcdefghijklmnop",
        }
        with patch.dict(os.environ, env, clear=True), patch(
            "internship_agent.notify.email._send_resend",
            return_value=SendResult("sent_resend", "ok"),
        ) as resend, patch("internship_agent.notify.email._send_smtp") as smtp:
            res = send_email("Subject", "<p>Hi</p>", "Hi")

        self.assertEqual(res.status, "sent_resend")
        resend.assert_called_once()
        smtp.assert_not_called()

    def test_resend_failure_falls_back_to_smtp_when_configured(self) -> None:
        env = {
            "MAIL_TO": "abhishekamarvalli@gmail.com",
            "RESEND_API_KEY": "re_test_key",
            "SMTP_HOST": "smtp.gmail.com",
            "SMTP_USER": "abhishekamarvalli@gmail.com",
            "SMTP_PASS": "abcdefghijklmnop",
        }
        with patch.dict(os.environ, env, clear=True), patch(
            "internship_agent.notify.email._send_resend",
            return_value=SendResult("error", "Resend HTTP 500"),
        ) as resend, patch(
            "internship_agent.notify.email._send_smtp",
            return_value=SendResult("sent_smtp", "ok"),
        ) as smtp:
            res = send_email("Subject", "<p>Hi</p>", "Hi")

        self.assertEqual(res.status, "sent_smtp")
        resend.assert_called_once()
        smtp.assert_called_once()

    def test_resend_http_error_is_reported(self) -> None:
        env = {
            "MAIL_TO": "abhishekamarvalli@gmail.com",
            "RESEND_API_KEY": "re_test_key",
        }
        err = HTTPError(
            "https://api.resend.com/emails",
            403,
            "Forbidden",
            {},
            None,
        )
        err.read = lambda: b'{"message":"The gmail.com domain is not verified"}'  # type: ignore[method-assign]
        with patch.dict(os.environ, env, clear=True), patch(
            "internship_agent.notify.email.urllib.request.urlopen",
            side_effect=err,
        ):
            res = send_email("Subject", "<p>Hi</p>", "Hi")

        self.assertEqual(res.status, "error")
        self.assertIn("Resend HTTP 403", res.detail)
        self.assertIn("not verified", res.detail)

    def test_no_credentials_returns_not_configured(self) -> None:
        with patch.dict(os.environ, {"MAIL_TO": "abhishekamarvalli@gmail.com"}, clear=True):
            res = send_email("Subject", "<p>Hi</p>", "Hi")
        self.assertEqual(res.status, "not_configured")

    def test_missing_mail_to_returns_not_configured(self) -> None:
        with patch.dict(os.environ, {"RESEND_API_KEY": "re_test_key"}, clear=True):
            res = send_email("Subject", "<p>Hi</p>", "Hi")
        self.assertEqual(res.status, "not_configured")
        self.assertIn("MAIL_TO", res.detail)

    def test_smtp_uses_smtp_user_as_sender_when_mail_from_empty(self) -> None:
        env = {
            "SMTP_HOST": "smtp.gmail.com",
            "SMTP_PORT": "587",
            "SMTP_SECURITY": "starttls",
            "SMTP_USER": "abhishekamarvalli@gmail.com",
            "SMTP_PASS": "abcdefghijklmnop",
        }
        sent: dict[str, object] = {}

        class _FakeSMTP:
            def __init__(self, host, port, timeout=30):
                sent["host"] = host
                sent["port"] = port

            def __enter__(self):
                return self

            def __exit__(self, exc_type, exc, tb):
                return False

            def ehlo(self):
                return 250, b"ok"

            def starttls(self, context=None):
                return 220, b"ready"

            def login(self, user, password):
                sent["login"] = (user, password)

            def send_message(self, msg):
                sent["from"] = msg["From"]
                sent["to"] = msg["To"]
                sent["subject"] = msg["Subject"]

        with patch.dict(os.environ, env, clear=True), patch(
            "internship_agent.notify.email.smtplib.SMTP", _FakeSMTP
        ):
            res = _send_smtp("Subject", "<p>Hi</p>", "Hi", "abhishekamarvalli@gmail.com")

        self.assertEqual(res.status, "sent_smtp")
        self.assertEqual(sent["from"], "abhishekamarvalli@gmail.com")
        self.assertEqual(sent["to"], "abhishekamarvalli@gmail.com")
        self.assertEqual(sent["port"], 587)


if __name__ == "__main__":
    unittest.main()
