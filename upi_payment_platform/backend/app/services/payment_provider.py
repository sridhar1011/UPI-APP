from datetime import datetime
import hashlib
import hmac
import logging
import uuid
import httpx
from tenacity import retry, retry_if_exception_type, stop_after_attempt, wait_exponential
from ..core.config import settings

logger = logging.getLogger(__name__)


class RazorpayConfigurationError(RuntimeError):
    """Raised when Razorpay API or webhook credentials are missing."""


class RazorpayProviderError(RuntimeError):
    """Raised when Razorpay returns an error or cannot be reached."""

    def __init__(self, message: str, status_code: int = 502, provider_code: str | None = None):
        super().__init__(message)
        self.status_code = status_code
        self.provider_code = provider_code


class _TransientProviderError(Exception):
    pass


class RazorpayClient:
    """Official Razorpay REST API v1 client with timeouts, retries, and webhook HMAC verification."""

    def __init__(
        self,
        key_id: str | None = None,
        key_secret: str | None = None,
        webhook_secret: str | None = None,
        base_url: str | None = None,
        timeout_seconds: float | None = None,
    ) -> None:
        self.key_id = key_id if key_id is not None else settings.razorpay_key_id
        self.key_secret = key_secret if key_secret is not None else settings.razorpay_key_secret
        self.webhook_secret = webhook_secret if webhook_secret is not None else settings.razorpay_webhook_secret
        self.base_url = (base_url or settings.razorpay_base_url).rstrip("/")
        self.timeout_seconds = timeout_seconds or settings.razorpay_timeout_seconds

    def _ensure_api_credentials(self) -> None:
        if not self.key_id or not self.key_secret:
            raise RazorpayConfigurationError(
                "Payment provider API credentials are not configured. Set RAZORPAY_KEY_ID and RAZORPAY_KEY_SECRET."
            )

    @retry(
        retry=retry_if_exception_type(_TransientProviderError),
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=0.5, min=0.5, max=4.0),
        reraise=True,
    )
    def _request(self, method: str, path: str, json_payload: dict | None = None) -> dict:
        self._ensure_api_credentials()
        url = f"{self.base_url}{path}"
        try:
            with httpx.Client(timeout=self.timeout_seconds) as client:
                response = client.request(
                    method=method,
                    url=url,
                    json=json_payload,
                    auth=(self.key_id, self.key_secret),
                    headers={"Accept": "application/json", "Content-Type": "application/json"},
                )
        except httpx.RequestError as exc:
            logger.warning("Transient Razorpay network error on %s %s: %s", method, path, type(exc).__name__)
            raise _TransientProviderError("Transient connection failure to payment provider") from exc

        if response.status_code in {502, 503, 504}:
            raise _TransientProviderError(f"Razorpay temporary HTTP {response.status_code}")

        if response.status_code >= 400:
            provider_code = None
            provider_msg = "Payment provider rejected the request"
            try:
                err_body = response.json().get("error", {})
                provider_code = err_body.get("code")
                if err_body.get("description"):
                    provider_msg = str(err_body["description"])[:200]
            except ValueError:
                pass
            logger.warning(
                "Razorpay API error %s %s status=%s code=%s",
                method,
                path,
                response.status_code,
                provider_code,
            )
            raise RazorpayProviderError(
                message=provider_msg,
                status_code=502 if response.status_code >= 500 else 400,
                provider_code=provider_code,
            )

        return response.json()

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
        payload: dict = {
            "amount": amount_paise,
            "currency": "INR",
            "accept_partial": False,
            "description": description,
            "reference_id": reference_id,
            "upi_link": upi_only,
            "notify": {"sms": False, "email": False},
            "reminder_enable": False,
            "callback_url": f"{settings.frontend_url.rstrip('/')}/payment/return?payment_id={local_payment_id}",
            "callback_method": "get",
            "notes": {"local_payment_id": str(local_payment_id)},
        }
        customer: dict[str, str] = {}
        if customer_name:
            customer["name"] = customer_name
        if customer_email:
            customer["email"] = customer_email
        if customer_phone:
            customer["contact"] = customer_phone
        if customer:
            payload["customer"] = customer
        if expires_at is not None:
            payload["expire_by"] = int(expires_at.timestamp())

        try:
            return self._request("POST", "/payment_links", payload)
        except _TransientProviderError as exc:
            raise RazorpayProviderError("Payment provider temporarily unavailable", status_code=502) from exc

    def create_upi_qr(
        self,
        *,
        local_payment_id: uuid.UUID,
        reference_id: str,
        amount_paise: int,
        description: str,
        expires_at: datetime | None = None,
    ) -> dict | None:
        """Create a single-use dynamic UPI QR via Razorpay QR Codes API if enabled on merchant account."""
        payload: dict = {
            "type": "upi_qr",
            "name": f"Pay-{reference_id[:16]}",
            "usage": "single_use",
            "fixed_amount": True,
            "payment_amount": amount_paise,
            "description": description[:250],
            "notes": {"local_payment_id": str(local_payment_id), "reference_id": reference_id},
        }
        if expires_at is not None:
            payload["close_by"] = int(expires_at.timestamp())

        try:
            return self._request("POST", "/qr_codes", payload)
        except (RazorpayProviderError, _TransientProviderError) as exc:
            # Some Razorpay sandbox/test accounts do not have QR Codes API enabled; fallback to hosted URL QR.
            logger.info("Razorpay QR Codes API unavailable, falling back to hosted link QR: %s", exc)
            return None

    def fetch_payment_link(self, provider_link_id: str) -> dict:
        try:
            return self._request("GET", f"/payment_links/{provider_link_id}")
        except _TransientProviderError as exc:
            raise RazorpayProviderError("Unable to reach payment provider for status sync", status_code=502) from exc

    def create_refund(
        self,
        *,
        provider_payment_id: str,
        amount_paise: int,
        speed: str = "optimum",
        notes: dict[str, str] | None = None,
    ) -> dict:
        payload: dict = {
            "amount": amount_paise,
            "speed": speed,
        }
        if notes:
            payload["notes"] = notes
        try:
            return self._request("POST", f"/payments/{provider_payment_id}/refunds", payload)
        except _TransientProviderError as exc:
            raise RazorpayProviderError("Unable to reach payment provider for refund", status_code=502) from exc

    def verify_webhook_signature(self, raw_body: bytes, signature: str) -> bool:
        if not self.webhook_secret or not signature:
            return False
        expected = hmac.new(self.webhook_secret.encode("utf-8"), raw_body, hashlib.sha256).hexdigest()
        return hmac.compare_digest(expected, signature.strip())


def get_razorpay_client() -> RazorpayClient:
    return RazorpayClient()
