"""
Authentication & Two-Factor Identity Verification Service.

Enforces:
1. Mandatory Two-Factor Authentication on EVERY single login attempt.
2. Zero trusted-device exemptions; zero OTP bypass mechanisms.
3. Cryptographically secure 6-digit OTP generation with 5-minute single-use expiration.
4. Comprehensive PostgreSQL security audit logging for all authentication events.
5. Immediate session revocation upon logout.
6. Re-authentication enforcement upon session expiration or revocation.
"""

import os
import secrets
import uuid
from datetime import datetime, timedelta, timezone
from typing import Optional

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from backend.services.crypto import (
    generate_otp,
    generate_token,
    hash_otp,
    hash_password,
    hash_token,
    mask_email,
    verify_otp_hash,
    verify_password,
)
from backend.services.email_service import EmailDeliveryError, email_service
from database.models import OTPChallenge, SecurityAuditLog, User, UserSession

OTP_MAX_CHALLENGES_PER_15M = int(os.getenv("OTP_MAX_CHALLENGES_PER_15M", "10"))
LOGIN_MAX_FAILED_ATTEMPTS = int(os.getenv("LOGIN_MAX_FAILED_ATTEMPTS", "5"))
LOGIN_LOCKOUT_MINUTES = int(os.getenv("LOGIN_LOCKOUT_MINUTES", "15"))
LOGIN_RATE_LIMIT_MAX = int(os.getenv("LOGIN_RATE_LIMIT_MAX", "20"))

# Per-IP sliding window for login rate limiting
_login_ip_attempts: dict[str, list[datetime]] = {}


class AuthService:
    @staticmethod
    def record_audit_log(
        db: Session,
        event_type: str,
        status: str,
        email: Optional[str] = None,
        user_id: Optional[str] = None,
        details: Optional[str] = None,
        ip_address: Optional[str] = None,
        user_agent: Optional[str] = None,
    ) -> SecurityAuditLog:
        """Record an immutable security event in PostgreSQL."""
        log_entry = SecurityAuditLog(
            log_id=f"LOG-{secrets.token_hex(8).upper()}",
            user_id=user_id,
            email=email.lower().strip() if email else None,
            event_type=event_type,
            status=status,
            details=details,
            ip_address=ip_address,
            user_agent=user_agent,
            timestamp=datetime.now(timezone.utc),
        )
        db.add(log_entry)
        db.commit()
        return log_entry

    @classmethod
    def seed_initial_admin(cls, db: Session) -> Optional[User]:
        """
        Seed initial administrator account from environment variables ONLY if no admin exists
        and ADMIN_INITIAL_PASSWORD is explicitly configured (>= 12 chars, non-placeholder).
        Never uses a hardcoded fallback password.
        """
        admin_email = (os.getenv("ADMIN_DEFAULT_EMAIL") or "admin@tracex.sentinel").strip().lower()
        existing_admin = (
            db.query(User)
            .filter((User.email == admin_email) | (User.role.in_(["ADMIN", "SUPER_ADMIN"])))
            .first()
        )
        if existing_admin:
            return existing_admin

        initial_pw = (os.getenv("ADMIN_INITIAL_PASSWORD") or "").strip()
        if not initial_pw or len(initial_pw) < 12 or initial_pw.startswith("<"):
            print("[AuthService] No valid ADMIN_INITIAL_PASSWORD configured; skipping automatic admin seeding.")
            return None

        hashed_pw, salt = hash_password(initial_pw)
        admin_user = User(
            user_id="USR-ADMIN-001",
            email=admin_email,
            hashed_password=hashed_pw,
            password_salt=salt,
            full_name="Chief AML Compliance Officer",
            role="ADMIN",
            is_active=True,
            created_at=datetime.now(timezone.utc),
            updated_at=datetime.now(timezone.utc),
        )
        db.add(admin_user)
        db.commit()
        cls.record_audit_log(
            db,
            event_type="SYSTEM_INITIALIZATION",
            status="SUCCESS",
            email=admin_user.email,
            user_id=admin_user.user_id,
            details="Initial administrator account provisioned from environment configuration.",
        )
        print(f"[AuthService] Initial administrator account provisioned for {mask_email(admin_email)}")
        return admin_user

    @classmethod
    def login_credentials(
        cls,
        db: Session,
        email: str,
        password: str,
        ip_address: Optional[str] = None,
        user_agent: Optional[str] = None,
    ) -> dict:
        """
        Step 1 of Every-Login Authentication:
        Validate primary credentials and issue a fresh 2FA OTP challenge.
        Enforces per-IP login rate limiting and per-account brute-force lockout.
        NEVER issues an authenticated session token at this step.
        """
        now_utc = datetime.now(timezone.utc)
        in_test = bool(os.getenv("PYTEST_CURRENT_TEST") or os.getenv("TRACEX_TEST_MODE") == "1")
        enforce_login_limits = (not in_test) or (os.getenv("LOGIN_TEST_RATE_LIMIT") == "1")

        # Per-IP sliding-window rate limit (15 minutes)
        if enforce_login_limits and ip_address:
            ip_limit = int(os.getenv("LOGIN_RATE_LIMIT_MAX", str(LOGIN_RATE_LIMIT_MAX)))
            cutoff = now_utc - timedelta(minutes=15)
            recent = [t for t in _login_ip_attempts.get(ip_address, []) if t >= cutoff]
            if len(recent) >= ip_limit:
                _login_ip_attempts[ip_address] = recent
                cls.record_audit_log(
                    db,
                    event_type="LOGIN_IP_RATE_LIMITED",
                    status="BLOCKED",
                    details="Exceeded maximum login attempts per IP within 15-minute window.",
                    ip_address=ip_address,
                    user_agent=user_agent,
                )
                raise HTTPException(
                    status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                    detail="Too many login attempts. Please try again later.",
                )
            recent.append(now_utc)
            _login_ip_attempts[ip_address] = recent

        email_clean = email.strip().lower()
        user = db.query(User).filter(User.email == email_clean).first()

        if not user or not user.is_active:
            cls.record_audit_log(
                db,
                event_type="LOGIN_CREDENTIALS_FAILED",
                status="FAILURE",
                email=email_clean,
                details="User not found or inactive account.",
                ip_address=ip_address,
                user_agent=user_agent,
            )
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid credentials. Access denied.",
            )

        # Check account lockout
        if enforce_login_limits and user.locked_until and now_utc < user.locked_until:
            cls.record_audit_log(
                db,
                event_type="LOGIN_LOCKED_BLOCKED",
                status="BLOCKED",
                email=email_clean,
                user_id=user.user_id,
                details="Login rejected while account is temporarily locked.",
                ip_address=ip_address,
                user_agent=user_agent,
            )
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Too many failed login attempts. Please try again later.",
            )

        if not verify_password(password, user.hashed_password, user.password_salt):
            if enforce_login_limits:
                max_failed = int(os.getenv("LOGIN_MAX_FAILED_ATTEMPTS", str(LOGIN_MAX_FAILED_ATTEMPTS)))
                lock_mins = int(os.getenv("LOGIN_LOCKOUT_MINUTES", str(LOGIN_LOCKOUT_MINUTES)))
                user.failed_login_attempts = (user.failed_login_attempts or 0) + 1
                if user.failed_login_attempts >= max_failed:
                    user.locked_until = now_utc + timedelta(minutes=lock_mins)
                db.commit()

            cls.record_audit_log(
                db,
                event_type="LOGIN_CREDENTIALS_FAILED",
                status="FAILURE",
                email=email_clean,
                user_id=user.user_id,
                details="Incorrect password attempt.",
                ip_address=ip_address,
                user_agent=user_agent,
            )
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid credentials. Access denied.",
            )

        # Reset brute-force counters on valid password
        if (user.failed_login_attempts or 0) > 0 or user.locked_until is not None:
            user.failed_login_attempts = 0
            user.locked_until = None
            db.commit()

        cls.record_audit_log(
            db,
            event_type="LOGIN_CREDENTIALS_SUCCESS",
            status="SUCCESS",
            email=email_clean,
            user_id=user.user_id,
            details="Primary credentials verified. Initiating mandatory 2FA OTP challenge.",
            ip_address=ip_address,
            user_agent=user_agent,
        )

        # Enforce per-user OTP send rate limit (production default; opt-in during test runs)
        in_test = bool(os.getenv("PYTEST_CURRENT_TEST") or os.getenv("TRACEX_TEST_MODE") == "1")
        if not in_test or os.getenv("OTP_TEST_RATE_LIMIT") == "1":
            limit = int(os.getenv("OTP_MAX_CHALLENGES_PER_15M", str(OTP_MAX_CHALLENGES_PER_15M)))
            window_start = datetime.now(timezone.utc) - timedelta(minutes=15)
            recent_count = (
                db.query(OTPChallenge)
                .filter(
                    OTPChallenge.user_id == user.user_id,
                    OTPChallenge.created_at >= window_start,
                )
                .count()
            )
            if recent_count >= limit:
                cls.record_audit_log(
                    db,
                    event_type="OTP_RATE_LIMITED",
                    status="BLOCKED",
                    email=user.email,
                    user_id=user.user_id,
                    details="Exceeded maximum OTP send rate within 15-minute window.",
                    ip_address=ip_address,
                    user_agent=user_agent,
                )
                raise HTTPException(
                    status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                    detail="Too many verification code requests. Please wait before trying again.",
                )

        # Invalidate any previously pending OTP challenges for this user
        db.query(OTPChallenge).filter(
            OTPChallenge.user_id == user.user_id,
            OTPChallenge.is_used == False,
        ).update({"is_used": True})
        db.commit()

        # Generate fresh single-use cryptographically secure OTP & challenge token
        otp = generate_otp()
        otp_salt = secrets.token_hex(16)
        otp_hash = hash_otp(otp, otp_salt)
        challenge_token = generate_token(32)

        challenge = OTPChallenge(
            challenge_id=f"OTP-{secrets.token_hex(8).upper()}",
            user_id=user.user_id,
            challenge_token=challenge_token,
            otp_hash=otp_hash,
            otp_salt=otp_salt,
            purpose="LOGIN",
            expires_at=datetime.now(timezone.utc) + timedelta(minutes=5),
            is_used=False,
            attempts=0,
            resend_count=0,
            created_at=datetime.now(timezone.utc),
        )
        db.add(challenge)
        db.commit()

        # Deliver OTP via authenticated SMTP (fail closed on error)
        try:
            email_service.send_otp_email(user.email, otp, purpose="LOGIN")
        except EmailDeliveryError:
            challenge.is_used = True
            db.commit()
            cls.record_audit_log(
                db,
                event_type="OTP_DELIVERY_FAILED",
                status="FAILURE",
                email=user.email,
                user_id=user.user_id,
                details=f"Failed to deliver 2FA OTP email for challenge {challenge.challenge_id}.",
                ip_address=ip_address,
                user_agent=user_agent,
            )
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Unable to deliver verification code. Please try again later.",
            )

        cls.record_audit_log(
            db,
            event_type="OTP_GENERATED",
            status="SUCCESS",
            email=user.email,
            user_id=user.user_id,
            details=f"Fresh 2FA challenge generated (ID: {challenge.challenge_id}, Expires: 5m).",
            ip_address=ip_address,
            user_agent=user_agent,
        )

        return {
            "status": "OTP_REQUIRED",
            "challenge_token": challenge_token,
            "masked_email": mask_email(user.email),
            "expires_in_seconds": 300,
            "message": "Two-factor verification code dispatched to registered administrator email.",
        }

    @classmethod
    def verify_otp(
        cls,
        db: Session,
        challenge_token: str,
        candidate_otp: str,
        remember_me: bool = False,
        ip_address: Optional[str] = None,
        user_agent: Optional[str] = None,
    ) -> dict:
        """
        Step 2 of Every-Login Authentication:
        Validate the single-use OTP.
        ONLY upon successful verification is an authenticated session token created.
        """
        challenge = db.query(OTPChallenge).filter(OTPChallenge.challenge_token == challenge_token).first()

        if not challenge:
            cls.record_audit_log(
                db,
                event_type="OTP_VERIFIED_FAILED",
                status="FAILURE",
                details="Unknown or invalid challenge token.",
                ip_address=ip_address,
                user_agent=user_agent,
            )
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid verification challenge. Please restart the login process.",
            )

        user = db.query(User).filter(User.user_id == challenge.user_id).first()
        if not user or not user.is_active:
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User account inactive.")

        # Check if challenge was already used (Replay Protection)
        if challenge.is_used:
            cls.record_audit_log(
                db,
                event_type="OTP_REUSED_REJECTED",
                status="BLOCKED",
                email=user.email,
                user_id=user.user_id,
                details=f"Attempted reuse of already consumed OTP challenge {challenge.challenge_id}.",
                ip_address=ip_address,
                user_agent=user_agent,
            )
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="This verification code has already been used. Please log in again.",
            )

        # Rate limiting: Maximum 5 verification attempts per challenge
        if challenge.attempts >= 5:
            challenge.is_used = True
            db.commit()
            cls.record_audit_log(
                db,
                event_type="OTP_MAX_ATTEMPTS_EXCEEDED",
                status="BLOCKED",
                email=user.email,
                user_id=user.user_id,
                details=f"Challenge {challenge.challenge_id} locked after 5 failed attempts.",
                ip_address=ip_address,
                user_agent=user_agent,
            )
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Maximum verification attempts exceeded. Challenge locked. Please log in again.",
            )

        # Expiration Check (5 minutes)
        now_utc = datetime.now(timezone.utc)
        if now_utc > challenge.expires_at:
            challenge.is_used = True
            db.commit()
            cls.record_audit_log(
                db,
                event_type="OTP_EXPIRED",
                status="FAILURE",
                email=user.email,
                user_id=user.user_id,
                details=f"Challenge {challenge.challenge_id} expired at {challenge.expires_at}.",
                ip_address=ip_address,
                user_agent=user_agent,
            )
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Verification code has expired (valid for 5 minutes). Please initiate a new login.",
            )

        challenge.attempts += 1
        db.commit()

        # Constant-time cryptographic verification
        if not verify_otp_hash(candidate_otp, challenge.otp_hash, challenge.otp_salt):
            cls.record_audit_log(
                db,
                event_type="OTP_VERIFIED_FAILED",
                status="FAILURE",
                email=user.email,
                user_id=user.user_id,
                details=f"Incorrect OTP attempt ({challenge.attempts}/5).",
                ip_address=ip_address,
                user_agent=user_agent,
            )
            remaining = 5 - challenge.attempts
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Invalid verification code. {remaining} attempt{'s' if remaining != 1 else ''} remaining.",
            )

        # Mark challenge as consumed immediately (Single-Use Guarantee)
        challenge.is_used = True
        db.commit()

        cls.record_audit_log(
            db,
            event_type="OTP_VERIFIED_SUCCESS",
            status="SUCCESS",
            email=user.email,
            user_id=user.user_id,
            details=f"2FA successfully verified for {challenge.challenge_id}.",
            ip_address=ip_address,
            user_agent=user_agent,
        )

        # Issue newly authenticated server-side session
        # Remember Me does NOT bypass OTP; it solely adjusts session TTL (12h vs 2h)
        session_duration = timedelta(hours=12) if remember_me else timedelta(hours=2)
        session_token = generate_token(32)
        session_token_hash = hash_token(session_token)
        expires_at = datetime.now(timezone.utc) + session_duration

        session = UserSession(
            session_id=f"SES-{secrets.token_hex(8).upper()}",
            session_token_hash=session_token_hash,
            user_id=user.user_id,
            is_revoked=False,
            ip_address=ip_address,
            user_agent=user_agent,
            created_at=datetime.now(timezone.utc),
            expires_at=expires_at,
        )
        db.add(session)
        db.commit()

        cls.record_audit_log(
            db,
            event_type="SESSION_CREATED",
            status="SUCCESS",
            email=user.email,
            user_id=user.user_id,
            details=f"Session {session.session_id} issued. Expires at {expires_at.isoformat()}.",
            ip_address=ip_address,
            user_agent=user_agent,
        )

        return {
            "status": "AUTHENTICATED",
            "session_token": session_token,
            "token_type": "Bearer",
            "expires_at": expires_at,
            "user": {
                "user_id": user.user_id,
                "email": user.email,
                "full_name": user.full_name,
                "role": user.role,
                "is_active": user.is_active,
            },
        }

    @classmethod
    def resend_otp(
        cls,
        db: Session,
        challenge_token: str,
        ip_address: Optional[str] = None,
        user_agent: Optional[str] = None,
    ) -> dict:
        """
        Resend a fresh OTP for an existing active challenge token.
        Limits resends to a maximum of 3 times.
        """
        challenge = db.query(OTPChallenge).filter(OTPChallenge.challenge_token == challenge_token).first()
        if not challenge:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Challenge not found.")

        user = db.query(User).filter(User.user_id == challenge.user_id).first()
        if not user or not user.is_active:
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User account inactive.")

        if challenge.is_used:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="This verification challenge is no longer active. Please restart your login.",
            )

        if challenge.resend_count >= 3:
            challenge.is_used = True
            db.commit()
            cls.record_audit_log(
                db,
                event_type="OTP_RESEND_EXCEEDED",
                status="BLOCKED",
                email=user.email,
                user_id=user.user_id,
                details="Maximum resend attempts (3) exceeded.",
                ip_address=ip_address,
                user_agent=user_agent,
            )
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Maximum resend attempts reached. Please restart your login.",
            )

        # Generate fresh OTP and update challenge
        otp = generate_otp()
        otp_salt = secrets.token_hex(16)
        challenge.otp_hash = hash_otp(otp, otp_salt)
        challenge.otp_salt = otp_salt
        challenge.expires_at = datetime.now(timezone.utc) + timedelta(minutes=5)
        challenge.attempts = 0
        challenge.resend_count += 1
        db.commit()

        try:
            email_service.send_otp_email(user.email, otp, purpose=challenge.purpose)
        except EmailDeliveryError:
            challenge.is_used = True
            db.commit()
            cls.record_audit_log(
                db,
                event_type="OTP_DELIVERY_FAILED",
                status="FAILURE",
                email=user.email,
                user_id=user.user_id,
                details=f"Failed to resend OTP email for challenge {challenge.challenge_id}.",
                ip_address=ip_address,
                user_agent=user_agent,
            )
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Unable to deliver verification code. Please try again later.",
            )

        cls.record_audit_log(
            db,
            event_type="OTP_RESENT",
            status="SUCCESS",
            email=user.email,
            user_id=user.user_id,
            details=f"Fresh OTP resent ({challenge.resend_count}/3).",
            ip_address=ip_address,
            user_agent=user_agent,
        )

        return {
            "status": "OTP_RESENT",
            "challenge_token": challenge.challenge_token,
            "masked_email": mask_email(user.email),
            "expires_in_seconds": 300,
            "message": "A fresh two-factor verification code has been dispatched.",
        }

    @classmethod
    def logout(
        cls,
        db: Session,
        session_token: str,
        ip_address: Optional[str] = None,
        user_agent: Optional[str] = None,
    ) -> dict:
        """
        Explicit Logout:
        Immediately revokes the server-side session token in PostgreSQL.
        Subsequent requests using this token will be rejected with 401.
        """
        token_hash = hash_token(session_token)
        session = db.query(UserSession).filter(UserSession.session_token_hash == token_hash).first()

        if session:
            session.is_revoked = True
            db.commit()
            user = db.query(User).filter(User.user_id == session.user_id).first()
            cls.record_audit_log(
                db,
                event_type="SESSION_REVOKED_LOGOUT",
                status="SUCCESS",
                email=user.email if user else None,
                user_id=session.user_id,
                details=f"Session {session.session_id} explicitly terminated and revoked.",
                ip_address=ip_address,
                user_agent=user_agent,
            )

        return {"message": "Session successfully terminated and revoked."}

    @classmethod
    def request_password_reset(
        cls,
        db: Session,
        email: str,
        ip_address: Optional[str] = None,
        user_agent: Optional[str] = None,
    ) -> dict:
        """
        Initiate password reset: Dispatches a 2FA OTP to registered email.
        """
        email_clean = email.strip().lower()
        user = db.query(User).filter(User.email == email_clean).first()

        # Always return success message to prevent user enumeration
        if not user or not user.is_active:
            return {
                "status": "RESET_OTP_DISPATCHED",
                "challenge_token": generate_token(32),
                "message": "If the email is registered, a password reset verification code has been sent.",
            }

        # Invalidate previous password reset challenges
        db.query(OTPChallenge).filter(
            OTPChallenge.user_id == user.user_id,
            OTPChallenge.purpose == "PASSWORD_RESET",
            OTPChallenge.is_used == False,
        ).update({"is_used": True})
        db.commit()

        otp = generate_otp()
        otp_salt = secrets.token_hex(16)
        challenge_token = generate_token(32)

        challenge = OTPChallenge(
            challenge_id=f"OTP-RST-{secrets.token_hex(8).upper()}",
            user_id=user.user_id,
            challenge_token=challenge_token,
            otp_hash=hash_otp(otp, otp_salt),
            otp_salt=otp_salt,
            purpose="PASSWORD_RESET",
            expires_at=datetime.now(timezone.utc) + timedelta(minutes=5),
            is_used=False,
            attempts=0,
            resend_count=0,
            created_at=datetime.now(timezone.utc),
        )
        db.add(challenge)
        db.commit()

        try:
            email_service.send_otp_email(user.email, otp, purpose="PASSWORD_RESET")
        except EmailDeliveryError:
            challenge.is_used = True
            db.commit()
            cls.record_audit_log(
                db,
                event_type="OTP_DELIVERY_FAILED",
                status="FAILURE",
                email=user.email,
                user_id=user.user_id,
                details=f"Failed to deliver password reset OTP email for challenge {challenge.challenge_id}.",
                ip_address=ip_address,
                user_agent=user_agent,
            )
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Unable to deliver verification code. Please try again later.",
            )

        cls.record_audit_log(
            db,
            event_type="PASSWORD_RESET_REQUESTED",
            status="SUCCESS",
            email=user.email,
            user_id=user.user_id,
            details="Password reset 2FA OTP dispatched.",
            ip_address=ip_address,
            user_agent=user_agent,
        )

        return {
            "status": "RESET_OTP_DISPATCHED",
            "challenge_token": challenge_token,
            "message": "A password reset verification code has been sent to your registered email.",
        }

    @classmethod
    def confirm_password_reset(
        cls,
        db: Session,
        challenge_token: str,
        otp: str,
        new_password: str,
        ip_address: Optional[str] = None,
        user_agent: Optional[str] = None,
    ) -> dict:
        """
        Complete password reset:
        Requires valid 2FA OTP verification before password update.
        Revokes all existing sessions.
        DOES NOT log user in: user must complete standard two-factor login.
        """
        challenge = db.query(OTPChallenge).filter(
            OTPChallenge.challenge_token == challenge_token,
            OTPChallenge.purpose == "PASSWORD_RESET",
        ).first()

        if not challenge or challenge.is_used:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid or expired reset challenge. Please request a new password reset.",
            )

        user = db.query(User).filter(User.user_id == challenge.user_id).first()
        if not user or not user.is_active:
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User account inactive.")

        if datetime.now(timezone.utc) > challenge.expires_at:
            challenge.is_used = True
            db.commit()
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Password reset verification code has expired (5-minute limit).",
            )

        if not verify_otp_hash(otp, challenge.otp_hash, challenge.otp_salt):
            challenge.attempts += 1
            db.commit()
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid verification code for password reset.",
            )

        # Mark challenge as used
        challenge.is_used = True

        # Update password hash and salt
        hashed_pw, salt = hash_password(new_password)
        user.hashed_password = hashed_pw
        user.password_salt = salt
        user.updated_at = datetime.now(timezone.utc)

        # Revoke all existing sessions for this user across all devices
        db.query(UserSession).filter(
            UserSession.user_id == user.user_id,
            UserSession.is_revoked == False,
        ).update({"is_revoked": True})

        db.commit()

        cls.record_audit_log(
            db,
            event_type="PASSWORD_RESET_SUCCESS",
            status="SUCCESS",
            email=user.email,
            user_id=user.user_id,
            details="Password successfully changed via 2FA verification. All active sessions revoked.",
            ip_address=ip_address,
            user_agent=user_agent,
        )

        return {
            "status": "PASSWORD_RESET_COMPLETED",
            "message": "Password updated successfully. Please log in with your new credentials and complete 2FA verification.",
        }

    @classmethod
    def get_user_from_session_token(cls, db: Session, session_token: str) -> Optional[User]:
        """Validate an active session token and return user if unrevoked and unexpired."""
        token_hash = hash_token(session_token)
        session = db.query(UserSession).filter(UserSession.session_token_hash == token_hash).first()

        if not session or session.is_revoked:
            return None

        now_utc = datetime.now(timezone.utc)
        if now_utc > session.expires_at:
            # Auto-mark expired session as revoked
            session.is_revoked = True
            db.commit()
            return None

        user = db.query(User).filter(User.user_id == session.user_id).first()
        if not user or not user.is_active:
            return None

        return user

