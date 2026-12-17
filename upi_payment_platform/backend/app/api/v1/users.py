from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import update
from sqlalchemy.orm import Session
from ...core.database import get_db
from ...core.security import hash_password, verify_password
from ...models import RefreshToken, User
from ...schemas import ChangePasswordIn, MessageOut, UserOut, UserUpdateIn
from ...services.audit import record_audit_log
from ..deps import get_current_user

router = APIRouter(prefix="/users", tags=["Users"])


def _to_user_out(user: User) -> UserOut:
    return UserOut(
        id=user.id,
        email=user.email,
        full_name=user.full_name,
        phone=user.phone,
        business_name=user.business_name,
        role=user.role.name,
        is_active=user.is_active,
        is_email_verified=user.is_email_verified,
        last_login_at=user.last_login_at,
        created_at=user.created_at,
    )


@router.get("/me", response_model=UserOut)
def get_me(user: User = Depends(get_current_user)) -> UserOut:
    return _to_user_out(user)


@router.patch("/me", response_model=UserOut)
def update_me(
    request: Request,
    data: UserUpdateIn,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> UserOut:
    updated_fields: list[str] = []
    if data.full_name is not None:
        user.full_name = data.full_name
        updated_fields.append("full_name")
    if data.phone is not None:
        user.phone = data.phone
        updated_fields.append("phone")
    if data.business_name is not None:
        user.business_name = data.business_name.strip() or None
        updated_fields.append("business_name")

    record_audit_log(
        db,
        actor_user_id=user.id,
        action="user.update_profile",
        resource_type="user",
        resource_id=user.id,
        request=request,
        details={"updated_fields": updated_fields},
    )
    db.commit()
    db.refresh(user)
    return _to_user_out(user)


@router.post("/me/change-password", response_model=MessageOut)
def change_password(
    request: Request,
    data: ChangePasswordIn,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> MessageOut:
    if not verify_password(data.current_password, user.password_hash):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Current password is incorrect")

    user.password_hash = hash_password(data.new_password)
    db.execute(update(RefreshToken).where(RefreshToken.user_id == user.id).values(is_revoked=True))
    record_audit_log(
        db,
        actor_user_id=user.id,
        action="user.change_password",
        resource_type="user",
        resource_id=user.id,
        request=request,
    )
    db.commit()
    return MessageOut(message="Password changed successfully. Active sessions have been revoked.")
