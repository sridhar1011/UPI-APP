from datetime import datetime, timezone
from decimal import Decimal
import uuid
import pytest
from pydantic import ValidationError

from app.models import Payment, User
from app.schemas import PaymentCreateIn, RegisterIn
from app.services.receipt_service import generate_payment_receipt_pdf


def test_payment_create_schema_validation_and_phone_normalization() -> None:
    valid = PaymentCreateIn(
        amount_rupees=Decimal("249.50"),
        description="Consulting invoice",
        customer_phone="9876543210",
    )
    assert valid.amount_rupees == Decimal("249.50")
    assert valid.customer_phone == "+919876543210"

    with pytest.raises(ValidationError):
        PaymentCreateIn(amount_rupees=Decimal("0.50"), description="Too low")

    with pytest.raises(ValidationError):
        PaymentCreateIn(amount_rupees=Decimal("10.123"), description="Too many decimals")

    with pytest.raises(ValidationError):
        PaymentCreateIn(amount_rupees=Decimal("100001.00"), description="Over UPI limit")


def test_register_schema_phone_validation() -> None:
    reg = RegisterIn(
        full_name="  Meera Iyer  ",
        email="meera@example.com",
        phone="9123456789",
        password="StrongPassword!123",
    )
    assert reg.full_name == "Meera Iyer"
    assert reg.phone == "+919123456789"


def test_pdf_receipt_generation() -> None:
    owner = User(
        id=uuid.uuid4(),
        role_id=uuid.uuid4(),
        email="merchant@example.com",
        full_name="Merchant One",
        business_name="Merchant One Pvt Ltd",
        password_hash="x",
    )
    payment = Payment(
        id=uuid.uuid4(),
        user_id=owner.id,
        idempotency_key="idem-12345678",
        amount_paise=150000,
        refunded_paise=0,
        currency="INR",
        description="Annual subscription",
        customer_name="Rohan Verma",
        provider="razorpay",
        provider_link_id="plink_test123",
        provider_payment_id="pay_test456",
        provider_reference="ref_test789",
        status="paid",
        paid_at=datetime.now(timezone.utc),
        updated_at=datetime.now(timezone.utc),
    )
    pdf_bytes = generate_payment_receipt_pdf(payment, owner)
    assert pdf_bytes.startswith(b"%PDF-")
    assert len(pdf_bytes) > 500
