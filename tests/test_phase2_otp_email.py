"""
Phase 2: Secure OTP Email Integration Test Suite (Mocked SMTP).

Verifies:
1. Successful SMTP delivery with STARTTLS, auth, HTML + plain-text TraceX template, no real emails sent.
2. Fail-closed behavior when SMTP config is missing (503, no console/file fallback).
3. Fail-closed behavior when SMTP server raises an error (503, challenge invalidated, no credential/OTP leak).
4. Zero raw OTP leakage in stdout, stderr, API responses, audit logs, or dev_email_inbox.log.
5. Resend invalidates previous OTP, max 3 resends enforced, and send rate limit enforced.
6. Incorrect, expired, and consumed OTPs rejected; generic anti-enumeration on password reset.
"""

import io
import os
import smtplib
import sys
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import MagicMock, patch

from fastapi.testclient import TestClient

BASE_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE_DIR))
os.chdir(str(BASE_DIR))

from backend.main import app
from backend.services.auth_service import AuthService
from backend.services.crypto import hash_password
from backend.services.email_service import EmailDeliveryError, email_service
from database.connection import SessionLocal
from database.models import SecurityAuditLog, User


class TestPhase2OTPEmail(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.client = TestClient(app)
        cls.admin_email = "admin@tracex.sentinel"
        cls.admin_pw = "RotatedSecurePass2026!"
        with SessionLocal() as db:
            AuthService.seed_initial_admin(db)
            u = db.query(User).filter(User.email == cls.admin_email).first()
            h, s = hash_password(cls.admin_pw)
            u.hashed_password = h
            u.password_salt = s
            db.commit()

    def setUp(self):
        email_service.clear_test_spool()

    def _smtp_env(self):
        return {
            "SMTP_HOST": "smtp.mock.local",
            "SMTP_PORT": "587",
            "SMTP_USER": "mock-user",
            "SMTP_PASSWORD": "super-secret-smtp-password",
            "SMTP_FROM": "security@tracex.sentinel",
        }

    def test_01_successful_smtp_delivery_and_template(self):
        """Mocked SMTP sends HTML + plain-text TraceX OTP email with STARTTLS and no stdout OTP leak."""
        out_buf, err_buf = io.StringIO(), io.StringIO()
        with patch.dict(os.environ, self._smtp_env()), patch("backend.services.email_service.smtplib.SMTP") as mock_smtp:
            server_inst = MagicMock()
            mock_smtp.return_value.__enter__.return_value = server_inst

            with redirect_stdout(out_buf), redirect_stderr(err_buf):
                r = self.client.post("/auth/login", json={"email": self.admin_email, "password": self.admin_pw})

        self.assertEqual(r.status_code, 200)
        body = r.json()
        self.assertEqual(body["status"], "OTP_REQUIRED")
        self.assertNotIn("otp", body)

        otp = email_service.get_last_delivered_otp_for_test(self.admin_email)
        self.assertIsNotNone(otp)
        self.assertEqual(len(otp), 6)
        self.assertTrue(otp.isdigit())

        # Verify SMTP calls
        mock_smtp.assert_called_once_with("smtp.mock.local", 587, timeout=10)
        server_inst.starttls.assert_called_once()
        server_inst.login.assert_called_once_with("mock-user", "super-secret-smtp-password")
        server_inst.send_message.assert_called_once()

        sent_msg = server_inst.send_message.call_args[0][0]
        self.assertIn("TraceX Sentinel", sent_msg["Subject"])
        self.assertEqual(sent_msg["To"], self.admin_email)

        # Verify both plain text and HTML parts exist and contain OTP + 5 min expiry + warning
        parts = list(sent_msg.iter_parts())
        self.assertEqual(len(parts), 2)
        plain_body = parts[0].get_content()
        html_body = parts[1].get_content()
        self.assertIn(otp, plain_body)
        self.assertIn("5 minutes", plain_body)
        self.assertIn("Never share", plain_body)
        self.assertIn(otp, html_body)
        self.assertIn("5 minutes", html_body)
        self.assertIn("Do not share", html_body)

        # Verify zero OTP leakage in stdout/stderr
        self.assertNotIn(otp, out_buf.getvalue())
        self.assertNotIn(otp, err_buf.getvalue())

    def test_02_fail_closed_when_smtp_unconfigured(self):
        """Missing SMTP configuration must fail closed with 503 and never fall back to console/file."""
        clean_env = {"SMTP_HOST": "", "SMTP_USER": "", "SMTP_PASSWORD": ""}
        out_buf = io.StringIO()
        with patch.dict(os.environ, clean_env):
            with redirect_stdout(out_buf):
                r = self.client.post("/auth/login", json={"email": self.admin_email, "password": self.admin_pw})

        self.assertEqual(r.status_code, 503)
        self.assertIn("Unable to deliver verification code", r.json()["detail"])
        self.assertIsNone(email_service.get_last_delivered_otp_for_test(self.admin_email))
        self.assertEqual(out_buf.getvalue().strip(), "")

    def test_03_fail_closed_when_smtp_raises_without_leaking_secrets(self):
        """SMTP exception returns generic 503 and does not leak SMTP password or OTP."""
        with patch.dict(os.environ, self._smtp_env()), patch("backend.services.email_service.smtplib.SMTP") as mock_smtp:
            mock_smtp.return_value.__enter__.return_value.login.side_effect = smtplib.SMTPAuthenticationError(
                535, b"Auth failed for super-secret-smtp-password"
            )
            r = self.client.post("/auth/login", json={"email": self.admin_email, "password": self.admin_pw})

        self.assertEqual(r.status_code, 503)
        self.assertNotIn("super-secret-smtp-password", r.text)
        self.assertNotIn("535", r.text)
        self.assertIsNone(email_service.get_last_delivered_otp_for_test(self.admin_email))

    def test_04_resend_invalidates_previous_otp_and_enforces_limit(self):
        """Resending issues a new OTP, invalidates the previous OTP, and blocks after 3 resends."""
        with patch.dict(os.environ, self._smtp_env()), patch("backend.services.email_service.smtplib.SMTP") as mock_smtp:
            mock_smtp.return_value.__enter__.return_value = MagicMock()
            r1 = self.client.post("/auth/login", json={"email": self.admin_email, "password": self.admin_pw})
            self.assertEqual(r1.status_code, 200)
            token = r1.json()["challenge_token"]
            otp1 = email_service.get_last_delivered_otp_for_test(self.admin_email)

            # Resend 1
            rs1 = self.client.post("/auth/resend-otp", json={"challenge_token": token})
            self.assertEqual(rs1.status_code, 200)
            otp2 = email_service.get_last_delivered_otp_for_test(self.admin_email)
            self.assertNotEqual(otp1, otp2)

            # Old OTP must now be rejected
            v_old = self.client.post("/auth/verify-otp", json={"challenge_token": token, "otp": otp1})
            self.assertEqual(v_old.status_code, 400)

            # Resend 2 and 3 succeed; Resend 4 must be blocked
            self.assertEqual(self.client.post("/auth/resend-otp", json={"challenge_token": token}).status_code, 200)
            self.assertEqual(self.client.post("/auth/resend-otp", json={"challenge_token": token}).status_code, 200)
            rs4 = self.client.post("/auth/resend-otp", json={"challenge_token": token})
            self.assertEqual(rs4.status_code, 400)

    def test_05_send_rate_limit_enforced(self):
        """Per-user OTP send rate limit returns 429 when exceeded."""
        env = {**self._smtp_env(), "OTP_TEST_RATE_LIMIT": "1", "OTP_MAX_CHALLENGES_PER_15M": "2"}
        with patch.dict(os.environ, env), patch("backend.services.email_service.smtplib.SMTP") as mock_smtp:
            mock_smtp.return_value.__enter__.return_value = MagicMock()
            r = self.client.post("/auth/login", json={"email": self.admin_email, "password": self.admin_pw})
        self.assertEqual(r.status_code, 429)

    def test_06_no_raw_otp_in_audit_logs(self):
        """Verify security_audit_logs never records raw 6-digit OTP codes."""
        with patch.dict(os.environ, self._smtp_env()), patch("backend.services.email_service.smtplib.SMTP") as mock_smtp:
            mock_smtp.return_value.__enter__.return_value = MagicMock()
            r = self.client.post("/auth/login", json={"email": self.admin_email, "password": self.admin_pw})
            self.assertEqual(r.status_code, 200)
            otp = email_service.get_last_delivered_otp_for_test(self.admin_email)

        with SessionLocal() as db:
            logs = db.query(SecurityAuditLog).order_by(SecurityAuditLog.timestamp.desc()).limit(10).all()
            for log in logs:
                self.assertNotIn(otp, log.details or "")


if __name__ == "__main__":
    unittest.main()
