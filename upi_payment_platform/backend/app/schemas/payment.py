from datetime import datetime
from decimal import Decimal
from typing import Literal
import uuid
from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator
from .auth import _normalize_indian_phone


class PaymentCreateIn(BaseModel):
    amount_rupees: Decimal = Field(gt=Decimal("0"), le=Decimal("100000.00"))
    description: str = Field(min_length=3, max_length=250)
    customer_name: str | None = Field(default=None, max_length=120)
    customer_email: EmailStr | None = None
    customer_phone: str | None = Field(default=None, max_length=20)
    upi_only: bool | None = None
    generate_provider_qr: bool = False
    expires_in_minutes: int | None = Field(default=None, ge=15, le=43200)
    idempotency_key: str | None = Field(default=None, min_length=8, max_length=128)

    @field_validator("amount_rupees")
    @classmethod
    def check_amount_precision(cls, v: Decimal) -> Decimal:
        normalized = v.quantize(Decimal("0.01"))
        if normalized != v:
            raise ValueError("Amount supports at most 2 decimal places (paise precision).")
        if normalized < Decimal("1.00"):
            raise ValueError("Minimum payment amount is ₹1.00.")
        return normalized

    @field_validator("description")
    @classmethod
    def clean_description(cls, v: str) -> str:
        cleaned = v.strip()
        if len(cleaned) < 3:
            raise ValueError("Description must be at least 3 characters.")
        return cleaned

    @field_validator("customer_phone")
    @classmethod
    def check_customer_phone(cls, v: str | None) -> str | None:
        return _normalize_indian_phone(v)


class PaymentEventOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    provider_event_id: str
    event_type: str
    source: str
    payload_summary: dict
    received_at: datetime


class RefundOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    payment_id: uuid.UUID
    initiated_by_user_id: uuid.UUID
    provider_refund_id: str | None = None
    amount_paise: int
    reason: str
    status: str
    failure_reason: str | None = None
    created_at: datetime
    updated_at: datetime


class PaymentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    user_id: uuid.UUID
    amount_paise: int
    refunded_paise: int
    currency: str
    description: str
    customer_name: str | None = None
    customer_email: str | None = None
    customer_phone: str | None = None
    upi_only: bool
    provider: str
    provider_link_id: str | None = None
    provider_payment_id: str | None = None
    provider_qr_id: str | None = None
    provider_reference: str
    payment_url: str | None = None
    qr_image_url: str | None = None
    status: str
    failure_reason: str | None = None
    expires_at: datetime | None = None
    paid_at: datetime | None = None
    created_at: datetime
    updated_at: datetime


class PaymentDetailOut(PaymentOut):
    events: list[PaymentEventOut] = []
    refunds: list[RefundOut] = []


class PaymentHistoryOut(BaseModel):
    items: list[PaymentOut]
    total: int
    page: int
    page_size: int


class RefundCreateIn(BaseModel):
    amount_rupees: Decimal | None = Field(default=None, gt=Decimal("0"), le=Decimal("100000.00"))
    reason: str = Field(min_length=3, max_length=255)
    speed: Literal["normal", "optimum"] = "optimum"
    idempotency_key: str | None = Field(default=None, min_length=8, max_length=128)

    @field_validator("amount_rupees")
    @classmethod
    def check_refund_precision(cls, v: Decimal | None) -> Decimal | None:
        if v is None:
            return None
        normalized = v.quantize(Decimal("0.01"))
        if normalized != v:
            raise ValueError("Refund amount supports at most 2 decimal places.")
        return normalized

    @field_validator("reason")
    @classmethod
    def clean_reason(cls, v: str) -> str:
        return v.strip()
