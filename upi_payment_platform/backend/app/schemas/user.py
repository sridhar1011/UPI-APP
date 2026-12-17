from datetime import datetime
import uuid
from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator
from ..core.security import validate_password_complexity
from .auth import _normalize_indian_phone


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    email: EmailStr
    full_name: str
    phone: str | None = None
    business_name: str | None = None
    role: str
    is_active: bool
    is_email_verified: bool
    last_login_at: datetime | None = None
    created_at: datetime


class UserUpdateIn(BaseModel):
    full_name: str | None = Field(default=None, min_length=2, max_length=120)
    phone: str | None = Field(default=None, max_length=20)
    business_name: str | None = Field(default=None, max_length=150)

    @field_validator("full_name")
    @classmethod
    def clean_name(cls, v: str | None) -> str | None:
        return v.strip() if v is not None else None

    @field_validator("phone")
    @classmethod
    def check_phone(cls, v: str | None) -> str | None:
        return _normalize_indian_phone(v)


class ChangePasswordIn(BaseModel):
    current_password: str = Field(min_length=1, max_length=128)
    new_password: str = Field(min_length=12, max_length=128)

    @field_validator("new_password")
    @classmethod
    def check_password(cls, v: str) -> str:
        return validate_password_complexity(v)
