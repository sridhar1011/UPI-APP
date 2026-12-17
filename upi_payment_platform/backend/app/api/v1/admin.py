from datetime import datetime, timedelta
import re
import uuid
from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from pymongo import DESCENDING
from pymongo.database import Database
from ...core.database import get_db
from ...core.security import now_utc
from ...models import AuditLog, Payment, Refund, Role, User
from ...schemas import (
    AdminPaymentsListOut,
    AdminRefundsListOut,
    AdminUserOut,
    AdminUsersListOut,
    AdminUserUpdateIn,
    AuditLogOut,
    AuditLogsListOut,
    DailyVolumePoint,
    DashboardStatsOut,
    PaymentOut,
    RefundOut,
)
from ...services.audit import record_audit_log
from ..deps import hydrate_user, hydrate_users, require_admin, require_support_or_admin

router = APIRouter(prefix="/admin", tags=["Admin"])


def _to_admin_user_out(user: User) -> AdminUserOut:
    return AdminUserOut(
        id=user.id,
        email=user.email,
        full_name=user.full_name,
        phone=user.phone,
        business_name=user.business_name,
        role=user.role_name or "customer",
        is_active=user.is_active,
        is_email_verified=user.is_email_verified,
        failed_login_attempts=user.failed_login_attempts,
        locked_until=user.locked_until,
        last_login_at=user.last_login_at,
        created_at=user.created_at,
    )


def _sum_field(db: Database, collection_name: str, field: str, match: dict | None = None) -> int:
    pipeline: list[dict] = []
    if match:
        pipeline.append({"$match": match})
    pipeline.append({"$group": {"_id": None, "total": {"$sum": f"${field}"}}})
    res = list(db[collection_name].aggregate(pipeline))
    return int(res[0]["total"]) if res else 0


@router.get("/dashboard", response_model=DashboardStatsOut)
def admin_dashboard(
    db: Database = Depends(get_db),
    _staff: User = Depends(require_support_or_admin),
) -> DashboardStatsOut:
    total_users = db.users.count_documents({})
    active_users = db.users.count_documents({"is_active": True})
    verified_users = db.users.count_documents({"is_email_verified": True})

    paid_statuses = ["paid", "partially_refunded", "refunded"]
    total_payments = db.payments.count_documents({})
    paid_payments = db.payments.count_documents({"status": {"$in": paid_statuses}})
    pending_payments = db.payments.count_documents({"status": {"$in": ["created", "pending", "partially_paid"]}})
    failed_payments = db.payments.count_documents({"status": {"$in": ["failed", "creation_failed"]}})
    expired_payments = db.payments.count_documents({"status": {"$in": ["expired", "cancelled"]}})
    refunded_payments = db.payments.count_documents({"status": {"$in": ["refunded", "partially_refunded"]}})

    gross_collected_paise = _sum_field(db, "payments", "amount_paise", {"status": {"$in": paid_statuses}})
    total_refunded_paise = _sum_field(db, "payments", "refunded_paise")
    net_collected_paise = max(0, gross_collected_paise - total_refunded_paise)

    start_day = (now_utc() - timedelta(days=13)).replace(hour=0, minute=0, second=0, microsecond=0)
    recent_window_docs = list(db.payments.find({"created_at": {"$gte": start_day}}))
    buckets: dict[str, dict[str, int]] = {}
    for offset in range(14):
        day_str = (start_day + timedelta(days=offset)).strftime("%Y-%m-%d")
        buckets[day_str] = {"total_count": 0, "paid_count": 0, "paid_amount_paise": 0}
    for doc in recent_window_docs:
        p = Payment.from_mongo(doc)
        day_str = p.created_at.strftime("%Y-%m-%d")
        if day_str in buckets:
            buckets[day_str]["total_count"] += 1
            if p.status in {"paid", "partially_refunded", "refunded"}:
                buckets[day_str]["paid_count"] += 1
                buckets[day_str]["paid_amount_paise"] += p.amount_paise

    daily_volume = [DailyVolumePoint(date=day, **stats) for day, stats in buckets.items()]
    recent_docs = list(db.payments.find().sort("created_at", DESCENDING).limit(10))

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
        gross_collected_paise=gross_collected_paise,
        total_refunded_paise=total_refunded_paise,
        net_collected_paise=net_collected_paise,
        daily_volume=daily_volume,
        recent_payments=[PaymentOut.model_validate(Payment.from_mongo(d)) for d in recent_docs],
    )


@router.get("/users", response_model=AdminUsersListOut)
def list_users(
    q: str | None = Query(default=None, max_length=100),
    role: str | None = Query(default=None, max_length=32),
    is_active: bool | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    db: Database = Depends(get_db),
    _staff: User = Depends(require_support_or_admin),
) -> AdminUsersListOut:
    query: dict = {}
    if q and q.strip():
        regex = {"$regex": re.escape(q.strip()), "$options": "i"}
        query["$or"] = [{"email": regex}, {"full_name": regex}, {"business_name": regex}]
    if role and role.strip():
        role_doc = db.roles.find_one({"name": role.strip().lower()})
        if not role_doc:
            return AdminUsersListOut(items=[], total=0, page=page, page_size=page_size)
        query["role_id"] = str(role_doc["_id"])
    if is_active is not None:
        query["is_active"] = is_active

    total = db.users.count_documents(query)
    docs = list(
        db.users.find(query)
        .sort("created_at", DESCENDING)
        .skip((page - 1) * page_size)
        .limit(page_size)
    )
    users = hydrate_users(db, docs)
    return AdminUsersListOut(
        items=[_to_admin_user_out(u) for u in users],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.patch("/users/{user_id}", response_model=AdminUserOut)
def update_user(
    request: Request,
    user_id: uuid.UUID,
    data: AdminUserUpdateIn,
    db: Database = Depends(get_db),
    admin: User = Depends(require_admin),
) -> AdminUserOut:
    target = hydrate_user(db, db.users.find_one({"_id": str(user_id)}))
    if not target:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")

    if target.id == admin.id:
        if data.is_active is False:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Cannot deactivate your own account")
        if data.role is not None and data.role != "admin":
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Cannot demote your own admin role")

    changes: dict = {}
    updates: dict = {}
    if data.role is not None and data.role != target.role_name:
        new_role_doc = db.roles.find_one({"name": data.role})
        if not new_role_doc:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Requested role does not exist")
        new_role = Role.from_mongo(new_role_doc)
        changes["role"] = f"{target.role_name}->{new_role.name}"
        updates["role_id"] = str(new_role.id)
        target.role_id = new_role.id
        target.role_name = new_role.name

    if data.is_active is not None and data.is_active != target.is_active:
        changes["is_active"] = data.is_active
        updates["is_active"] = data.is_active
        target.is_active = data.is_active
        if not data.is_active:
            db.refresh_tokens.update_many({"user_id": str(target.id)}, {"$set": {"is_revoked": True}})

    if data.unlock_account:
        updates["failed_login_attempts"] = 0
        updates["locked_until"] = None
        target.failed_login_attempts = 0
        target.locked_until = None
        changes["unlocked"] = True

    if updates:
        updates["updated_at"] = now_utc()
        target.updated_at = updates["updated_at"]
        db.users.update_one({"_id": str(target.id)}, {"$set": updates})

    record_audit_log(
        db,
        actor_user_id=admin.id,
        action="admin.update_user",
        resource_type="user",
        resource_id=target.id,
        request=request,
        details=changes,
    )
    return _to_admin_user_out(target)


@router.get("/payments", response_model=AdminPaymentsListOut)
def admin_search_payments(
    q: str | None = Query(default=None, max_length=120),
    status_filter: str | None = Query(default=None, alias="status"),
    date_from: datetime | None = Query(default=None),
    date_to: datetime | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    db: Database = Depends(get_db),
    _staff: User = Depends(require_support_or_admin),
) -> AdminPaymentsListOut:
    query: dict = {}
    if status_filter and status_filter.strip():
        query["status"] = status_filter.strip().lower()
    if date_from is not None or date_to is not None:
        created_range: dict = {}
        if date_from is not None:
            created_range["$gte"] = date_from
        if date_to is not None:
            created_range["$lte"] = date_to
        query["created_at"] = created_range
    if q and q.strip():
        raw_q = q.strip()
        regex = {"$regex": re.escape(raw_q), "$options": "i"}
        search_clauses: list[dict] = [
            {"description": regex},
            {"provider_reference": regex},
            {"provider_link_id": regex},
            {"provider_payment_id": regex},
            {"customer_email": regex},
        ]
        try:
            search_clauses.append({"_id": str(uuid.UUID(raw_q))})
        except ValueError:
            pass
        query["$or"] = search_clauses

    total = db.payments.count_documents(query)
    docs = list(
        db.payments.find(query)
        .sort("created_at", DESCENDING)
        .skip((page - 1) * page_size)
        .limit(page_size)
    )
    return AdminPaymentsListOut(
        items=[PaymentOut.model_validate(Payment.from_mongo(d)) for d in docs],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.get("/refunds", response_model=AdminRefundsListOut)
def admin_list_refunds(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    db: Database = Depends(get_db),
    _staff: User = Depends(require_support_or_admin),
) -> AdminRefundsListOut:
    total = db.refunds.count_documents({})
    docs = list(
        db.refunds.find()
        .sort("created_at", DESCENDING)
        .skip((page - 1) * page_size)
        .limit(page_size)
    )
    return AdminRefundsListOut(
        items=[RefundOut.model_validate(Refund.from_mongo(d)) for d in docs],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.get("/audit-logs", response_model=AuditLogsListOut)
def admin_audit_logs(
    action: str | None = Query(default=None, max_length=100),
    resource_type: str | None = Query(default=None, max_length=60),
    actor_user_id: uuid.UUID | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=30, ge=1, le=100),
    db: Database = Depends(get_db),
    _staff: User = Depends(require_support_or_admin),
) -> AuditLogsListOut:
    query: dict = {}
    if action and action.strip():
        query["action"] = {"$regex": re.escape(action.strip()), "$options": "i"}
    if resource_type and resource_type.strip():
        query["resource_type"] = resource_type.strip()
    if actor_user_id is not None:
        query["actor_user_id"] = str(actor_user_id)

    total = db.audit_logs.count_documents(query)
    docs = list(
        db.audit_logs.find(query)
        .sort("created_at", DESCENDING)
        .skip((page - 1) * page_size)
        .limit(page_size)
    )
    return AuditLogsListOut(
        items=[AuditLogOut.model_validate(AuditLog.from_mongo(d)) for d in docs],
        total=total,
        page=page,
        page_size=page_size,
    )
