
from sqlalchemy import Column, String, Numeric, DateTime, Float, Boolean, Text
from sqlalchemy.orm import declarative_base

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

