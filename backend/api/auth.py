"""
Authentication & Two-Factor Identity Verification Endpoints.
"""

from typing import List, Optional
from fastapi import APIRouter, Depends, Header, HTTPException, Query, Request, status
from sqlalchemy.orm import Session

from backend.api.deps import get_current_active_user, require_roles
from backend.schemas.auth import (
    LoginCredentialsRequest,
    LoginCredentialsResponse,
    PasswordResetConfirmRequest,
    PasswordResetRequest,
    ResendOTPRequest,
    ResendOTPResponse,
    SecurityAuditLogResponse,
    UserResponse,
    VerifyOTPRequest,
    VerifyOTPResponse,
)
from backend.services.auth_service import AuthService
from database.connection import get_db
from database.models import SecurityAuditLog, User

router = APIRouter(prefix="/auth", tags=["Authentication & Identity Verification"])


@router.post("/login", response_model=LoginCredentialsResponse)
def login_step_one(
    req: LoginCredentialsRequest,
    request: Request,
    db: Session = Depends(get_db),
):
    """
    Step 1 of Every-Login Authentication.
    Validates primary credentials (email/password) and issues a 2FA OTP challenge.
    Does NOT issue an authenticated session token.
    """
    client_ip = request.client.host if request.client else None
    user_agent = request.headers.get("user-agent")

    res = AuthService.login_credentials(
        db=db,
        email=req.email,
        password=req.password,
        ip_address=client_ip,
        user_agent=user_agent,
    )
    return res


@router.post("/verify-otp", response_model=VerifyOTPResponse)
def login_step_two(
    req: VerifyOTPRequest,
    request: Request,
    db: Session = Depends(get_db),
):
    """
    Step 2 of Every-Login Authentication.
    Validates single-use 6-digit OTP within 5-minute window.
    Issues authenticated session token ONLY upon successful verification.
    """
    client_ip = request.client.host if request.client else None
    user_agent = request.headers.get("user-agent")

    res = AuthService.verify_otp(
        db=db,
        challenge_token=req.challenge_token,
        candidate_otp=req.otp,
        remember_me=req.remember_me,
        ip_address=client_ip,
        user_agent=user_agent,
    )
    return res


@router.post("/resend-otp", response_model=ResendOTPResponse)
def resend_otp_code(
    req: ResendOTPRequest,
    request: Request,
    db: Session = Depends(get_db),
):
    """
    Dispatches a fresh OTP for an active challenge token (max 3 resends).
    """
    client_ip = request.client.host if request.client else None
    user_agent = request.headers.get("user-agent")

    res = AuthService.resend_otp(
        db=db,
        challenge_token=req.challenge_token,
        ip_address=client_ip,
        user_agent=user_agent,
    )
    return res


@router.post("/logout")
def logout(
    request: Request,
    authorization: Optional[str] = Header(None),
    current_user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db),
):
    """
    Revokes the current server-side authenticated session immediately in PostgreSQL.
    """
    client_ip = request.client.host if request.client else None
    user_agent = request.headers.get("user-agent")
    session_token = authorization.split(" ", 1)[1].strip() if authorization else ""

    return AuthService.logout(
        db=db,
        session_token=session_token,
        ip_address=client_ip,
        user_agent=user_agent,
    )


@router.get("/me", response_model=UserResponse)
def get_current_user_profile(
    current_user: User = Depends(get_current_active_user),
):
    """
    Returns profile of current authenticated user. Revalidates session on every request.
    """
    return current_user


@router.post("/password-reset/request")
def password_reset_request(
    req: PasswordResetRequest,
    request: Request,
    db: Session = Depends(get_db),
):
    """
    Dispatches a password reset 2FA OTP to registered email.
    """
    client_ip = request.client.host if request.client else None
    user_agent = request.headers.get("user-agent")

    return AuthService.request_password_reset(
        db=db,
        email=req.email,
        ip_address=client_ip,
        user_agent=user_agent,
    )


@router.post("/password-reset/confirm")
def password_reset_confirm(
    req: PasswordResetConfirmRequest,
    request: Request,
    db: Session = Depends(get_db),
):
    """
    Verifies 2FA OTP and updates password.
    Revokes existing sessions.
    Requires user to complete fresh two-factor login afterwards.
    """
    client_ip = request.client.host if request.client else None
    user_agent = request.headers.get("user-agent")

    return AuthService.confirm_password_reset(
        db=db,
        challenge_token=req.challenge_token,
        otp=req.otp,
        new_password=req.new_password,
        ip_address=client_ip,
        user_agent=user_agent,
    )


@router.get("/audit-logs", response_model=List[SecurityAuditLogResponse])
def get_security_audit_logs(
    limit: int = Query(default=50, ge=1, le=500),
    skip: int = Query(default=0, ge=0),
    current_user: User = Depends(require_roles("ADMIN", "SUPER_ADMIN")),
    db: Session = Depends(get_db),
):
    """
    Retrieves immutable security audit logs for administrative compliance review.
    Restricted to ADMIN and SUPER_ADMIN roles.
    """
    logs = (
        db.query(SecurityAuditLog)
        .order_by(SecurityAuditLog.timestamp.desc())
        .offset(skip)
        .limit(limit)
        .all()
    )
    return logs

