from datetime import datetime, timezone
import uuid
from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from pymongo.database import Database
from ..core.database import get_db
from ..core.security import decode_access_token
from ..models import User

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/v1/auth/login")


def as_utc(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def hydrate_user(db: Database, user_doc: dict | None) -> User | None:
    """Convert a MongoDB user document into a User model with its role_name populated."""
    if user_doc is None:
        return None
    user = User.from_mongo(user_doc)
    role_doc = db.roles.find_one({"_id": str(user.role_id)})
    user.role_name = str(role_doc["name"]) if role_doc else ""
    return user


def hydrate_users(db: Database, user_docs: list[dict]) -> list[User]:
    """Batch-hydrate user documents with role names in a single role query."""
    role_names = {str(r["_id"]): str(r["name"]) for r in db.roles.find()}
    users: list[User] = []
    for doc in user_docs:
        user = User.from_mongo(doc)
        user.role_name = role_names.get(str(user.role_id), "")
        users.append(user)
    return users


def get_current_user(token: str = Depends(oauth2_scheme), db: Database = Depends(get_db)) -> User:
    payload = decode_access_token(token)
    try:
        user_id = uuid.UUID(str(payload.get("sub")))
    except (ValueError, TypeError) as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid authentication subject",
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc

    user = hydrate_user(db, db.users.find_one({"_id": str(user_id)}))
    if user is None or not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User account is inactive or no longer exists",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return user


def require_roles(*allowed_roles: str):
    def _dependency(user: User = Depends(get_current_user)) -> User:
        role_name = user.role_name or ""
        if role_name not in allowed_roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Insufficient permissions for this operation",
            )
        return user

    return _dependency


require_admin = require_roles("admin")
require_support_or_admin = require_roles("admin", "support")
