import uuid
from fastapi import Request
from pymongo.database import Database
from ..core.logging_config import request_id_ctx
from ..core.security import redact_dict
from ..models import AuditLog


def get_client_ip(request: Request | None) -> str | None:
    if request is None:
        return None
    forwarded_for = request.headers.get("X-Forwarded-For")
    if forwarded_for:
        return forwarded_for.split(",")[0].strip()[:64]
    if request.client:
        return str(request.client.host)[:64]
    return None


def record_audit_log(
    db: Database,
    *,
    actor_user_id: uuid.UUID | None,
    action: str,
    resource_type: str,
    resource_id: str | uuid.UUID | None = None,
    request: Request | None = None,
    details: dict | None = None,
) -> AuditLog:
    """Persist an immutable audit log document with sensitive fields redacted."""
    user_agent = request.headers.get("User-Agent", "")[:255] if request else None
    entry = AuditLog(
        actor_user_id=actor_user_id,
        action=action,
        resource_type=resource_type,
        resource_id=str(resource_id) if resource_id is not None else None,
        ip_address=get_client_ip(request),
        user_agent=user_agent,
        request_id=request_id_ctx.get("-"),
        details=redact_dict(details or {}),
    )
    db.audit_logs.insert_one(entry.to_mongo())
    return entry
