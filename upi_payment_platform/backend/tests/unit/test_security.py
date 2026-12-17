import uuid
from datetime import timedelta
import jwt
import pytest
from fastapi import HTTPException

from app.core.config import settings
from app.core.logging_config import redact_sensitive_text
from app.core.security import (
    create_access_token,
    decode_access_token,
    hash_password,
    mask_email,
    mask_phone,
    now_utc,
    redact_dict,
    validate_password_complexity,
    verify_password,
)


def test_argon2_hashing_and_verification() -> None:
    hashed = hash_password("FintechSecret!2026")
    assert hashed.startswith("$argon2")
    assert verify_password("FintechSecret!2026", hashed) is True
    assert verify_password("WrongPassword!2026", hashed) is False
    assert verify_password("anything", "corrupted-hash") is False


@pytest.mark.parametrize(
    "weak_password",
    [
        "Short1!",
        "alllowercase123!",
        "ALLUPPERCASE123!",
        "NoDigitsHere!!",
        "NoSpecialChars123",
    ],
)
def test_password_complexity_rejects_weak_passwords(weak_password: str) -> None:
    with pytest.raises(ValueError):
        validate_password_complexity(weak_password)


def test_password_complexity_accepts_strong_password() -> None:
    valid = "StrongMerchant#2026"
    assert validate_password_complexity(valid) == valid


def test_jwt_access_token_roundtrip_and_rejection() -> None:
    uid = uuid.uuid4()
    token, ttl = create_access_token(uid, "customer", "user@example.com")
    assert ttl == settings.access_token_minutes * 60
    decoded = decode_access_token(token)
    assert decoded["sub"] == str(uid)
    assert decoded["role"] == "customer"
    assert decoded["type"] == "access"

    # Expired token must fail
    expired_token = jwt.encode(
        {
            "sub": str(uid),
            "role": "customer",
            "type": "access",
            "exp": int((now_utc() - timedelta(minutes=5)).timestamp()),
        },
        settings.secret_key,
        algorithm=settings.jwt_algorithm,
    )
    with pytest.raises(HTTPException) as exc:
        decode_access_token(expired_token)
    assert exc.value.status_code == 401

    # Wrong token type must fail
    wrong_type = jwt.encode(
        {
            "sub": str(uid),
            "role": "customer",
            "type": "refresh",
            "exp": int((now_utc() + timedelta(minutes=5)).timestamp()),
        },
        settings.secret_key,
        algorithm=settings.jwt_algorithm,
    )
    with pytest.raises(HTTPException):
        decode_access_token(wrong_type)


def test_sensitive_data_redaction_and_masking() -> None:
    raw = {
        "amount": 50000,
        "password": "my-secret-password",
        "nested": {"upi_pin": "1234", "otp": "999999", "safe": "ok"},
    }
    redacted = redact_dict(raw)
    assert redacted["amount"] == 50000
    assert redacted["password"] == "[REDACTED]"
    assert redacted["nested"]["upi_pin"] == "[REDACTED]"
    assert redacted["nested"]["otp"] == "[REDACTED]"
    assert redacted["nested"]["safe"] == "ok"

    log_line = "Authorization: Bearer abc.def.ghi key=rzp_test_1234567890"
    sanitized = redact_sensitive_text(log_line)
    assert "abc.def.ghi" not in sanitized
    assert "1234567890" not in sanitized

    assert mask_email("customer@example.com") == "cu***r@example.com"
    assert mask_phone("+919876543210").endswith("3210")
