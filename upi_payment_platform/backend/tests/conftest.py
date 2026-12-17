import hashlib
import hmac
import json
import os
import uuid
from collections.abc import Generator
from datetime import datetime

os.environ["ENVIRONMENT"] = "test"
os.environ["SECRET_KEY"] = "test-secret-key-at-least-32-bytes-long-for-jwt"
os.environ["RAZORPAY_WEBHOOK_SECRET"] = "whsec_test_secret_12345"
os.environ["RATE_LIMIT_ENABLED"] = "false"
os.environ["MONGODB_DB_NAME"] = "upipay_test_lifespan"

import pytest
from fastapi.testclient import TestClient
from pymongo.database import Database

from app.core.database import build_mongo_client, ensure_indexes_and_validators, get_db
from app.core.security import create_access_token, hash_password
from app.main import create_app
from app.models import User
from app.services.email_service import clear_dev_outbox
from app.services.payment_provider import RazorpayClient, get_razorpay_client
from app.services.seed import ensure_default_roles


class FakeRazorpayClient(RazorpayClient):
    """Test double for Razorpay REST calls while preserving real HMAC signature verification."""

    def __init__(self) -> None:
        super().__init__(
            key_id="rzp_test_dummy",
            key_secret="rzp_test_secret_dummy",
            webhook_secret="whsec_test_secret_12345",
        )
        self.created_links: list[dict] = []
        self.created_qrs: list[dict] = []
        self.refunds_created: list[dict] = []
        self.remote_link_states: dict[str, dict] = {}

    def create_payment_link(
        self,
        *,
        local_payment_id: uuid.UUID,
        reference_id: str,
        amount_paise: int,
        description: str,
        customer_name: str | None = None,
        customer_email: str | None = None,
        customer_phone: str | None = None,
        upi_only: bool = False,
        expires_at: datetime | None = None,
    ) -> dict:
        link_id = f"plink_{uuid.uuid4().hex[:14]}"
        short_url = f"https://rzp.io/i/{uuid.uuid4().hex[:8]}"
        record = {
            "id": link_id,
            "reference_id": reference_id,
            "amount": amount_paise,
            "currency": "INR",
            "description": description,
            "short_url": short_url,
            "status": "created",
            "upi_link": upi_only,
            "payments": [],
        }
        self.created_links.append(record)
        self.remote_link_states[link_id] = record
        return record

    def create_upi_qr(
        self,
        *,
        local_payment_id: uuid.UUID,
        reference_id: str,
        amount_paise: int,
        description: str,
        expires_at: datetime | None = None,
    ) -> dict | None:
        qr_id = f"qr_{uuid.uuid4().hex[:14]}"
        record = {
            "id": qr_id,
            "type": "upi_qr",
            "payment_amount": amount_paise,
            "image_url": f"https://rzp.io/qr/{qr_id}.png",
        }
        self.created_qrs.append(record)
        return record

    def fetch_payment_link(self, provider_link_id: str) -> dict:
        return self.remote_link_states.get(
            provider_link_id,
            {"id": provider_link_id, "status": "created", "payments": []},
        )

    def create_refund(
        self,
        *,
        provider_payment_id: str,
        amount_paise: int,
        speed: str = "optimum",
        notes: dict[str, str] | None = None,
    ) -> dict:
        refund_id = f"rfnd_{uuid.uuid4().hex[:14]}"
        record = {
            "id": refund_id,
            "payment_id": provider_payment_id,
            "amount": amount_paise,
            "status": "processed",
            "speed_processed": speed,
        }
        self.refunds_created.append(record)
        return record


@pytest.fixture(scope="session", autouse=True)
def cleanup_lifespan_test_db() -> Generator[None, None, None]:
    yield
    client = build_mongo_client()
    client.drop_database(os.environ["MONGODB_DB_NAME"])
    client.close()


@pytest.fixture()
def db_session() -> Generator[Database, None, None]:
    client = build_mongo_client()
    test_db_name = f"upipay_test_{uuid.uuid4().hex[:10]}"
    db = client[test_db_name]
    ensure_indexes_and_validators(db)
    ensure_default_roles(db)
    try:
        yield db
    finally:
        client.drop_database(test_db_name)
        client.close()


@pytest.fixture()
def fake_razorpay() -> FakeRazorpayClient:
    return FakeRazorpayClient()


@pytest.fixture()
def client(db_session: Database, fake_razorpay: FakeRazorpayClient) -> Generator[TestClient, None, None]:
    clear_dev_outbox()
    app = create_app()

    def override_get_db() -> Generator[Database, None, None]:
        yield db_session

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_razorpay_client] = lambda: fake_razorpay

    with TestClient(app) as test_client:
        yield test_client

    app.dependency_overrides.clear()
    clear_dev_outbox()


@pytest.fixture()
def customer_user(db_session: Database) -> User:
    roles = ensure_default_roles(db_session)
    user = User(
        role_id=roles["customer"].id,
        role_name="customer",
        email="customer@example.com",
        full_name="Aarav Sharma",
        phone="+919876543210",
        business_name="Sharma Electronics",
        password_hash=hash_password("StrongPass!12345"),
        is_active=True,
        is_email_verified=True,
    )
    db_session.users.insert_one(user.to_mongo())
    return user


@pytest.fixture()
def second_customer_user(db_session: Database) -> User:
    roles = ensure_default_roles(db_session)
    user = User(
        role_id=roles["customer"].id,
        role_name="customer",
        email="other@example.com",
        full_name="Priya Nair",
        password_hash=hash_password("StrongPass!12345"),
        is_active=True,
        is_email_verified=True,
    )
    db_session.users.insert_one(user.to_mongo())
    return user


@pytest.fixture()
def support_user(db_session: Database) -> User:
    roles = ensure_default_roles(db_session)
    user = User(
        role_id=roles["support"].id,
        role_name="support",
        email="support@example.com",
        full_name="Ops Support",
        password_hash=hash_password("SupportPass!12345"),
        is_active=True,
        is_email_verified=True,
    )
    db_session.users.insert_one(user.to_mongo())
    return user


@pytest.fixture()
def admin_user(db_session: Database) -> User:
    roles = ensure_default_roles(db_session)
    user = User(
        role_id=roles["admin"].id,
        role_name="admin",
        email="admin@example.com",
        full_name="Platform Admin",
        password_hash=hash_password("AdminPass!123456"),
        is_active=True,
        is_email_verified=True,
    )
    db_session.users.insert_one(user.to_mongo())
    return user


def auth_header_for(user: User) -> dict[str, str]:
    token, _ = create_access_token(user.id, user.role_name or "customer", user.email)
    return {"Authorization": f"Bearer {token}"}


def sign_razorpay_payload(payload: dict, secret: str = "whsec_test_secret_12345") -> tuple[bytes, str]:
    raw = json.dumps(payload, separators=(",", ":")).encode("utf-8")
    sig = hmac.new(secret.encode("utf-8"), raw, hashlib.sha256).hexdigest()
    return raw, sig
