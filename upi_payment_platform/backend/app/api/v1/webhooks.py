from datetime import datetime, timezone
import json
import uuid
from fastapi import APIRouter, Depends, Header, HTTPException, Request, status
from pymongo.database import Database
from pymongo.errors import DuplicateKeyError
from ...core.database import get_db
from ...core.metrics import WEBHOOKS_PROCESSED
from ...core.security import now_utc
from ...models import Payment, PaymentEvent, Refund
from ...services.payment_provider import RazorpayClient, get_razorpay_client

router = APIRouter(prefix="/webhooks", tags=["Webhooks"])


def _find_payment_from_webhook(db: Database, payload: dict) -> Payment | None:
    pl_entity = payload.get("payment_link", {}).get("entity", {}) or {}
    pay_entity = payload.get("payment", {}).get("entity", {}) or {}
    qr_entity = payload.get("qr_code", {}).get("entity", {}) or {}

    reference_id = pl_entity.get("reference_id")
    if reference_id:
        found = db.payments.find_one({"provider_reference": str(reference_id)})
        if found:
            return Payment.from_mongo(found)

    link_id = pl_entity.get("id")
    if link_id:
        found = db.payments.find_one({"provider_link_id": str(link_id)})
        if found:
            return Payment.from_mongo(found)

    qr_id = qr_entity.get("id")
    if qr_id:
        found = db.payments.find_one({"provider_qr_id": str(qr_id)})
        if found:
            return Payment.from_mongo(found)

    notes = pay_entity.get("notes") or pl_entity.get("notes") or qr_entity.get("notes") or {}
    if isinstance(notes, dict) and notes.get("local_payment_id"):
        try:
            local_uuid = uuid.UUID(str(notes["local_payment_id"]))
            found = db.payments.find_one({"_id": str(local_uuid)})
            if found:
                return Payment.from_mongo(found)
        except ValueError:
            pass

    provider_payment_id = pay_entity.get("id")
    if provider_payment_id:
        found = db.payments.find_one({"provider_payment_id": str(provider_payment_id)})
        if found:
            return Payment.from_mongo(found)
    return None


@router.post("/razorpay")
async def razorpay_webhook(
    request: Request,
    x_razorpay_signature: str = Header(default=""),
    x_razorpay_event_id: str = Header(default=""),
    db: Database = Depends(get_db),
    provider: RazorpayClient = Depends(get_razorpay_client),
) -> dict[str, bool]:
    raw_body = await request.body()
    if not provider.webhook_secret:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Webhook verification secret is not configured",
        )
    if not x_razorpay_signature or not provider.verify_webhook_signature(raw_body, x_razorpay_signature):
        WEBHOOKS_PROCESSED.labels(event_type="unknown", outcome="invalid_signature").inc()
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid webhook signature")

    event_id = x_razorpay_event_id.strip()
    if not event_id:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Missing X-Razorpay-Event-Id header")

    if db.payment_events.find_one({"provider_event_id": event_id}):
        WEBHOOKS_PROCESSED.labels(event_type="duplicate", outcome="duplicate").inc()
        return {"received": True, "duplicate": True}

    try:
        body = json.loads(raw_body.decode("utf-8"))
        if not isinstance(body, dict):
            raise ValueError("Webhook payload must be a JSON object")
    except (ValueError, UnicodeDecodeError) as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Malformed webhook JSON payload") from exc

    event_type = str(body.get("event", "unknown"))
    payload = body.get("payload") or {}
    pl_entity = payload.get("payment_link", {}).get("entity", {}) or {}
    pay_entity = payload.get("payment", {}).get("entity", {}) or {}
    refund_entity = payload.get("refund", {}).get("entity", {}) or {}
    qr_entity = payload.get("qr_code", {}).get("entity", {}) or {}

    payment = _find_payment_from_webhook(db, payload)

    # Synchronize refund status webhooks when applicable
    if event_type.startswith("refund.") and refund_entity.get("id"):
        refund_doc = db.refunds.find_one({"provider_refund_id": str(refund_entity["id"])})
        if refund_doc:
            refund_row = Refund.from_mongo(refund_doc)
            refund_updates: dict = {"updated_at": now_utc()}
            if event_type == "refund.processed":
                refund_updates["status"] = "processed"
            elif event_type == "refund.failed":
                refund_updates["status"] = "failed"
                refund_updates["failure_reason"] = "Provider refund failed"
            db.refunds.update_one({"_id": str(refund_row.id)}, {"$set": refund_updates})
            if payment is None:
                pay_doc = db.payments.find_one({"_id": str(refund_row.payment_id)})
                if pay_doc:
                    payment = Payment.from_mongo(pay_doc)

    # Store strictly redacted metadata; never persist full raw card/UPI/PII objects.
    redacted_summary = {
        "event": event_type,
        "provider_link_id": pl_entity.get("id"),
        "provider_payment_id": pay_entity.get("id"),
        "provider_qr_id": qr_entity.get("id"),
        "provider_refund_id": refund_entity.get("id"),
        "method": pay_entity.get("method"),
        "status": pl_entity.get("status") or pay_entity.get("status") or refund_entity.get("status"),
    }

    try:
        db.payment_events.insert_one(
            PaymentEvent(
                provider_event_id=event_id,
                payment_id=payment.id if payment else None,
                event_type=event_type,
                source="webhook",
                payload_summary=redacted_summary,
            ).to_mongo()
        )
    except DuplicateKeyError:
        WEBHOOKS_PROCESSED.labels(event_type=event_type, outcome="duplicate").inc()
        return {"received": True, "duplicate": True}

    if payment:
        updates: dict = {}
        if pay_entity.get("id") and not payment.provider_payment_id:
            updates["provider_payment_id"] = str(pay_entity["id"])

        if event_type in {"payment_link.paid", "qr_code.credited"}:
            if payment.status not in {"refunded", "partially_refunded"}:
                updates["status"] = "paid"
            updates["failure_reason"] = None
            paid_epoch = pay_entity.get("created_at") or pl_entity.get("updated_at")
            if not payment.paid_at:
                updates["paid_at"] = (
                    datetime.fromtimestamp(int(paid_epoch), tz=timezone.utc) if paid_epoch else now_utc()
                )
        elif event_type == "payment_link.partially_paid":
            if payment.status not in {"paid", "refunded", "partially_refunded"}:
                updates["status"] = "partially_paid"
        elif event_type in {"payment_link.cancelled", "qr_code.closed"}:
            if payment.status not in {"paid", "refunded", "partially_refunded"}:
                updates["status"] = "cancelled"
        elif event_type == "payment_link.expired":
            if payment.status not in {"paid", "refunded", "partially_refunded"}:
                updates["status"] = "expired"
        elif event_type == "payment.failed":
            if payment.status not in {"paid", "refunded", "partially_refunded"}:
                updates["status"] = "failed"
                updates["failure_reason"] = str(
                    pay_entity.get("error_description") or pay_entity.get("error_reason") or "Payment failed"
                )[:250]

        if updates:
            updates["updated_at"] = now_utc()
            db.payments.update_one({"_id": str(payment.id)}, {"$set": updates})

    WEBHOOKS_PROCESSED.labels(event_type=event_type, outcome="processed").inc()
    return {"received": True, "duplicate": False}
