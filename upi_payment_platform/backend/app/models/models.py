from datetime import datetime
import uuid
from typing import Any, TypeVar
from pydantic import BaseModel, Field
from ..core.security import now_utc

T = TypeVar("T", bound="MongoModel")


def _serialize_mongo_value(value: Any) -> Any:
    if isinstance(value, uuid.UUID):
        return str(value)
    if isinstance(value, dict):
        return {k: _serialize_mongo_value(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_serialize_mongo_value(v) for v in value]
    return value


class MongoModel(BaseModel):
    """Base Pydantic document model with UUID string `_id` mapping for MongoDB."""

    id: uuid.UUID = Field(default_factory=uuid.uuid4)

    def to_mongo(self) -> dict[str, Any]:
        raw = self.model_dump()
        doc_id = raw.pop("id")
        doc = {"_id": str(doc_id)}
        for key, value in raw.items():
            doc[key] = _serialize_mongo_value(value)
        return doc

    @classmethod
    def from_mongo(cls: type[T], doc: dict[str, Any]) -> T:
        payload = dict(doc)
        if "_id" in payload and "id" not in payload:
            payload["id"] = payload.pop("_id")
        else:
            payload.pop("_id", None)
        return cls.model_validate(payload)


class Role(MongoModel):
    name: str
    description: str = ""
    permissions: list[str] = Field(default_factory=list)
    created_at: datetime = Field(default_factory=now_utc)


class User(MongoModel):
    role_id: uuid.UUID
    email: str
    full_name: str
    phone: str | None = None
    business_name: str | None = None
    password_hash: str

    is_active: bool = True
    is_email_verified: bool = False

    email_verification_token_hash: str | None = None
    email_verification_expires_at: datetime | None = None

    password_reset_token_hash: str | None = None
    password_reset_expires_at: datetime | None = None

    failed_login_attempts: int = 0
    locked_until: datetime | None = None
    last_login_at: datetime | None = None

    created_at: datetime = Field(default_factory=now_utc)
    updated_at: datetime = Field(default_factory=now_utc)

    # Optional hydrated relation used by dependencies and auth helpers (never persisted in MongoDB)
    role_name: str | None = Field(default=None, exclude=True)


class RefreshToken(MongoModel):
    user_id: uuid.UUID
    token_hash: str
    family_id: uuid.UUID
    replaced_by_token_id: uuid.UUID | None = None
    is_revoked: bool = False
    expires_at: datetime
    ip_address: str | None = None
    user_agent: str | None = None
    created_at: datetime = Field(default_factory=now_utc)


class Payment(MongoModel):
    user_id: uuid.UUID
    idempotency_key: str
    amount_paise: int
    refunded_paise: int = 0
    currency: str = "INR"
    description: str

    customer_name: str | None = None
    customer_email: str | None = None
    customer_phone: str | None = None
    upi_only: bool = False

    provider: str = "razorpay"
    provider_link_id: str | None = None
    provider_payment_id: str | None = None
    provider_qr_id: str | None = None
    provider_reference: str

    payment_url: str | None = None
    qr_image_url: str | None = None
    status: str = "created"
    failure_reason: str | None = None

    expires_at: datetime | None = None
    paid_at: datetime | None = None
    created_at: datetime = Field(default_factory=now_utc)
    updated_at: datetime = Field(default_factory=now_utc)


class PaymentEvent(MongoModel):
    provider_event_id: str
    payment_id: uuid.UUID | None = None
    event_type: str
    source: str = "webhook"
    payload_summary: dict[str, Any] = Field(default_factory=dict)
    received_at: datetime = Field(default_factory=now_utc)


class Refund(MongoModel):
    payment_id: uuid.UUID
    initiated_by_user_id: uuid.UUID
    idempotency_key: str
    provider_refund_id: str | None = None
    amount_paise: int
    reason: str
    status: str = "pending"
    failure_reason: str | None = None
    created_at: datetime = Field(default_factory=now_utc)
    updated_at: datetime = Field(default_factory=now_utc)


class AuditLog(MongoModel):
    actor_user_id: uuid.UUID | None = None
    action: str
    resource_type: str
    resource_id: str | None = None
    ip_address: str | None = None
    user_agent: str | None = None
    request_id: str | None = None
    details: dict[str, Any] = Field(default_factory=dict)
    created_at: datetime = Field(default_factory=now_utc)
