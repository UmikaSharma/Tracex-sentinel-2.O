"""
Test Authentication Helper for TraceX Sentinel 2.0 Test Suites.

Completes the mandatory Two-Factor Identity Verification sequence
using mocked SMTP (no real emails dispatched) and attaches the
authenticated Bearer token to the TestClient.
"""

import os
from unittest.mock import MagicMock, patch
from fastapi.testclient import TestClient
from backend.main import app
from backend.services.auth_service import AuthService
from backend.services.email_service import email_service
from database.connection import SessionLocal


def get_authenticated_client(client: TestClient = None) -> TestClient:
    """
    Authenticate a TestClient via the complete 2FA login sequence with mocked SMTP.
    """
    if client is None:
        client = TestClient(app)

    # Ensure admin user is seeded
    with SessionLocal() as db:
        AuthService.seed_initial_admin(db)

    admin_email = os.getenv("ADMIN_TEST_EMAIL", "admin@tracex.sentinel")
    admin_pw = os.getenv("ADMIN_TEST_PASSWORD", "RotatedSecurePass2026!")

    mock_smtp_env = {
        "SMTP_HOST": "smtp.mock.local",
        "SMTP_PORT": "587",
        "SMTP_USER": "mock-user",
        "SMTP_PASSWORD": "mock-password",
        "SMTP_FROM": "security@tracex.sentinel",
        "TRACEX_TEST_MODE": "1",
    }

    with patch.dict(os.environ, mock_smtp_env), patch("backend.services.email_service.smtplib.SMTP") as mock_smtp:
        mock_smtp.return_value.__enter__.return_value = MagicMock()

        # Step 1: Submit credentials
        r1 = client.post("/auth/login", json={"email": admin_email, "password": admin_pw})
        if r1.status_code == 401 and admin_pw != "RotatedSecurePass2026!":
            r1 = client.post("/auth/login", json={"email": admin_email, "password": "RotatedSecurePass2026!"})
        if r1.status_code != 200:
            raise RuntimeError(f"Auth helper failed at Step 1 (HTTP {r1.status_code}): {r1.text}")

        challenge_token = r1.json()["challenge_token"]
        otp = email_service.get_last_delivered_otp_for_test(admin_email)
        if not otp:
            raise RuntimeError("No OTP found in test email delivery spool.")

    # Step 2: Submit 2FA OTP
    r2 = client.post("/auth/verify-otp", json={"challenge_token": challenge_token, "otp": otp})
    if r2.status_code != 200:
        raise RuntimeError(f"Auth helper failed at Step 2 (HTTP {r2.status_code}): {r2.text}")

    session_token = r2.json()["session_token"]
    client.headers["Authorization"] = f"Bearer {session_token}"
    return client
