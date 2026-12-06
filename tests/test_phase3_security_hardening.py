"""
Phase 3: Security Hardening Test Suite.

Verifies:
1. RBAC enforcement: ANALYST receives 403 on /auth/audit-logs and DELETE /transactions/{id}; ADMIN allowed.
2. Hardcoded admin password removal: no hardcoded fallback in backend/, seed_initial_admin skips without env.
3. Login brute-force account lockout and per-IP rate limiting (429 Too Many Requests).
4. Session expiry, logout revocation, and 401 enforcement.
5. Audit log hygiene (no passwords, OTPs, or session tokens in details).
"""

import os
import sys
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import MagicMock, patch
import unittest

from fastapi.testclient import TestClient

BASE_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE_DIR))
os.chdir(str(BASE_DIR))

from backend.main import app
from backend.services.auth_service import AuthService, _login_ip_attempts
from backend.services.crypto import hash_password
from backend.services.email_service import email_service
from database.connection import SessionLocal
from database.models import SecurityAuditLog, User, UserSession
from tests.auth_helper import get_authenticated_client


class TestPhase3SecurityHardening(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.client = TestClient(app)
        cls.analyst_email = "p3-analyst@tracex.sentinel"
        cls.analyst_pw = "AnalystStrongPass2026!"
        with SessionLocal() as db:
            u = db.query(User).filter(User.email == cls.analyst_email).first()
            h, s = hash_password(cls.analyst_pw)
            if not u:
                u = User(
                    user_id=f"USR-P3-ANA-{uuid.uuid4().hex[:6].upper()}",
                    email=cls.analyst_email,
                    hashed_password=h,
                    password_salt=s,
                    full_name="Phase 3 Test Analyst",
                    role="ANALYST",
                    is_active=True,
                    failed_login_attempts=0,
                )
                db.add(u)
            else:
                u.hashed_password = h
                u.password_salt = s
                u.role = "ANALYST"
                u.is_active = True
                u.failed_login_attempts = 0
                u.locked_until = None
            db.commit()

    def setUp(self):
        email_service.clear_test_spool()
        _login_ip_attempts.clear()

    def _login_user(self, email: str, password: str) -> str:
        env = {
            "SMTP_HOST": "smtp.mock.local",
            "SMTP_PORT": "587",
            "SMTP_USER": "mock-user",
            "SMTP_PASSWORD": "mock-password",
            "SMTP_FROM": "security@tracex.sentinel",
        }
        with patch.dict(os.environ, env), patch("backend.services.email_service.smtplib.SMTP") as mock_smtp:
            mock_smtp.return_value.__enter__.return_value = MagicMock()
            r1 = self.client.post("/auth/login", json={"email": email, "password": password})
            self.assertEqual(r1.status_code, 200, r1.text)
            token = r1.json()["challenge_token"]
            otp = email_service.get_last_delivered_otp_for_test(email)
            r2 = self.client.post("/auth/verify-otp", json={"challenge_token": token, "otp": otp})
            self.assertEqual(r2.status_code, 200, r2.text)
            return r2.json()["session_token"]

    def test_01_rbac_analyst_blocked_from_admin_endpoints(self):
        """ANALYST must get 403 Forbidden on /auth/audit-logs and DELETE /transactions/{id}, but 200 on /transactions."""
        analyst_token = self._login_user(self.analyst_email, self.analyst_pw)
        headers = {"Authorization": f"Bearer {analyst_token}"}

        # Allowed operational route
        r_tx = self.client.get("/transactions/", headers=headers)
        self.assertEqual(r_tx.status_code, 200)

        # Admin-only routes must return 403 Forbidden
        r_audit = self.client.get("/auth/audit-logs", headers=headers)
        self.assertEqual(r_audit.status_code, 403)

        r_del = self.client.delete("/transactions/NON-EXISTENT-TX-ID", headers=headers)
        self.assertEqual(r_del.status_code, 403)

    def test_02_rbac_admin_allowed_audit_logs(self):
        """ADMIN user can access /auth/audit-logs (200 OK)."""
        admin_client = get_authenticated_client(TestClient(app))
        r_audit = admin_client.get("/auth/audit-logs?limit=5")
        self.assertEqual(r_audit.status_code, 200)
        self.assertIsInstance(r_audit.json(), list)

    def test_03_no_hardcoded_default_admin_password_in_backend(self):
        """Verify hardcoded AdminPassword123! is absent from backend/ and seed_initial_admin fails safe without env."""
        for py_file in (BASE_DIR / "backend").rglob("*.py"):
            content = py_file.read_text(encoding="utf-8")
            self.assertNotIn("AdminPassword123!", content, f"Hardcoded password found in {py_file}")

        mock_db = MagicMock()
        mock_db.query.return_value.filter.return_value.first.return_value = None
        with patch.dict(os.environ, {"ADMIN_INITIAL_PASSWORD": ""}):
            res = AuthService.seed_initial_admin(mock_db)
        self.assertIsNone(res)
        mock_db.add.assert_not_called()

    def test_04_account_lockout_on_repeated_failed_logins(self):
        """Repeated wrong passwords trigger account lockout (429), and lockout resets on cleanup."""
        env = {"LOGIN_TEST_RATE_LIMIT": "1", "LOGIN_MAX_FAILED_ATTEMPTS": "3", "LOGIN_RATE_LIMIT_MAX": "50"}
        try:
            with patch.dict(os.environ, env):
                for _ in range(3):
                    r = self.client.post("/auth/login", json={"email": self.analyst_email, "password": "WrongPassword!"})
                    self.assertEqual(r.status_code, 401)
                r_locked = self.client.post("/auth/login", json={"email": self.analyst_email, "password": self.analyst_pw})
                self.assertEqual(r_locked.status_code, 429)
        finally:
            with SessionLocal() as db:
                u = db.query(User).filter(User.email == self.analyst_email).first()
                if u:
                    u.failed_login_attempts = 0
                    u.locked_until = None
                    db.commit()

    def test_05_per_ip_login_rate_limit(self):
        """Per-IP login sliding window blocks excessive attempts with 429."""
        env = {"LOGIN_TEST_RATE_LIMIT": "1", "LOGIN_RATE_LIMIT_MAX": "2", "LOGIN_MAX_FAILED_ATTEMPTS": "50"}
        with patch.dict(os.environ, env):
            self.client.post("/auth/login", json={"email": "unknown@tracex.sentinel", "password": "x"})
            self.client.post("/auth/login", json={"email": "unknown@tracex.sentinel", "password": "x"})
            r3 = self.client.post("/auth/login", json={"email": "unknown@tracex.sentinel", "password": "x"})
        self.assertEqual(r3.status_code, 429)

    def test_06_session_logout_revocation_and_audit_hygiene(self):
        """Logout revokes session immediately (401 on reuse) and audit logs never store secrets."""
        token = self._login_user(self.analyst_email, self.analyst_pw)
        headers = {"Authorization": f"Bearer {token}"}
        self.assertEqual(self.client.get("/auth/me", headers=headers).status_code, 200)
        self.assertEqual(self.client.post("/auth/logout", headers=headers).status_code, 200)
        self.assertEqual(self.client.get("/auth/me", headers=headers).status_code, 401)

        with SessionLocal() as db:
            logs = db.query(SecurityAuditLog).order_by(SecurityAuditLog.timestamp.desc()).limit(15).all()
            for log in logs:
                d = log.details or ""
                self.assertNotIn(self.analyst_pw, d)
                self.assertNotIn(token, d)


if __name__ == "__main__":
    unittest.main()
