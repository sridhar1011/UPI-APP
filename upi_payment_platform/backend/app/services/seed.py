import logging
from pymongo.database import Database
from pymongo.errors import DuplicateKeyError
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


def ensure_default_roles(db: Database) -> dict[str, Role]:
    """Ensure built-in RBAC roles exist in MongoDB idempotently."""
    role_map: dict[str, Role] = {}
    existing = {doc["name"]: Role.from_mongo(doc) for doc in db.roles.find()}
    for role_def in DEFAULT_ROLES:
        role = existing.get(role_def["name"])
        if role is None:
            role = Role(
                name=role_def["name"],
                description=role_def["description"],
                permissions=role_def["permissions"],
            )
            try:
                db.roles.insert_one(role.to_mongo())
            except DuplicateKeyError:
                doc = db.roles.find_one({"name": role_def["name"]})
                if doc:
                    role = Role.from_mongo(doc)
        role_map[role_def["name"]] = role
    return role_map


def ensure_bootstrap_admin(db: Database) -> None:
    """Optionally create the first admin user from environment variables when no admin exists."""
    if not settings.bootstrap_admin_email or not settings.bootstrap_admin_password:
        return
    roles = ensure_default_roles(db)
    admin_role = roles["admin"]
    if db.users.find_one({"role_id": str(admin_role.id)}) is not None:
        return
    email = settings.bootstrap_admin_email.lower().strip()
    if db.users.find_one({"email": email}) is not None:
        return
    admin = User(
        email=email,
        full_name=settings.bootstrap_admin_name,
        password_hash=hash_password(settings.bootstrap_admin_password),
        role_id=admin_role.id,
        is_active=True,
        is_email_verified=True,
    )
    db.users.insert_one(admin.to_mongo())
    logger.info("Bootstrapped initial platform admin user from environment configuration.")
