from sqlalchemy import Column, String, Numeric, DateTime, Float, Boolean, Text, Integer, ForeignKey
from sqlalchemy.orm import declarative_base, relationship
from sqlalchemy.sql import func

Base = declarative_base()


class Transaction(Base):
    __tablename__ = "transactions"

    transaction_id = Column(String(100), primary_key=True)
    sender_id = Column(String(100), nullable=False, index=True)
    receiver_id = Column(String(100), nullable=False, index=True)
    amount = Column(Numeric(18, 2), nullable=False)
    currency = Column(String(10), nullable=False)
    timestamp = Column(DateTime(timezone=True), nullable=False, index=True)
    payment_type = Column(String(50), nullable=False)


class Alert(Base):
    """
    AML Alert generated when transaction risk score exceeds threshold.
    """
    __tablename__ = "alerts"

    alert_id = Column(String(100), primary_key=True)
    transaction_id = Column(String(100), nullable=False, index=True)
    risk_score = Column(Float, nullable=False, index=True)
    risk_category = Column(String(20), nullable=False, index=True)  # LOW, MEDIUM, HIGH, CRITICAL
    alert_triggered = Column(Boolean, nullable=False, default=False)
    reasons = Column(Text, nullable=False)  # JSON-encoded top contributing risk factors
    timestamp = Column(DateTime(timezone=True), nullable=False, index=True)
    review_status = Column(String(20), nullable=False, default="PENDING", index=True)  # PENDING, REVIEWED, ESCALATED, DISMISSED
    model_version = Column(String(50), nullable=False, default="lightgbm_aml_v1")


class InvestigationNote(Base):
    """
    Persistent analyst investigation notes associated with compliance alerts / cases.
    """
    __tablename__ = "investigation_notes"

    note_id = Column(String(100), primary_key=True)
    alert_id = Column(String(100), nullable=False, index=True)
    transaction_id = Column(String(100), nullable=False, index=True)
    content = Column(Text, nullable=False)
    created_at = Column(DateTime(timezone=True), nullable=False, index=True)
    updated_at = Column(DateTime(timezone=True), nullable=False)
    author = Column(String(100), nullable=False, default="Compliance Officer")


class User(Base):
    """
    System users / Compliance officers / Administrators.
    """
    __tablename__ = "users"

    user_id = Column(String(100), primary_key=True)
    email = Column(String(255), unique=True, nullable=False, index=True)
    hashed_password = Column(String(255), nullable=False)
    password_salt = Column(String(64), nullable=False)
    full_name = Column(String(150), nullable=False)
    role = Column(String(50), nullable=False, default="ADMIN")  # SUPER_ADMIN, ADMIN, ANALYST
    is_active = Column(Boolean, nullable=False, default=True)
    failed_login_attempts = Column(Integer, nullable=False, default=0)
    locked_until = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), nullable=False, server_default=func.now())
    updated_at = Column(DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now())


class OTPChallenge(Base):
    """
    Every-login two-factor authentication challenges. Single-use, 5-minute expiration.
    Raw OTP is NEVER stored in database; only SHA-256(OTP + salt) is persisted.
    """
    __tablename__ = "otp_challenges"

    challenge_id = Column(String(100), primary_key=True)
    user_id = Column(String(100), nullable=False, index=True)
    challenge_token = Column(String(100), unique=True, nullable=False, index=True)
    otp_hash = Column(String(255), nullable=False)
    otp_salt = Column(String(64), nullable=False)
    purpose = Column(String(50), nullable=False, default="LOGIN")  # LOGIN, PASSWORD_RESET
    expires_at = Column(DateTime(timezone=True), nullable=False, index=True)
    is_used = Column(Boolean, nullable=False, default=False, index=True)
    attempts = Column(Integer, nullable=False, default=0)  # Max 5 attempts
    resend_count = Column(Integer, nullable=False, default=0)  # Max 3 resends
    created_at = Column(DateTime(timezone=True), nullable=False, server_default=func.now())


class UserSession(Base):
    """
    Authenticated sessions created strictly AFTER two-factor OTP verification.
    """
    __tablename__ = "user_sessions"

    session_id = Column(String(100), primary_key=True)
    session_token_hash = Column(String(255), unique=True, nullable=False, index=True)
    user_id = Column(String(100), nullable=False, index=True)
    is_revoked = Column(Boolean, nullable=False, default=False, index=True)
    ip_address = Column(String(50), nullable=True)
    user_agent = Column(String(255), nullable=True)
    created_at = Column(DateTime(timezone=True), nullable=False, server_default=func.now())
    expires_at = Column(DateTime(timezone=True), nullable=False, index=True)


class SecurityAuditLog(Base):
    """
    Immutable security audit trail recording all authentication events, failures, and revocations.
    """
    __tablename__ = "security_audit_logs"

    log_id = Column(String(100), primary_key=True)
    user_id = Column(String(100), nullable=True, index=True)
    email = Column(String(255), nullable=True, index=True)
    event_type = Column(String(100), nullable=False, index=True)
    status = Column(String(50), nullable=False)  # SUCCESS, FAILURE, BLOCKED
    details = Column(Text, nullable=True)
    ip_address = Column(String(50), nullable=True)
    user_agent = Column(String(255), nullable=True)
    request_id = Column(String(100), nullable=True)
    previous_hash = Column(String(64), nullable=True)
    entry_hash = Column(String(64), nullable=True)
    timestamp = Column(DateTime(timezone=True), nullable=False, server_default=func.now(), index=True)

