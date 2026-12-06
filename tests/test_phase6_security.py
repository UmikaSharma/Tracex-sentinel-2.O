"""
TraceX Sentinel 2.0 — Phase 6: Mandatory Every-Login Identity Verification Test Suite.

Validates all 12 Mandatory Security Acceptance Criteria:
1. Correct password + correct OTP = access granted.
2. Correct password without OTP = access denied.
3. Incorrect OTP = access denied.
4. Expired OTP = access denied.
5. Reused OTP = access denied (Replay Protection).
6. Login after logout = fresh OTP required.
7. Login from another browser = fresh OTP required.
8. Login from a previously used browser = fresh OTP required (No Trusted Device Exemption).
9. Expired session = full reauthentication required.
10. Remember Me cannot bypass OTP.
11. Password reset cannot bypass OTP.
12. No protected backend API can be accessed without an authenticated session.
"""

import os
import sys
import unittest
from datetime import datetime, timedelta, timezone
from unittest.mock import MagicMock, patch

from fastapi.testclient import TestClient
from sqlalchemy import text

# Ensure project root is in path
ROOT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if ROOT_DIR not in sys.path:
    sys.path.insert(0, ROOT_DIR)
os.chdir(ROOT_DIR)

from backend.main import app
from backend.services.auth_service import AuthService
from backend.services.email_service import email_service
from database.connection import SessionLocal, engine
from database.models import OTPChallenge, SecurityAuditLog, User, UserSession


class TestPhase6Security(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._env_patch = patch.dict(
            os.environ,
            {
                "SMTP_HOST": "smtp.mock.local",
                "SMTP_PORT": "587",
                "SMTP_USER": "mock-user",
                "SMTP_PASSWORD": "mock-password",
                "SMTP_FROM": "security@tracex.sentinel",
            },
        )
        cls._smtp_patch = patch("backend.services.email_service.smtplib.SMTP")
        cls._env_patch.start()
        mock_smtp = cls._smtp_patch.start()
        mock_smtp.return_value.__enter__.return_value = MagicMock()

        cls.client = TestClient(app)
        with SessionLocal() as db:
            AuthService.seed_initial_admin(db)
        cls.admin_email = "admin@tracex.sentinel"
        cls.admin_pw = "RotatedSecurePass2026!"
        with SessionLocal() as db:
            from backend.services.crypto import hash_password
            u = db.query(User).filter(User.email == cls.admin_email).first()
            if u:
                h, s = hash_password(cls.admin_pw)
                u.hashed_password = h
                u.password_salt = s
                db.commit()

    @classmethod
    def tearDownClass(cls):
        cls._smtp_patch.stop()
        cls._env_patch.stop()

    def setUp(self):
        email_service.clear_test_spool()

    def test_01_correct_password_and_correct_otp_grants_access(self):
        """1. Correct password + correct OTP = access granted."""
        # Step 1: Submit credentials
        r1 = self.client.post("/auth/login", json={"email": self.admin_email, "password": self.admin_pw})
        self.assertEqual(r1.status_code, 200)
        data1 = r1.json()
        self.assertEqual(data1["status"], "OTP_REQUIRED")
        self.assertIn("challenge_token", data1)
        self.assertNotIn("otp", data1, "OTP value must NEVER be leaked in API response")

        challenge_token = data1["challenge_token"]

        # Retrieve OTP delivered to administrator's inbox (internal test spool)
        otp = email_service.get_last_delivered_otp_for_test(self.admin_email)
        self.assertIsNotNone(otp, "OTP must be dispatched to administrator's email")
        self.assertEqual(len(otp), 6)

        # Step 2: Submit OTP
        r2 = self.client.post("/auth/verify-otp", json={"challenge_token": challenge_token, "otp": otp})
        self.assertEqual(r2.status_code, 200)
        data2 = r2.json()
        self.assertEqual(data2["status"], "AUTHENTICATED")
        self.assertIn("session_token", data2)
        self.assertEqual(data2["user"]["email"], self.admin_email)

        # Verify session token can access protected API
        headers = {"Authorization": f"Bearer {data2['session_token']}"}
        r_protected = self.client.get("/auth/me", headers=headers)
        self.assertEqual(r_protected.status_code, 200)
        self.assertEqual(r_protected.json()["email"], self.admin_email)

    def test_02_correct_password_without_otp_denies_access(self):
        """2. Correct password without OTP = access denied."""
        # Step 1 gives challenge token, but NOT an authenticated session
        r1 = self.client.post("/auth/login", json={"email": self.admin_email, "password": self.admin_pw})
        self.assertEqual(r1.status_code, 200)
        challenge_token = r1.json()["challenge_token"]

        # Attempting to access protected APIs using challenge token or without OTP must fail
        headers = {"Authorization": f"Bearer {challenge_token}"}
        r_blocked = self.client.get("/transactions", headers=headers)
        self.assertEqual(r_blocked.status_code, 401, "Challenge token must not grant access to protected APIs")

        r_no_auth = self.client.get("/transactions")
        self.assertEqual(r_no_auth.status_code, 401, "Protected APIs must reject unauthenticated requests")

    def test_03_incorrect_otp_denies_access(self):
        """3. Incorrect OTP = access denied."""
        r1 = self.client.post("/auth/login", json={"email": self.admin_email, "password": self.admin_pw})
        challenge_token = r1.json()["challenge_token"]

        # Submit bogus OTP
        r2 = self.client.post("/auth/verify-otp", json={"challenge_token": challenge_token, "otp": "000000"})
        self.assertEqual(r2.status_code, 400)
        self.assertIn("Invalid verification code", r2.json()["detail"])

    def test_04_expired_otp_denies_access(self):
        """4. Expired OTP = access denied (5-minute expiration rule)."""
        r1 = self.client.post("/auth/login", json={"email": self.admin_email, "password": self.admin_pw})
        challenge_token = r1.json()["challenge_token"]
        otp = email_service.get_last_delivered_otp_for_test(self.admin_email)

        # Artificially expire the challenge in database
        with SessionLocal() as db:
            db.query(OTPChallenge).filter(OTPChallenge.challenge_token == challenge_token).update(
                {"expires_at": datetime.now(timezone.utc) - timedelta(seconds=10)}
            )
            db.commit()

        # Submit valid OTP but after expiration
        r2 = self.client.post("/auth/verify-otp", json={"challenge_token": challenge_token, "otp": otp})
        self.assertEqual(r2.status_code, 400)
        self.assertIn("expired", r2.json()["detail"].lower())

    def test_05_reused_otp_denies_access(self):
        """5. Reused OTP = access denied (Single-use guarantee / Replay Protection)."""
        r1 = self.client.post("/auth/login", json={"email": self.admin_email, "password": self.admin_pw})
        challenge_token = r1.json()["challenge_token"]
        otp = email_service.get_last_delivered_otp_for_test(self.admin_email)

        # First verification succeeds
        r2 = self.client.post("/auth/verify-otp", json={"challenge_token": challenge_token, "otp": otp})
        self.assertEqual(r2.status_code, 200)

        # Re-submitting the same OTP challenge must be rejected
        r3 = self.client.post("/auth/verify-otp", json={"challenge_token": challenge_token, "otp": otp})
        self.assertEqual(r3.status_code, 400)
        self.assertIn("already been used", r3.json()["detail"].lower())

    def test_06_login_after_logout_requires_fresh_otp(self):
        """6. Login after logout = fresh OTP required."""
        # 1. Login and verify
        r1 = self.client.post("/auth/login", json={"email": self.admin_email, "password": self.admin_pw})
        challenge1 = r1.json()["challenge_token"]
        otp1 = email_service.get_last_delivered_otp_for_test(self.admin_email)
        r_ver = self.client.post("/auth/verify-otp", json={"challenge_token": challenge1, "otp": otp1})
        session_token = r_ver.json()["session_token"]

        # 2. Explicit Logout
        headers = {"Authorization": f"Bearer {session_token}"}
        r_logout = self.client.post("/auth/logout", headers=headers)
        self.assertEqual(r_logout.status_code, 200)

        # Verify old session token is permanently revoked
        r_check = self.client.get("/auth/me", headers=headers)
        self.assertEqual(r_check.status_code, 401, "Revoked session must not be usable")

        # 3. New login attempt MUST issue a fresh OTP challenge
        r_new_login = self.client.post("/auth/login", json={"email": self.admin_email, "password": self.admin_pw})
        self.assertEqual(r_new_login.status_code, 200)
        self.assertEqual(r_new_login.json()["status"], "OTP_REQUIRED")
        challenge2 = r_new_login.json()["challenge_token"]
        self.assertNotEqual(challenge1, challenge2, "New login must generate a distinct challenge token")

        otp2 = email_service.get_last_delivered_otp_for_test(self.admin_email)
        self.assertIsNotNone(otp2)

        # Attempting to use old OTP1 on challenge2 must fail
        r_bad = self.client.post("/auth/verify-otp", json={"challenge_token": challenge2, "otp": "999999"})
        self.assertEqual(r_bad.status_code, 400)

        # Using fresh OTP2 succeeds
        r_ok = self.client.post("/auth/verify-otp", json={"challenge_token": challenge2, "otp": otp2})
        self.assertEqual(r_ok.status_code, 200)
        self.assertIn("session_token", r_ok.json())

    def test_07_login_from_another_browser_requires_fresh_otp(self):
        """7. Login from another browser = fresh OTP required."""
        # Browser A login
        r1 = self.client.post(
            "/auth/login",
            json={"email": self.admin_email, "password": self.admin_pw},
            headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Chrome/120)"},
        )
        self.assertEqual(r1.json()["status"], "OTP_REQUIRED")

        # Browser B login (different User-Agent)
        r2 = self.client.post(
            "/auth/login",
            json={"email": self.admin_email, "password": self.admin_pw},
            headers={"User-Agent": "Mozilla/5.0 (Macintosh; Safari/605)"},
        )
        self.assertEqual(r2.status_code, 200)
        self.assertEqual(r2.json()["status"], "OTP_REQUIRED")
        self.assertIn("challenge_token", r2.json())

    def test_08_login_from_previously_used_browser_requires_fresh_otp(self):
        """8. Login from a previously used browser = fresh OTP required (NO trusted device exemptions)."""
        ua = "Mozilla/5.0 (Windows NT 10.0; Firefox/122)"

        # 1. First login from this browser
        r1 = self.client.post("/auth/login", json={"email": self.admin_email, "password": self.admin_pw}, headers={"User-Agent": ua})
        t1 = r1.json()["challenge_token"]
        otp1 = email_service.get_last_delivered_otp_for_test(self.admin_email)
        r1_ver = self.client.post("/auth/verify-otp", json={"challenge_token": t1, "otp": otp1}, headers={"User-Agent": ua})
        self.assertEqual(r1_ver.status_code, 200)

        # Logout
        token1 = r1_ver.json()["session_token"]
        self.client.post("/auth/logout", headers={"Authorization": f"Bearer {token1}", "User-Agent": ua})

        # 2. Second login from the SAME browser — must NOT bypass OTP
        r2 = self.client.post("/auth/login", json={"email": self.admin_email, "password": self.admin_pw}, headers={"User-Agent": ua})
        self.assertEqual(r2.status_code, 200)
        self.assertEqual(r2.json()["status"], "OTP_REQUIRED", "Previously verified browser must still require 2FA OTP")
        self.assertNotIn("session_token", r2.json())

    def test_09_expired_session_requires_full_reauthentication(self):
        """9. Expired session = full reauthentication required."""
        # 1. Login and get valid session
        r1 = self.client.post("/auth/login", json={"email": self.admin_email, "password": self.admin_pw})
        otp = email_service.get_last_delivered_otp_for_test(self.admin_email)
        r_ver = self.client.post("/auth/verify-otp", json={"challenge_token": r1.json()["challenge_token"], "otp": otp})
        session_token = r_ver.json()["session_token"]

        # 2. Manually expire session in database
        with SessionLocal() as db:
            db.query(UserSession).filter(UserSession.session_token_hash == AuthService.hash_token_test(session_token)).update(
                {"expires_at": datetime.now(timezone.utc) - timedelta(minutes=1)}
            )
            db.commit()

        # 3. Request with expired session returns 401
        headers = {"Authorization": f"Bearer {session_token}"}
        r_check = self.client.get("/auth/me", headers=headers)
        self.assertEqual(r_check.status_code, 401)
        self.assertIn("expired", r_check.json()["detail"].lower())

    def test_10_remember_me_cannot_bypass_otp(self):
        """10. Remember Me cannot bypass OTP."""
        # Login with remember_me = True
        r1 = self.client.post(
            "/auth/login",
            json={"email": self.admin_email, "password": self.admin_pw, "remember_me": True},
        )
        self.assertEqual(r1.status_code, 200)
        self.assertEqual(r1.json()["status"], "OTP_REQUIRED", "Remember Me must NEVER bypass OTP on login")
        self.assertNotIn("session_token", r1.json())

        # Verify OTP submission with remember_me = True
        challenge = r1.json()["challenge_token"]
        otp = email_service.get_last_delivered_otp_for_test(self.admin_email)
        r2 = self.client.post(
            "/auth/verify-otp",
            json={"challenge_token": challenge, "otp": otp, "remember_me": True},
        )
        self.assertEqual(r2.status_code, 200)
        self.assertEqual(r2.json()["status"], "AUTHENTICATED")

        # Subsequent NEW login from same client with remember_me still requires fresh OTP
        r3 = self.client.post(
            "/auth/login",
            json={"email": self.admin_email, "password": self.admin_pw, "remember_me": True},
        )
        self.assertEqual(r3.json()["status"], "OTP_REQUIRED")

    def test_11_password_reset_cannot_bypass_otp(self):
        """11. Password reset cannot bypass OTP."""
        # 1. Request password reset
        r1 = self.client.post("/auth/password-reset/request", json={"email": self.admin_email})
        self.assertEqual(r1.status_code, 200)
        challenge_token = r1.json()["challenge_token"]

        reset_otp = email_service.get_last_delivered_otp_for_test(self.admin_email)
        self.assertIsNotNone(reset_otp, "Password reset must dispatch 2FA OTP")

        # Attempt reset with wrong OTP fails
        r_fail = self.client.post(
            "/auth/password-reset/confirm",
            json={"challenge_token": challenge_token, "otp": "111111", "new_password": "NewAdminPassword123!"},
        )
        self.assertEqual(r_fail.status_code, 400)

        # Confirm with correct OTP succeeds but DOES NOT issue a session token
        r_confirm = self.client.post(
            "/auth/password-reset/confirm",
            json={"challenge_token": challenge_token, "otp": reset_otp, "new_password": "NewAdminPassword123!"},
        )
        self.assertEqual(r_confirm.status_code, 200)
        self.assertNotIn("session_token", r_confirm.json(), "Password reset must not automatically create an active session")

        # Must log in with new password AND complete fresh 2FA OTP
        r_new_login = self.client.post("/auth/login", json={"email": self.admin_email, "password": "NewAdminPassword123!"})
        self.assertEqual(r_new_login.status_code, 200)
        self.assertEqual(r_new_login.json()["status"], "OTP_REQUIRED")

        # Reset password back to default for other tests
        with SessionLocal() as db:
            from backend.services.crypto import hash_password
            h, s = hash_password(self.admin_pw)
            db.query(User).filter(User.email == self.admin_email).update({"hashed_password": h, "password_salt": s})
            db.commit()

    def test_12_no_protected_api_can_be_accessed_without_authenticated_session(self):
        """12. No protected backend API can be accessed without an authenticated session."""
        protected_endpoints = [
            ("GET", "/transactions"),
            ("GET", "/transactions/alerts"),
            ("GET", "/auth/me"),
            ("GET", "/auth/audit-logs"),
            ("POST", "/transactions/score"),
        ]

        # 1. Unauthenticated requests must receive 401
        for method, endpoint in protected_endpoints:
            if method == "GET":
                r = self.client.get(endpoint)
            else:
                r = self.client.post(endpoint, json={})
            self.assertEqual(
                r.status_code, 401, f"{method} {endpoint} must reject unauthenticated requests with 401"
            )

        # 2. Authenticated request succeeds
        r1 = self.client.post("/auth/login", json={"email": self.admin_email, "password": self.admin_pw})
        otp = email_service.get_last_delivered_otp_for_test(self.admin_email)
        r_ver = self.client.post("/auth/verify-otp", json={"challenge_token": r1.json()["challenge_token"], "otp": otp})
        token = r_ver.json()["session_token"]
        headers = {"Authorization": f"Bearer {token}"}

        r_ok = self.client.get("/transactions", headers=headers)
        self.assertEqual(r_ok.status_code, 200, "Authenticated request with valid session token must succeed")


# Test helper to hash tokens
from backend.services.crypto import hash_token
AuthService.hash_token_test = staticmethod(hash_token)

if __name__ == "__main__":
    unittest.main(verbosity=2)

