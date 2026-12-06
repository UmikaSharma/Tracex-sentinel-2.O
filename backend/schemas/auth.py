"""
Pydantic Schemas for Authentication & Identity Verification.
"""

from datetime import datetime
from typing import Optional
from pydantic import BaseModel, Field, field_validator


class LoginCredentialsRequest(BaseModel):
    email: str = Field(..., description="Registered administrator email address")
    password: str = Field(..., min_length=1, description="Account password")
    remember_me: bool = Field(default=False, description="Extend session duration (does NOT bypass 2FA)")

    @field_validator("email")
    @classmethod
    def normalize_email(cls, v: str) -> str:
        v = v.strip().lower()
        if not v or "@" not in v:
            raise ValueError("A valid email address is required.")
        return v


class LoginCredentialsResponse(BaseModel):
    status: str = Field(default="OTP_REQUIRED", description="Authentication state")
    challenge_token: str = Field(..., description="Opaque token representing this 2FA challenge")
    masked_email: str = Field(..., description="Masked recipient email for UI verification")
    expires_in_seconds: int = Field(default=300, description="OTP validity duration in seconds (5 minutes)")
    message: str = Field(default="Two-factor verification code dispatched to registered email.")


class VerifyOTPRequest(BaseModel):
    challenge_token: str = Field(..., description="Challenge token issued during credential validation")
    otp: str = Field(..., min_length=6, max_length=6, description="6-digit numeric verification code")
    remember_me: bool = Field(default=False, description="Extend session duration")

    @field_validator("otp")
    @classmethod
    def validate_otp_format(cls, v: str) -> str:
        v = v.strip()
        if not v.isdigit() or len(v) != 6:
            raise ValueError("OTP must be exactly 6 digits.")
        return v


class UserResponse(BaseModel):
    user_id: str
    email: str
    full_name: str
    role: str
    is_active: bool

    class Config:
        from_attributes = True


class VerifyOTPResponse(BaseModel):
    status: str = Field(default="AUTHENTICATED")
    session_token: str = Field(..., description="Authenticated session bearer token")
    token_type: str = Field(default="Bearer")
    expires_at: datetime
    user: UserResponse


class ResendOTPRequest(BaseModel):
    challenge_token: str = Field(..., description="Existing challenge token to resend")


class ResendOTPResponse(BaseModel):
    status: str = Field(default="OTP_RESENT")
    challenge_token: str
    masked_email: str
    expires_in_seconds: int = 300
    message: str = "A fresh two-factor verification code has been dispatched."


class PasswordResetRequest(BaseModel):
    email: str = Field(..., description="Registered email address")

    @field_validator("email")
    @classmethod
    def normalize_email(cls, v: str) -> str:
        v = v.strip().lower()
        if not v or "@" not in v:
            raise ValueError("A valid email address is required.")
        return v


class PasswordResetConfirmRequest(BaseModel):
    challenge_token: str = Field(..., description="Challenge token from password reset request")
    otp: str = Field(..., min_length=6, max_length=6, description="6-digit verification code")
    new_password: str = Field(..., min_length=8, description="New strong password (min 8 characters)")

    @field_validator("otp")
    @classmethod
    def validate_otp_format(cls, v: str) -> str:
        v = v.strip()
        if not v.isdigit() or len(v) != 6:
            raise ValueError("OTP must be exactly 6 digits.")
        return v


class SecurityAuditLogResponse(BaseModel):
    log_id: str
    user_id: Optional[str]
    email: Optional[str]
    event_type: str
    status: str
    details: Optional[str]
    ip_address: Optional[str]
    user_agent: Optional[str]
    timestamp: datetime

    class Config:
        from_attributes = True

