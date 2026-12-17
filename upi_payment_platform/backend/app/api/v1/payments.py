from datetime import datetime, timedelta, timezone
from decimal import Decimal
from io import BytesIO
import uuid
from fastapi import APIRouter, Depends, Header, HTTPException, Query, Request, Response, status
from fastapi.responses import StreamingResponse
import qrcode
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session, joinedload
from ...core.config import settings
from ...core.database import get_db
from ...core.metrics import PAYMENTS_CREATED, REFUNDS_INITIATED
from ...core.rate_limit import limiter
from ...core.security import now_utc
from ...models import Payment, PaymentEvent, Refund, User
from ...schemas import (
    PaymentCreateIn,
    PaymentDetailOut,
    PaymentHistoryOut,
    PaymentOut,
    RefundCreateIn,
    RefundOut,
)
from ...services.audit import record_audit_log
from ...services.payment_provider import (
    RazorpayClient,
    RazorpayConfigurationError,
    RazorpayProviderError,
    get_razorpay_client,
)
from ...services.receipt_service import generate_payment_receipt_pdf
from ..deps import get_current_user, require_admin

router = APIRouter(prefix="/payments", tags=["Payments"])


def _get_accessible_payment(
    db: Session,
    payment_id: uuid.UUID,
    user: User,
    *,
    with_relations: bool = False,
) -> Payment:
    query = select(Payment).where(Payment.id == payment_id)
    if with_relations:
        query = query.options(joinedload(Payment.events), joinedload(Payment.refunds))
    payment = db.scalar(query)
    if not payment or (payment.user_id != user.id and user.role.name not in {"admin", "support"}):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Payment not found")
    return payment


def _to_paise(amount_rupees: Decimal) -> int:
    return int((amount_rupees * Decimal("100")).to_integral_value())


def _apply_provider_link_state(db: Session, payment: Payment, link_data: dict, source: str) -> bool:
    """Reconcile payment state strictly from authenticated Razorpay API data."""
    provider_status = str(link_data.get("status", payment.status)).lower()
    changed = False
    new_status = payment.status
    if provider_status in {"created", "paid", "partially_paid", "expired", "cancelled"}:
        # Preserve local refund states if refunds already occurred
        if payment.status in {"refunded", "partially_refunded"} and provider_status == "paid":
            new_status = payment.status
        else:
            new_status = provider_status

    if new_status != payment.status:
        payment.status = new_status
        changed = True

    payments_list = link_data.get("payments") or []
    for item in payments_list:
        pid = item.get("payment_id") or item.get("id")
        if pid and not payment.provider_payment_id:
            payment.provider_payment_id = str(pid)
            changed = True
        if str(item.get("status", "")).lower() == "captured" and not payment.paid_at:
            created_epoch = item.get("created_at")
            payment.paid_at = (
                datetime.fromtimestamp(int(created_epoch), tz=timezone.utc) if created_epoch else now_utc()
            )
            changed = True

    if new_status == "paid" and not payment.paid_at:
        payment.paid_at = now_utc()
        changed = True

    if changed:
        sync_event_id = f"sync:{payment.id}:{new_status}:{int(now_utc().timestamp() * 1000)}"
        db.add(
            PaymentEvent(
                provider_event_id=sync_event_id,
                payment_id=payment.id,
                event_type=f"payment_link.{new_status}",
                source=source,
                payload_summary={
                    "provider_link_id": payment.provider_link_id,
                    "status": new_status,
                    "provider_payment_id": payment.provider_payment_id,
                },
            )
        )
    return changed


@router.post("/create-link", response_model=PaymentOut, status_code=status.HTTP_201_CREATED)
@limiter.limit("20/minute")
def create_payment_link(
    request: Request,
    data: PaymentCreateIn,
    idempotency_key_header: str | None = Header(default=None, alias="Idempotency-Key"),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
    provider: RazorpayClient = Depends(get_razorpay_client),
) -> Payment:
    idempotency_key = (idempotency_key_header or data.idempotency_key or str(uuid.uuid4())).strip()
    if len(idempotency_key) < 8 or len(idempotency_key) > 128:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Idempotency-Key must be between 8 and 128 characters.",
        )

    amount_paise = _to_paise(data.amount_rupees)
    existing = db.scalar(
        select(Payment).where(Payment.user_id == user.id, Payment.idempotency_key == idempotency_key)
    )
    if existing is not None:
        if existing.amount_paise != amount_paise or existing.description != data.description:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Idempotency-Key was already used for a different payment payload.",
            )
        if existing.status != "creation_failed":
            return existing

    upi_only = settings.razorpay_upi_only_default if data.upi_only is None else data.upi_only
    expires_at = (
        now_utc() + timedelta(minutes=data.expires_in_minutes) if data.expires_in_minutes is not None else None
    )

    if existing is None:
        payment = Payment(
            user_id=user.id,
            idempotency_key=idempotency_key,
            amount_paise=amount_paise,
            currency="INR",
            description=data.description,
            customer_name=data.customer_name or user.full_name,
            customer_email=str(data.customer_email) if data.customer_email else user.email,
            customer_phone=data.customer_phone or user.phone,
            upi_only=upi_only,
            provider="razorpay",
            provider_reference=uuid.uuid4().hex[:32],
            status="created",
            expires_at=expires_at,
        )
        db.add(payment)
        db.commit()
        db.refresh(payment)
    else:
        payment = existing
        payment.status = "created"
        payment.failure_reason = None
        db.commit()

    try:
        link_data = provider.create_payment_link(
            local_payment_id=payment.id,
            reference_id=payment.provider_reference,
            amount_paise=payment.amount_paise,
            description=payment.description,
            customer_name=payment.customer_name,
            customer_email=payment.customer_email,
            customer_phone=payment.customer_phone,
            upi_only=payment.upi_only,
            expires_at=payment.expires_at,
        )
        payment.provider_link_id = link_data["id"]
        payment.payment_url = link_data["short_url"]
        payment.status = str(link_data.get("status", "created")).lower()

        if data.generate_provider_qr:
            qr_data = provider.create_upi_qr(
                local_payment_id=payment.id,
                reference_id=payment.provider_reference,
                amount_paise=payment.amount_paise,
                description=payment.description,
                expires_at=payment.expires_at,
            )
            if qr_data:
                payment.provider_qr_id = qr_data.get("id")
                payment.qr_image_url = qr_data.get("image_url")

        db.add(
            PaymentEvent(
                provider_event_id=f"create:{payment.id}:{payment.provider_link_id}",
                payment_id=payment.id,
                event_type="payment_link.created",
                source="system",
                payload_summary={
                    "provider_link_id": payment.provider_link_id,
                    "upi_only": payment.upi_only,
                    "has_provider_qr": bool(payment.provider_qr_id),
                },
            )
        )
        record_audit_log(
            db,
            actor_user_id=user.id,
            action="payment.create_link",
            resource_type="payment",
            resource_id=payment.id,
            request=request,
            details={"amount_paise": payment.amount_paise, "upi_only": payment.upi_only},
        )
        db.commit()
        db.refresh(payment)
        PAYMENTS_CREATED.labels(status="created", upi_only=str(payment.upi_only).lower()).inc()
        return payment
    except RazorpayConfigurationError as exc:
        payment.status = "creation_failed"
        payment.failure_reason = "Provider credentials not configured"
        db.commit()
        PAYMENTS_CREATED.labels(status="config_error", upi_only=str(payment.upi_only).lower()).inc()
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)) from exc
    except RazorpayProviderError as exc:
        payment.status = "creation_failed"
        payment.failure_reason = str(exc)[:250]
        db.commit()
        PAYMENTS_CREATED.labels(status="provider_error", upi_only=str(payment.upi_only).lower()).inc()
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc


# IMPORTANT: /history must be registered before /{payment_id} so static path matches first.
@router.get("/history", response_model=PaymentHistoryOut)
def payment_history(
    status_filter: str | None = Query(default=None, alias="status"),
    q: str | None = Query(default=None, max_length=100),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> PaymentHistoryOut:
    filters = [Payment.user_id == user.id]
    if status_filter:
        filters.append(Payment.status == status_filter.strip().lower())
    if q and q.strip():
        term = f"%{q.strip()}%"
        filters.append(
            or_(
                Payment.description.ilike(term),
                Payment.provider_reference.ilike(term),
                Payment.provider_link_id.ilike(term),
            )
        )

    total = db.scalar(select(func.count(Payment.id)).where(*filters)) or 0
    rows = db.scalars(
        select(Payment)
        .where(*filters)
        .order_by(Payment.created_at.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    return PaymentHistoryOut(items=list(rows), total=total, page=page, page_size=page_size)


@router.get("/{payment_id}", response_model=PaymentDetailOut)
def get_payment(
    payment_id: uuid.UUID,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> Payment:
    return _get_accessible_payment(db, payment_id, user, with_relations=True)


@router.post("/{payment_id}/sync", response_model=PaymentDetailOut)
@limiter.limit("30/minute")
def sync_payment_status(
    request: Request,
    payment_id: uuid.UUID,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
    provider: RazorpayClient = Depends(get_razorpay_client),
) -> Payment:
    """Reconcile payment status directly with Razorpay server-side API (never trusts frontend query params)."""
    payment = _get_accessible_payment(db, payment_id, user, with_relations=True)
    if not payment.provider_link_id:
        return payment

    try:
        link_data = provider.fetch_payment_link(payment.provider_link_id)
    except RazorpayConfigurationError as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)) from exc
    except RazorpayProviderError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc

    changed = _apply_provider_link_state(db, payment, link_data, source="reconciliation")
    if changed:
        record_audit_log(
            db,
            actor_user_id=user.id,
            action="payment.reconciled",
            resource_type="payment",
            resource_id=payment.id,
            request=request,
            details={"status": payment.status},
        )
        db.commit()
    return _get_accessible_payment(db, payment_id, user, with_relations=True)


@router.get("/{payment_id}/qr")
def payment_qr_png(
    payment_id: uuid.UUID,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> StreamingResponse:
    payment = _get_accessible_payment(db, payment_id, user)
    if not payment.payment_url:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Payment link URL is not available")

    qr = qrcode.QRCode(version=None, error_correction=qrcode.constants.ERROR_CORRECT_M, box_size=8, border=3)
    qr.add_data(payment.payment_url)
    qr.make(fit=True)
    img = qr.make_image(fill_color="#0F172A", back_color="white")
    output = BytesIO()
    img.save(output, format="PNG")
    output.seek(0)
    return StreamingResponse(
        output,
        media_type="image/png",
        headers={"Cache-Control": "no-store"},
    )


@router.get("/{payment_id}/receipt")
def download_payment_receipt(
    request: Request,
    payment_id: uuid.UUID,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> Response:
    payment = _get_accessible_payment(db, payment_id, user)
    if payment.status not in {"paid", "partially_refunded", "refunded"}:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Receipt is available only for verified paid or refunded payments.",
        )

    owner = db.get(User, payment.user_id) or user
    pdf_bytes = generate_payment_receipt_pdf(payment, owner)
    record_audit_log(
        db,
        actor_user_id=user.id,
        action="payment.receipt_downloaded",
        resource_type="payment",
        resource_id=payment.id,
        request=request,
    )
    db.commit()
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="receipt-{payment.provider_reference}.pdf"',
            "Cache-Control": "no-store",
        },
    )


@router.post("/{payment_id}/refund", response_model=RefundOut, status_code=status.HTTP_201_CREATED)
@limiter.limit("10/minute")
def refund_payment(
    request: Request,
    payment_id: uuid.UUID,
    data: RefundCreateIn,
    idempotency_key_header: str | None = Header(default=None, alias="Idempotency-Key"),
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
    provider: RazorpayClient = Depends(get_razorpay_client),
) -> Refund:
    payment = db.get(Payment, payment_id)
    if not payment:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Payment not found")

    if payment.status not in {"paid", "partially_refunded"}:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Cannot refund a payment in status '{payment.status}'.",
        )

    idempotency_key = (idempotency_key_header or data.idempotency_key or str(uuid.uuid4())).strip()
    existing_refund = db.scalar(select(Refund).where(Refund.idempotency_key == idempotency_key))
    if existing_refund is not None:
        if existing_refund.payment_id != payment.id:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Refund Idempotency-Key already used for another payment.",
            )
        return existing_refund

    if not payment.provider_payment_id and payment.provider_link_id:
        try:
            link_data = provider.fetch_payment_link(payment.provider_link_id)
            _apply_provider_link_state(db, payment, link_data, source="reconciliation")
            db.flush()
        except (RazorpayConfigurationError, RazorpayProviderError):
            pass

    if not payment.provider_payment_id:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Provider payment ID is missing. Sync payment status before issuing a refund.",
        )

    remaining_paise = payment.amount_paise - payment.refunded_paise
    if remaining_paise <= 0:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Payment has already been fully refunded.")

    refund_paise = _to_paise(data.amount_rupees) if data.amount_rupees is not None else remaining_paise
    if refund_paise <= 0 or refund_paise > remaining_paise:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Refund amount exceeds remaining refundable balance (INR {remaining_paise / 100:.2f}).",
        )

    refund = Refund(
        payment_id=payment.id,
        initiated_by_user_id=admin.id,
        idempotency_key=idempotency_key,
        amount_paise=refund_paise,
        reason=data.reason,
        status="pending",
    )
    db.add(refund)
    db.flush()

    try:
        provider_resp = provider.create_refund(
            provider_payment_id=payment.provider_payment_id,
            amount_paise=refund_paise,
            speed=data.speed,
            notes={"reason": data.reason, "local_refund_id": str(refund.id)},
        )
        refund.provider_refund_id = provider_resp.get("id")
        refund.status = str(provider_resp.get("status", "processed")).lower()
        payment.refunded_paise += refund_paise
        payment.status = "refunded" if payment.refunded_paise >= payment.amount_paise else "partially_refunded"

        db.add(
            PaymentEvent(
                provider_event_id=f"refund:{refund.id}:{refund.provider_refund_id or 'local'}",
                payment_id=payment.id,
                event_type="refund.initiated",
                source="system",
                payload_summary={
                    "provider_refund_id": refund.provider_refund_id,
                    "amount_paise": refund_paise,
                    "status": refund.status,
                },
            )
        )
        record_audit_log(
            db,
            actor_user_id=admin.id,
            action="payment.refund_initiated",
            resource_type="refund",
            resource_id=refund.id,
            request=request,
            details={
                "payment_id": str(payment.id),
                "amount_paise": refund_paise,
                "reason": data.reason,
                "provider_refund_id": refund.provider_refund_id,
            },
        )
        db.commit()
        db.refresh(refund)
        REFUNDS_INITIATED.labels(status=refund.status).inc()
        return refund
    except RazorpayConfigurationError as exc:
        db.rollback()
        REFUNDS_INITIATED.labels(status="config_error").inc()
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)) from exc
    except RazorpayProviderError as exc:
        refund.status = "failed"
        refund.failure_reason = str(exc)[:250]
        record_audit_log(
            db,
            actor_user_id=admin.id,
            action="payment.refund_failed",
            resource_type="refund",
            resource_id=refund.id,
            request=request,
            details={"payment_id": str(payment.id), "error": str(exc)[:200]},
        )
        db.commit()
        REFUNDS_INITIATED.labels(status="failed").inc()
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc
