"""
Authentication, RBAC & Database Dependencies for TraceX Sentinel 2.0.
"""

from typing import Callable, Optional
from fastapi import Depends, Header, HTTPException, Request, status
from sqlalchemy.orm import Session

from backend.services.auth_service import AuthService
from database.connection import get_db
from database.models import User


def get_current_active_user(
    request: Request,
    authorization: Optional[str] = Header(None),
    db: Session = Depends(get_db),
) -> User:
    """
    Enforces active, authenticated session on all protected APIs.
    Rejects missing, expired, or revoked sessions with 401 Unauthorized.
    """
    client_ip = request.client.host if request.client else None
    user_agent = request.headers.get("user-agent")

    if not authorization or not authorization.startswith("Bearer "):
        AuthService.record_audit_log(
            db,
            event_type="UNAUTHORIZED_ACCESS_BLOCKED",
            status="BLOCKED",
            details=f"Missing or malformed Authorization header on {request.method} {request.url.path}.",
            ip_address=client_ip,
            user_agent=user_agent,
        )
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication credentials required. Please complete two-factor login.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    session_token = authorization.split(" ", 1)[1].strip()
    user = AuthService.get_user_from_session_token(db, session_token)

    if not user:
        AuthService.record_audit_log(
            db,
            event_type="UNAUTHORIZED_ACCESS_BLOCKED",
            status="BLOCKED",
            details=f"Revoked or expired session token rejected on {request.method} {request.url.path}.",
            ip_address=client_ip,
            user_agent=user_agent,
        )
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Session has expired or was revoked. Complete two-factor re-authentication.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    return user


def require_roles(*allowed_roles: str) -> Callable[[Request, User, Session], User]:
    """
    Reusable FastAPI RBAC dependency enforcing that current_user.role
    matches one of allowed_roles (case-insensitive).
    Logs and rejects unauthorized role access with 403 Forbidden.
    """
    normalized_allowed = {r.strip().upper() for r in allowed_roles}

    def _role_checker(
        request: Request,
        current_user: User = Depends(get_current_active_user),
        db: Session = Depends(get_db),
    ) -> User:
        user_role = (current_user.role or "").strip().upper()
        if user_role not in normalized_allowed:
            client_ip = request.client.host if request.client else None
            user_agent = request.headers.get("user-agent")
            AuthService.record_audit_log(
                db,
                event_type="FORBIDDEN_ROLE_ACCESS",
                status="BLOCKED",
                email=current_user.email,
                user_id=current_user.user_id,
                details=f"Role '{user_role}' denied access to {request.method} {request.url.path}.",
                ip_address=client_ip,
                user_agent=user_agent,
            )
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Insufficient permissions for this resource.",
            )
        return current_user

    return _role_checker
