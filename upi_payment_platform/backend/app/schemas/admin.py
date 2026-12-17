from datetime import datetime
from typing import Literal
import uuid
from pydantic import BaseModel, ConfigDict, EmailStr
from .payment import PaymentOut, RefundOut


class DailyVolumePoint(BaseModel):
    date: str
    total_count: int
    paid_count: int
    paid_amount_paise: int


class DashboardStatsOut(BaseModel):
    total_users: int
    active_users: int
    verified_users: int
    total_payments: int
    paid_payments: int
    pending_payments: int
    failed_payments: int
    expired_payments: int
    refunded_payments: int
    gross_collected_paise: int
    total_refunded_paise: int
    net_collected_paise: int
    daily_volume: list[DailyVolumePoint]
    recent_payments: list[PaymentOut]


class AdminUserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    email: EmailStr
    full_name: str
    phone: str | None = None
    business_name: str | None = None
    role: str
    is_active: bool
    is_email_verified: bool
    failed_login_attempts: int
    locked_until: datetime | None = None
    last_login_at: datetime | None = None
    created_at: datetime


class AdminUserUpdateIn(BaseModel):
    role: Literal["customer", "support", "admin"] | None = None
    is_active: bool | None = None
    unlock_account: bool = False


class AdminUsersListOut(BaseModel):
    items: list[AdminUserOut]
    total: int
    page: int
    page_size: int


class AdminPaymentsListOut(BaseModel):
    items: list[PaymentOut]
    total: int
    page: int
    page_size: int


class AdminRefundsListOut(BaseModel):
    items: list[RefundOut]
    total: int
    page: int
    page_size: int


class AuditLogOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    actor_user_id: uuid.UUID | None = None
    action: str
    resource_type: str
    resource_id: str | None = None
    ip_address: str | None = None
    request_id: str | None = None
    details: dict
    created_at: datetime


class AuditLogsListOut(BaseModel):
    items: list[AuditLogOut]
    total: int
    page: int
    page_size: int
