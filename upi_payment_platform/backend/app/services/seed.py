import logging
from sqlalchemy import select
from sqlalchemy.orm import Session
from ..core.config import settings
from ..core.security import hash_password
from ..models import Role, User

logger = logging.getLogger(__name__)

DEFAULT_ROLES: list[dict] = [
    {
        "name": "customer",
        "description": "Standard merchant/customer user who can create and manage payment links.",
        "permissions": ["payments:create", "payments:read_own", "profile:manage"],
    },
    {
        "name": "support",
        "description": "Operations support role with read access to payments and audit visibility.",
        "permissions": ["payments:read_all", "users:read_all", "audit:read"],
    },
    {
        "name": "admin",
        "description": "Platform administrator with full payment, refund, user RBAC, and audit access.",
        "permissions": [
            "payments:read_all",
            "payments:refund",
            "users:manage",
            "roles:assign",
            "audit:read",
            "dashboard:read",
        ],
    },
]


def ensure_default_roles(db: Session) -> dict[str, Role]:
    """Ensure built-in RBAC roles exist idempotently."""
    role_map: dict[str, Role] = {}
    existing = {r.name: r for r in db.scalars(select(Role)).all()}
    created = False
    for role_def in DEFAULT_ROLES:
        role = existing.get(role_def["name"])
        if role is None:
            role = Role(
                name=role_def["name"],
                description=role_def["description"],
                permissions=role_def["permissions"],
            )
            db.add(role)
            created = True
        role_map[role_def["name"]] = role
    if created:
        db.commit()
        for role in role_map.values():
            db.refresh(role)
    return role_map


def ensure_bootstrap_admin(db: Session) -> None:
    """Optionally create the first admin user from environment variables when no admin exists."""
    if not settings.bootstrap_admin_email or not settings.bootstrap_admin_password:
        return
    roles = ensure_default_roles(db)
    admin_role = roles["admin"]
    existing_admin = db.scalar(select(User).where(User.role_id == admin_role.id).limit(1))
    if existing_admin is not None:
        return
    email = settings.bootstrap_admin_email.lower().strip()
    if db.scalar(select(User).where(User.email == email)):
        return
    admin = User(
        email=email,
        full_name=settings.bootstrap_admin_name,
        password_hash=hash_password(settings.bootstrap_admin_password),
        role_id=admin_role.id,
        is_active=True,
        is_email_verified=True,
    )
    db.add(admin)
    db.commit()
    logger.info("Bootstrapped initial platform admin user from environment configuration.")
