"""
Pydantic schemas for Transaction API.

Pydantic schemas ka kaam hai:
- Request body ka data validate karna (POST ke liye)
- Response data ko JSON mein convert karna
- SQLAlchemy ORM models se alag rakha hai — clean separation of concerns.
"""

from datetime import datetime, timezone
from decimal import Decimal
from typing import Any

from pydantic import BaseModel, Field, field_validator


class TransactionCreate(BaseModel):
    """
    Schema for POST /transactions request body.
    Yeh woh data hai jo client hume bhejta hai.
    """

    transaction_id: str = Field(
        ...,
        min_length=1,
        max_length=100,
        description="Unique transaction identifier",
        examples=["TXN-2024-001"]
    )
    sender_id: str = Field(
        ...,
        min_length=1,
        max_length=100,
        description="Sender account / entity ID",
        examples=["ACC-SENDER-001"]
    )
    receiver_id: str = Field(
        ...,
        min_length=1,
        max_length=100,
        description="Receiver account / entity ID",
        examples=["ACC-RECEIVER-002"]
    )
    amount: Decimal = Field(
        ...,
        gt=0,
        decimal_places=2,
        description="Transaction amount (must be positive)",
        examples=[5000.00]
    )
    currency: str = Field(
        ...,
        min_length=3,
        max_length=10,
        description="Currency code, e.g. INR, USD",
        examples=["INR"]
    )
    timestamp: datetime = Field(
        ...,
        description="Transaction timestamp (ISO 8601 with timezone)",
        examples=["2024-01-15T10:30:00+05:30"]
    )
    payment_type: str = Field(
        ...,
        min_length=1,
        max_length=50,
        description="Payment method type",
        examples=["NEFT"]
    )

    @field_validator("timestamp", mode="before")
    @classmethod
    def ensure_utc_timestamp(cls, v: Any) -> datetime:
        if isinstance(v, str):
            import dateutil.parser
            dt = dateutil.parser.parse(v)
            if dt.tzinfo is None:
                return dt.replace(tzinfo=timezone.utc)
            return dt.astimezone(timezone.utc)
        if isinstance(v, datetime):
            if v.tzinfo is None:
                return v.replace(tzinfo=timezone.utc)
            return v.astimezone(timezone.utc)
        return v

    @field_validator("currency")
    @classmethod
    def currency_must_be_uppercase(cls, v: str) -> str:
        return v.upper()

    @field_validator("payment_type")
    @classmethod
    def payment_type_must_be_uppercase(cls, v: str) -> str:
        return v.upper()


class TransactionResponse(BaseModel):
    """
    Schema for API responses — yeh data client ko wapas milta hai.
    orm_mode (from_attributes) se SQLAlchemy model directly convert ho jaata hai.
    """

    transaction_id: str
    sender_id: str
    receiver_id: str
    amount: Decimal
    currency: str
    timestamp: datetime
    payment_type: str

    model_config = {"from_attributes": True}


class DeleteResponse(BaseModel):
    """Simple success response for DELETE endpoint."""

    message: str
    transaction_id: str

