import hashlib
import hmac
import json
import uuid
import httpx
import pytest

from app.services.payment_provider import (
    RazorpayClient,
    RazorpayConfigurationError,
    RazorpayProviderError,
)


def test_webhook_hmac_verification() -> None:
    client = RazorpayClient(key_id="k", key_secret="s", webhook_secret="my_webhook_secret")
    body = b'{"event":"payment_link.paid"}'
    sig = hmac.new(b"my_webhook_secret", body, hashlib.sha256).hexdigest()

    assert client.verify_webhook_signature(body, sig) is True
    assert client.verify_webhook_signature(b'{"event":"tampered"}', sig) is False
    assert client.verify_webhook_signature(body, "wrong") is False
    assert client.verify_webhook_signature(body, "") is False


def test_missing_credentials_raises_configuration_error() -> None:
    client = RazorpayClient(key_id="", key_secret="", webhook_secret="")
    with pytest.raises(RazorpayConfigurationError):
        client.create_payment_link(
            local_payment_id=uuid.uuid4(),
            reference_id="ref12345",
            amount_paise=10000,
            description="Test order",
        )


def test_create_payment_link_payload_and_error_handling(monkeypatch) -> None:
    captured: dict = {}

    class MockResponse:
        def __init__(self, status_code: int, payload: dict) -> None:
            self.status_code = status_code
            self._payload = payload

        def json(self) -> dict:
            return self._payload

    class MockClient:
        def __init__(self, *args, **kwargs) -> None:
            pass

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def request(self, method: str, url: str, json: dict | None = None, auth=None, headers=None):
            captured["method"] = method
            captured["url"] = url
            captured["json"] = json
            captured["auth"] = auth
            if "fail" in (json or {}).get("description", ""):
                return MockResponse(400, {"error": {"code": "BAD_REQUEST_ERROR", "description": "Invalid input"}})
            return MockResponse(200, {"id": "plink_123", "short_url": "https://rzp.io/i/abc", "status": "created"})

    monkeypatch.setattr(httpx, "Client", MockClient)
    client = RazorpayClient(key_id="rzp_test_id", key_secret="rzp_test_sec", base_url="https://api.razorpay.com/v1")

    local_id = uuid.uuid4()
    res = client.create_payment_link(
        local_payment_id=local_id,
        reference_id="ref_abc_123",
        amount_paise=25500,
        description="Invoice #101",
        customer_name="Aarav",
        upi_only=True,
    )
    assert res["id"] == "plink_123"
    assert captured["method"] == "POST"
    assert captured["url"] == "https://api.razorpay.com/v1/payment_links"
    assert captured["json"]["amount"] == 25500
    assert captured["json"]["currency"] == "INR"
    assert captured["json"]["upi_link"] is True
    assert f"payment_id={local_id}" in captured["json"]["callback_url"]

    with pytest.raises(RazorpayProviderError) as err:
        client.create_payment_link(
            local_payment_id=local_id,
            reference_id="ref_fail",
            amount_paise=1000,
            description="fail request",
        )
    assert err.value.status_code == 400
    assert err.value.provider_code == "BAD_REQUEST_ERROR"
