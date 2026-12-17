from datetime import datetime
import re
import uuid
from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator
from ..core.security import validate_password_complexity


def _normalize_indian_phone(value: str | None) -> str | None:
    if value is None or not value.strip():
        return None
    cleaned = re.sub(r"[\s\-()]", "", value.strip())
    if re.fullmatch(r"[6-9]\d{9}", cleaned):
        return f"+91{cleaned}"
    if re.fullmatch(r"\+?[1-9]\d{9,14}", cleaned):
        return cleaned if cleaned.startswith("+") else f"+{cleaned}"
    raise ValueError("Enter a valid 10-digit Indian mobile number or E.164 phone number.")


class RegisterIn(BaseModel):
    full_name: str = Field(min_length=2, max_length=120)
    email: EmailStr
    phone: str | None = Field(default=None, max_length=20)
    business_name: str | None = Field(default=None, max_length=150)
    password: str = Field(min_length=12, max_length=128)

    @field_validator("full_name")
    @classmethod
    def clean_name(cls, v: str) -> str:
        return v.strip()

    @field_validator("phone")
    @classmethod
    def check_phone(cls, v: str | None) -> str | None:
        return _normalize_indian_phone(v)

    @field_validator("password")
    @classmethod
    def check_password(cls, v: str) -> str:
        return validate_password_complexity(v)


class RegisterOut(BaseModel):
    id: uuid.UUID
    email: EmailStr
    full_name: str
    is_email_verified: bool
    message: str


class LoginIn(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)


class UserSummaryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    email: EmailStr
    full_name: str
    phone: str | None = None
    business_name: str | None = None
    role: str
    is_active: bool
    is_email_verified: bool
    created_at: datetime


class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int
    user: UserSummaryOut


class ForgotPasswordIn(BaseModel):
    email: EmailStr


class ResetPasswordIn(BaseModel):
    token: str = Field(min_length=20, max_length=256)
    new_password: str = Field(min_length=12, max_length=128)

    @field_validator("new_password")
    @classmethod
    def check_password(cls, v: str) -> str:
        return validate_password_complexity(v)


class VerifyEmailIn(BaseModel):
    token: str = Field(min_length=20, max_length=256)


class ResendVerificationIn(BaseModel):
    email: EmailStr


class MessageOut(BaseModel):
    message: str
