from datetime import datetime, timedelta
import uuid
from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy import func, or_, select, update
from sqlalchemy.orm import Session, joinedload
from ...core.database import get_db
from ...core.security import now_utc
from ...models import AuditLog, Payment, RefreshToken, Role, User
from ...schemas import (
    AdminPaymentsListOut,
    AdminRefundsListOut,
    AdminUserOut,
    AdminUsersListOut,
    AdminUserUpdateIn,
    AuditLogsListOut,
    DailyVolumePoint,
    DashboardStatsOut,
)
from ...models import Refund
from ...services.audit import record_audit_log
from ..deps import require_admin, require_support_or_admin

router = APIRouter(prefix="/admin", tags=["Admin"])


def _to_admin_user_out(user: User) -> AdminUserOut:
    return AdminUserOut(
        id=user.id,
        email=user.email,
        full_name=user.full_name,
        phone=user.phone,
        business_name=user.business_name,
        role=user.role.name,
        is_active=user.is_active,
        is_email_verified=user.is_email_verified,
        failed_login_attempts=user.failed_login_attempts,
        locked_until=user.locked_until,
        last_login_at=user.last_login_at,
        created_at=user.created_at,
    )


@router.get("/dashboard", response_model=DashboardStatsOut)
def admin_dashboard(
    db: Session = Depends(get_db),
    _staff: User = Depends(require_support_or_admin),
) -> DashboardStatsOut:
    total_users = db.scalar(select(func.count(User.id))) or 0
    active_users = db.scalar(select(func.count(User.id)).where(User.is_active.is_(True))) or 0
    verified_users = db.scalar(select(func.count(User.id)).where(User.is_email_verified.is_(True))) or 0

    total_payments = db.scalar(select(func.count(Payment.id))) or 0
    paid_payments = (
        db.scalar(
            select(func.count(Payment.id)).where(Payment.status.in_(["paid", "partially_refunded", "refunded"]))
        )
        or 0
    )
    pending_payments = (
        db.scalar(select(func.count(Payment.id)).where(Payment.status.in_(["created", "pending", "partially_paid"])))
        or 0
    )
    failed_payments = (
        db.scalar(select(func.count(Payment.id)).where(Payment.status.in_(["failed", "creation_failed"]))) or 0
    )
    expired_payments = (
        db.scalar(select(func.count(Payment.id)).where(Payment.status.in_(["expired", "cancelled"]))) or 0
    )
    refunded_payments = (
        db.scalar(select(func.count(Payment.id)).where(Payment.status.in_(["refunded", "partially_refunded"]))) or 0
    )

    gross_collected_paise = (
        db.scalar(
            select(func.coalesce(func.sum(Payment.amount_paise), 0)).where(
                Payment.status.in_(["paid", "partially_refunded", "refunded"])
            )
        )
        or 0
    )
    total_refunded_paise = db.scalar(select(func.coalesce(func.sum(Payment.refunded_paise), 0))) or 0
    net_collected_paise = max(0, int(gross_collected_paise) - int(total_refunded_paise))

    # Build 14-day daily volume series in Python cleanly across both PostgreSQL and SQLite.
    start_day = (now_utc() - timedelta(days=13)).replace(hour=0, minute=0, second=0, microsecond=0)
    recent_window_payments = db.scalars(select(Payment).where(Payment.created_at >= start_day)).all()
    buckets: dict[str, dict[str, int]] = {}
    for offset in range(14):
        day_str = (start_day + timedelta(days=offset)).strftime("%Y-%m-%d")
        buckets[day_str] = {"total_count": 0, "paid_count": 0, "paid_amount_paise": 0}
    for p in recent_window_payments:
        day_str = p.created_at.strftime("%Y-%m-%d")
        if day_str in buckets:
            buckets[day_str]["total_count"] += 1
            if p.status in {"paid", "partially_refunded", "refunded"}:
                buckets[day_str]["paid_count"] += 1
                buckets[day_str]["paid_amount_paise"] += p.amount_paise

    daily_volume = [DailyVolumePoint(date=day, **stats) for day, stats in buckets.items()]
    recent_payments = db.scalars(select(Payment).order_by(Payment.created_at.desc()).limit(10)).all()

    return DashboardStatsOut(
        total_users=total_users,
        active_users=active_users,
        verified_users=verified_users,
        total_payments=total_payments,
        paid_payments=paid_payments,
        pending_payments=pending_payments,
        failed_payments=failed_payments,
        expired_payments=expired_payments,
        refunded_payments=refunded_payments,
        gross_collected_paise=int(gross_collected_paise),
        total_refunded_paise=int(total_refunded_paise),
        net_collected_paise=int(net_collected_paise),
        daily_volume=daily_volume,
        recent_payments=list(recent_payments),
    )


@router.get("/users", response_model=AdminUsersListOut)
def list_users(
    q: str | None = Query(default=None, max_length=100),
    role: str | None = Query(default=None, max_length=32),
    is_active: bool | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    db: Session = Depends(get_db),
    _staff: User = Depends(require_support_or_admin),
) -> AdminUsersListOut:
    stmt = select(User).join(Role).options(joinedload(User.role))
    count_stmt = select(func.count(User.id)).join(Role)
    filters = []
    if q and q.strip():
        term = f"%{q.strip()}%"
        filters.append(or_(User.email.ilike(term), User.full_name.ilike(term), User.business_name.ilike(term)))
    if role and role.strip():
        filters.append(Role.name == role.strip().lower())
    if is_active is not None:
        filters.append(User.is_active.is_(is_active))

    if filters:
        stmt = stmt.where(*filters)
        count_stmt = count_stmt.where(*filters)

    total = db.scalar(count_stmt) or 0
    rows = db.scalars(stmt.order_by(User.created_at.desc()).offset((page - 1) * page_size).limit(page_size)).all()
    return AdminUsersListOut(
        items=[_to_admin_user_out(u) for u in rows],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.patch("/users/{user_id}", response_model=AdminUserOut)
def update_user(
    request: Request,
    user_id: uuid.UUID,
    data: AdminUserUpdateIn,
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
) -> AdminUserOut:
    target = db.query(User).options(joinedload(User.role)).filter(User.id == user_id).first()
    if not target:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")

    if target.id == admin.id:
        if data.is_active is False:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Cannot deactivate your own account")
        if data.role is not None and data.role != "admin":
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Cannot demote your own admin role")

    changes: dict = {}
    if data.role is not None and data.role != target.role.name:
        new_role = db.scalar(select(Role).where(Role.name == data.role))
        if not new_role:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Requested role does not exist")
        changes["role"] = f"{target.role.name}->{new_role.name}"
        target.role_id = new_role.id
        target.role = new_role

    if data.is_active is not None and data.is_active != target.is_active:
        changes["is_active"] = data.is_active
        target.is_active = data.is_active
        if not data.is_active:
            db.execute(update(RefreshToken).where(RefreshToken.user_id == target.id).values(is_revoked=True))

    if data.unlock_account:
        target.failed_login_attempts = 0
        target.locked_until = None
        changes["unlocked"] = True

    record_audit_log(
        db,
        actor_user_id=admin.id,
        action="admin.update_user",
        resource_type="user",
        resource_id=target.id,
        request=request,
        details=changes,
    )
    db.commit()
    db.refresh(target)
    return _to_admin_user_out(target)


@router.get("/payments", response_model=AdminPaymentsListOut)
def admin_search_payments(
    q: str | None = Query(default=None, max_length=120),
    status_filter: str | None = Query(default=None, alias="status"),
    date_from: datetime | None = Query(default=None),
    date_to: datetime | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    db: Session = Depends(get_db),
    _staff: User = Depends(require_support_or_admin),
) -> AdminPaymentsListOut:
    filters = []
    if status_filter and status_filter.strip():
        filters.append(Payment.status == status_filter.strip().lower())
    if date_from is not None:
        filters.append(Payment.created_at >= date_from)
    if date_to is not None:
        filters.append(Payment.created_at <= date_to)
    if q and q.strip():
        raw_q = q.strip()
        term = f"%{raw_q}%"
        search_clauses = [
            Payment.description.ilike(term),
            Payment.provider_reference.ilike(term),
            Payment.provider_link_id.ilike(term),
            Payment.provider_payment_id.ilike(term),
            Payment.customer_email.ilike(term),
        ]
        try:
            search_clauses.append(Payment.id == uuid.UUID(raw_q))
        except ValueError:
            pass
        filters.append(or_(*search_clauses))

    total = db.scalar(select(func.count(Payment.id)).where(*filters)) or 0
    rows = db.scalars(
        select(Payment)
        .where(*filters)
        .order_by(Payment.created_at.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    return AdminPaymentsListOut(items=list(rows), total=total, page=page, page_size=page_size)


@router.get("/refunds", response_model=AdminRefundsListOut)
def admin_list_refunds(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    db: Session = Depends(get_db),
    _staff: User = Depends(require_support_or_admin),
) -> AdminRefundsListOut:
    total = db.scalar(select(func.count(Refund.id))) or 0
    rows = db.scalars(
        select(Refund).order_by(Refund.created_at.desc()).offset((page - 1) * page_size).limit(page_size)
    ).all()
    return AdminRefundsListOut(items=list(rows), total=total, page=page, page_size=page_size)


@router.get("/audit-logs", response_model=AuditLogsListOut)
def admin_audit_logs(
    action: str | None = Query(default=None, max_length=100),
    resource_type: str | None = Query(default=None, max_length=60),
    actor_user_id: uuid.UUID | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=30, ge=1, le=100),
    db: Session = Depends(get_db),
    _staff: User = Depends(require_support_or_admin),
) -> AuditLogsListOut:
    filters = []
    if action and action.strip():
        filters.append(AuditLog.action.ilike(f"%{action.strip()}%"))
    if resource_type and resource_type.strip():
        filters.append(AuditLog.resource_type == resource_type.strip())
    if actor_user_id is not None:
        filters.append(AuditLog.actor_user_id == actor_user_id)

    total = db.scalar(select(func.count(AuditLog.id)).where(*filters)) or 0
    rows = db.scalars(
        select(AuditLog)
        .where(*filters)
        .order_by(AuditLog.created_at.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    return AuditLogsListOut(items=list(rows), total=total, page=page, page_size=page_size)
