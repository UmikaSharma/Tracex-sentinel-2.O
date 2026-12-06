"""
Secure Administrator Password Rotation Utility for TraceX Sentinel 2.0.

Rotates administrator credentials in PostgreSQL with:
- Strict password complexity enforcement (min 12 chars, upper, lower, digit, symbol).
- Fresh cryptographic salt generation.
- Instant revocation of all existing authenticated sessions.
- Invalidation of unconsumed OTP challenges.
- Comprehensive tamper-evident audit logging.
"""

import getpass
import os
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE_DIR))

from database.connection import SessionLocal
from database.models import User, UserSession, OTPChallenge
from backend.services.auth_service import AuthService
from backend.services.crypto import hash_password


def validate_password_strength(pw: str) -> bool:
    if len(pw) < 12:
        return False
    if not re.search(r"[A-Z]", pw):
        return False
    if not re.search(r"[a-z]", pw):
        return False
    if not re.search(r"[0-9]", pw):
        return False
    if not re.search(r"[!@#$%^&*(),.?\":{}|<>]", pw):
        return False
    return True


def rotate_credentials(email: str, new_password: str):
    db = SessionLocal()
    try:
        user = db.query(User).filter(User.email == email.strip().lower()).first()
        if not user:
            print(f"[ERROR] User with email '{email}' not found in database.")
            sys.exit(1)

        if not validate_password_strength(new_password):
            print("[ERROR] Password does not meet security policy:")
            print("  - Minimum 12 characters")
            print("  - At least one uppercase letter (A-Z)")
            print("  - At least one lowercase letter (a-z)")
            print("  - At least one numerical digit (0-9)")
            print("  - At least one special symbol (!@#$%^&*...)")
            sys.exit(1)

        # Hash with fresh salt
        hashed_pw, salt = hash_password(new_password)
        user.hashed_password = hashed_pw
        user.password_salt = salt
        user.failed_login_attempts = 0
        user.locked_until = None
        user.updated_at = datetime.now(timezone.utc)

        # Revoke all existing sessions
        revoked_sessions = db.query(UserSession).filter(
            UserSession.user_id == user.user_id,
            UserSession.is_revoked == False
        ).update({"is_revoked": True})

        # Invalidate unconsumed OTP challenges
        invalidated_otps = db.query(OTPChallenge).filter(
            OTPChallenge.user_id == user.user_id,
            OTPChallenge.is_used == False
        ).update({"is_used": True})

        # Record Audit Log via AuthService (tamper-evident chain)
        audit_entry = AuthService.record_audit_log(
            db,
            event_type="ADMIN_PASSWORD_ROTATED",
            status="SUCCESS",
            email=user.email,
            user_id=user.user_id,
            details=f"Admin password rotated successfully. Revoked {revoked_sessions} sessions, invalidated {invalidated_otps} challenges."
        )

        print("=" * 65)
        print("  TraceX Sentinel 2.0: Administrator Credential Rotation")
        print("=" * 65)
        print(f"  Target User:           {user.email} ({user.role})")
        print(f"  Password Status:       ROTATED & RE-HASHED (HMAC/SHA-256 + Salt)")
        print(f"  Sessions Revoked:      {revoked_sessions}")
        print(f"  Pending OTPs Expired:  {invalidated_otps}")
        print(f"  Audit Log ID:          {audit_entry.log_id}")
        print("=" * 65)
        print("  NOTICE: Re-authentication with the new password and a fresh")
        print("          2FA OTP is required for all future logins.")
        print("=" * 65)

    finally:
        db.close()


if __name__ == "__main__":
    target_email = os.getenv("ADMIN_DEFAULT_EMAIL", "admin@tracex.sentinel")
    env_pw = os.getenv("ADMIN_NEW_PASSWORD")

    if env_pw:
        rotate_credentials(target_email, env_pw)
    elif len(sys.argv) > 1:
        rotate_credentials(target_email, sys.argv[1])
    else:
        print(f"Rotating password for administrator: {target_email}")
        pw1 = getpass.getpass("Enter new administrator password: ")
        pw2 = getpass.getpass("Confirm new administrator password: ")
        if pw1 != pw2:
            print("[ERROR] Passwords do not match.")
            sys.exit(1)
        rotate_credentials(target_email, pw1)
