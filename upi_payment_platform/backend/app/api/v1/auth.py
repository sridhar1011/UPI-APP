from datetime import timedelta
import uuid
from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from pymongo.database import Database
from pymongo.errors import DuplicateKeyError
from ...core.config import settings
from ...core.database import get_db
from ...core.metrics import AUTH_EVENTS
from ...core.rate_limit import limiter
from ...core.security import (
    REFRESH_COOKIE_NAME,
    clear_auth_cookies,
    create_access_token,
    generate_opaque_token,
    hash_password,
    hash_token,
    mask_email,
    now_utc,
    password_needs_rehash,
    set_auth_cookies,
    set_csrf_cookie,
    verify_csrf_token,
    verify_password,
)
from ...models import RefreshToken, User
from ...schemas import (
    ForgotPasswordIn,
    LoginIn,
    MessageOut,
    RegisterIn,
    RegisterOut,
    ResendVerificationIn,
    ResetPasswordIn,
    TokenOut,
    UserSummaryOut,
    VerifyEmailIn,
)
from ...services.audit import get_client_ip, record_audit_log
from ...services.email_service import send_password_reset_email, send_verification_email
from ...services.seed import ensure_default_roles
from ..deps import as_utc, hydrate_user

router = APIRouter(prefix="/auth", tags=["Authentication"])


def _user_summary(user: User) -> UserSummaryOut:
    return UserSummaryOut(
        id=user.id,
        email=user.email,
        full_name=user.full_name,
        phone=user.phone,
        business_name=user.business_name,
        role=user.role_name or "customer",
        is_active=user.is_active,
        is_email_verified=user.is_email_verified,
        created_at=user.created_at,
    )


@router.get("/csrf")
def issue_csrf_token(response: Response) -> dict[str, str]:
    token = generate_opaque_token(24)
    set_csrf_cookie(response, token)
    return {"csrf_token": token}


@router.post("/register", response_model=RegisterOut, status_code=status.HTTP_201_CREATED)
@limiter.limit("5/minute")
def register(
    request: Request,
    data: RegisterIn,
    db: Database = Depends(get_db),
) -> RegisterOut:
    email = data.email.lower().strip()
    if db.users.find_one({"email": email}):
        AUTH_EVENTS.labels(event="register", outcome="duplicate_email").inc()
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Email is already registered")

    roles = ensure_default_roles(db)
    raw_verify_token = generate_opaque_token(32)
    current_time = now_utc()
    user = User(
        role_id=roles["customer"].id,
        email=email,
        full_name=data.full_name,
        phone=data.phone,
        business_name=data.business_name,
        password_hash=hash_password(data.password),
        is_active=True,
        is_email_verified=False,
        email_verification_token_hash=hash_token(raw_verify_token),
        email_verification_expires_at=current_time + timedelta(hours=settings.email_verification_hours),
        created_at=current_time,
        updated_at=current_time,
    )
    try:
        db.users.insert_one(user.to_mongo())
    except DuplicateKeyError as exc:
        AUTH_EVENTS.labels(event="register", outcome="duplicate_email").inc()
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Email is already registered") from exc

    record_audit_log(
        db,
        actor_user_id=user.id,
        action="auth.register",
        resource_type="user",
        resource_id=user.id,
        request=request,
        details={"email_masked": mask_email(email)},
    )

    send_verification_email(user.email, user.full_name, raw_verify_token)
    AUTH_EVENTS.labels(event="register", outcome="success").inc()
    return RegisterOut(
        id=user.id,
        email=user.email,
        full_name=user.full_name,
        is_email_verified=user.is_email_verified,
        message="Registration successful. Please verify your email address before making live requests.",
    )


@router.post("/verify-email", response_model=MessageOut)
@limiter.limit("10/minute")
def verify_email(
    request: Request,
    data: VerifyEmailIn,
    db: Database = Depends(get_db),
) -> MessageOut:
    token_digest = hash_token(data.token)
    user_doc = db.users.find_one({"email_verification_token_hash": token_digest})
    user = User.from_mongo(user_doc) if user_doc else None
    if not user or not user.email_verification_expires_at:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid or expired verification token")
    if as_utc(user.email_verification_expires_at) <= now_utc():
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Verification token has expired")

    db.users.update_one(
        {"_id": str(user.id)},
        {
            "$set": {
                "is_email_verified": True,
                "email_verification_token_hash": None,
                "email_verification_expires_at": None,
                "updated_at": now_utc(),
            }
        },
    )
    record_audit_log(
        db,
        actor_user_id=user.id,
        action="auth.verify_email",
        resource_type="user",
        resource_id=user.id,
        request=request,
    )
    AUTH_EVENTS.labels(event="verify_email", outcome="success").inc()
    return MessageOut(message="Email address verified successfully.")


@router.post("/resend-verification", response_model=MessageOut)
@limiter.limit("3/minute")
def resend_verification(
    request: Request,
    data: ResendVerificationIn,
    db: Database = Depends(get_db),
) -> MessageOut:
    user_doc = db.users.find_one({"email": data.email.lower().strip()})
    user = User.from_mongo(user_doc) if user_doc else None
    if user and user.is_active and not user.is_email_verified:
        raw_token = generate_opaque_token(32)
        db.users.update_one(
            {"_id": str(user.id)},
            {
                "$set": {
                    "email_verification_token_hash": hash_token(raw_token),
                    "email_verification_expires_at": now_utc() + timedelta(hours=settings.email_verification_hours),
                    "updated_at": now_utc(),
                }
            },
        )
        record_audit_log(
            db,
            actor_user_id=user.id,
            action="auth.resend_verification",
            resource_type="user",
            resource_id=user.id,
            request=request,
        )
        send_verification_email(user.email, user.full_name, raw_token)
    return MessageOut(message="If an unverified account exists for that email, a verification link has been sent.")


@router.post("/login", response_model=TokenOut)
@limiter.limit("10/minute")
def login(
    request: Request,
    response: Response,
    data: LoginIn,
    db: Database = Depends(get_db),
) -> TokenOut:
    email = data.email.lower().strip()
    user = hydrate_user(db, db.users.find_one({"email": email}))

    current_time = now_utc()
    if user and user.locked_until and as_utc(user.locked_until) > current_time:
        record_audit_log(
            db,
            actor_user_id=user.id,
            action="auth.login_blocked_locked",
            resource_type="user",
            resource_id=user.id,
            request=request,
        )
        AUTH_EVENTS.labels(event="login", outcome="locked").inc()
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Account temporarily locked due to repeated failed attempts. Please try again later.",
        )

    if not user or not verify_password(data.password, user.password_hash):
        if user:
            next_attempts = user.failed_login_attempts + 1
            updates: dict = {"failed_login_attempts": next_attempts, "updated_at": current_time}
            if next_attempts >= settings.max_failed_login_attempts:
                updates["locked_until"] = current_time + timedelta(minutes=settings.account_lockout_minutes)
            db.users.update_one({"_id": str(user.id)}, {"$set": updates})
            record_audit_log(
                db,
                actor_user_id=user.id,
                action="auth.login_failed",
                resource_type="user",
                resource_id=user.id,
                request=request,
                details={"failed_attempts": next_attempts},
            )
        AUTH_EVENTS.labels(event="login", outcome="invalid_credentials").inc()
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Incorrect email or password")

    if not user.is_active:
        AUTH_EVENTS.labels(event="login", outcome="disabled").inc()
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Account is disabled")

    user_updates: dict = {
        "failed_login_attempts": 0,
        "locked_until": None,
        "last_login_at": current_time,
        "updated_at": current_time,
    }
    if password_needs_rehash(user.password_hash):
        user_updates["password_hash"] = hash_password(data.password)
    db.users.update_one({"_id": str(user.id)}, {"$set": user_updates})

    raw_refresh = generate_opaque_token(48)
    csrf_token = generate_opaque_token(24)
    family_id = uuid.uuid4()
    refresh_row = RefreshToken(
        user_id=user.id,
        token_hash=hash_token(raw_refresh),
        family_id=family_id,
        expires_at=current_time + timedelta(days=settings.refresh_token_days),
        ip_address=get_client_ip(request),
        user_agent=request.headers.get("User-Agent", "")[:255],
    )
    db.refresh_tokens.insert_one(refresh_row.to_mongo())
    record_audit_log(
        db,
        actor_user_id=user.id,
        action="auth.login",
        resource_type="user",
        resource_id=user.id,
        request=request,
        details={"role": user.role_name},
    )

    access_token, expires_in = create_access_token(user.id, user.role_name or "customer", user.email)
    set_auth_cookies(response, raw_refresh, csrf_token)
    AUTH_EVENTS.labels(event="login", outcome="success").inc()
    return TokenOut(access_token=access_token, expires_in=expires_in, user=_user_summary(user))


@router.post("/refresh", response_model=TokenOut)
@limiter.limit("30/minute")
def refresh_session(
    request: Request,
    response: Response,
    db: Database = Depends(get_db),
) -> TokenOut:
    raw_refresh = request.cookies.get(REFRESH_COOKIE_NAME)
    if not raw_refresh:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Refresh session missing")

    verify_csrf_token(request)

    token_digest = hash_token(raw_refresh)
    token_doc = db.refresh_tokens.find_one({"token_hash": token_digest})
    token_row = RefreshToken.from_mongo(token_doc) if token_doc else None
    if not token_row:
        clear_auth_cookies(response)
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid refresh token")

    current_time = now_utc()
    if token_row.is_revoked:
        # Refresh token reuse detected: revoke the entire family to contain potential token theft.
        db.refresh_tokens.update_many(
            {"family_id": str(token_row.family_id)},
            {"$set": {"is_revoked": True}},
        )
        record_audit_log(
            db,
            actor_user_id=token_row.user_id,
            action="auth.refresh_token_reuse_detected",
            resource_type="refresh_token",
            resource_id=token_row.family_id,
            request=request,
        )
        clear_auth_cookies(response)
        AUTH_EVENTS.labels(event="refresh", outcome="reuse_detected").inc()
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Refresh token reuse detected. Session family revoked.",
        )

    if as_utc(token_row.expires_at) <= current_time:
        db.refresh_tokens.update_one({"_id": str(token_row.id)}, {"$set": {"is_revoked": True}})
        clear_auth_cookies(response)
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Refresh session expired")

    user = hydrate_user(db, db.users.find_one({"_id": str(token_row.user_id)}))
    if not user or not user.is_active:
        db.refresh_tokens.update_many(
            {"family_id": str(token_row.family_id)},
            {"$set": {"is_revoked": True}},
        )
        clear_auth_cookies(response)
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Account is inactive")

    new_raw_refresh = generate_opaque_token(48)
    new_csrf = generate_opaque_token(24)
    new_token_row = RefreshToken(
        user_id=user.id,
        token_hash=hash_token(new_raw_refresh),
        family_id=token_row.family_id,
        expires_at=current_time + timedelta(days=settings.refresh_token_days),
        ip_address=get_client_ip(request),
        user_agent=request.headers.get("User-Agent", "")[:255],
    )
    db.refresh_tokens.insert_one(new_token_row.to_mongo())
    db.refresh_tokens.update_one(
        {"_id": str(token_row.id)},
        {"$set": {"is_revoked": True, "replaced_by_token_id": str(new_token_row.id)}},
    )

    access_token, expires_in = create_access_token(user.id, user.role_name or "customer", user.email)
    set_auth_cookies(response, new_raw_refresh, new_csrf)
    AUTH_EVENTS.labels(event="refresh", outcome="success").inc()
    return TokenOut(access_token=access_token, expires_in=expires_in, user=_user_summary(user))


@router.post("/logout", response_model=MessageOut)
def logout(
    request: Request,
    response: Response,
    db: Database = Depends(get_db),
) -> MessageOut:
    raw_refresh = request.cookies.get(REFRESH_COOKIE_NAME)
    if raw_refresh:
        verify_csrf_token(request)
        token_doc = db.refresh_tokens.find_one({"token_hash": hash_token(raw_refresh)})
        token_row = RefreshToken.from_mongo(token_doc) if token_doc else None
        if token_row:
            db.refresh_tokens.update_many(
                {"family_id": str(token_row.family_id)},
                {"$set": {"is_revoked": True}},
            )
            record_audit_log(
                db,
                actor_user_id=token_row.user_id,
                action="auth.logout",
                resource_type="refresh_token",
                resource_id=token_row.family_id,
                request=request,
            )
    clear_auth_cookies(response)
    AUTH_EVENTS.labels(event="logout", outcome="success").inc()
    return MessageOut(message="Logged out successfully.")


@router.post("/forgot-password", response_model=MessageOut)
@limiter.limit("5/minute")
def forgot_password(
    request: Request,
    data: ForgotPasswordIn,
    db: Database = Depends(get_db),
) -> MessageOut:
    user_doc = db.users.find_one({"email": data.email.lower().strip()})
    user = User.from_mongo(user_doc) if user_doc else None
    if user and user.is_active:
        raw_token = generate_opaque_token(32)
        db.users.update_one(
            {"_id": str(user.id)},
            {
                "$set": {
                    "password_reset_token_hash": hash_token(raw_token),
                    "password_reset_expires_at": now_utc() + timedelta(minutes=settings.password_reset_minutes),
                    "updated_at": now_utc(),
                }
            },
        )
        record_audit_log(
            db,
            actor_user_id=user.id,
            action="auth.forgot_password_requested",
            resource_type="user",
            resource_id=user.id,
            request=request,
        )
        send_password_reset_email(user.email, user.full_name, raw_token)
    return MessageOut(message="If an account with that email exists, a password reset link has been sent.")


@router.post("/reset-password", response_model=MessageOut)
@limiter.limit("5/minute")
def reset_password(
    request: Request,
    response: Response,
    data: ResetPasswordIn,
    db: Database = Depends(get_db),
) -> MessageOut:
    token_digest = hash_token(data.token)
    user_doc = db.users.find_one({"password_reset_token_hash": token_digest})
    user = User.from_mongo(user_doc) if user_doc else None
    if not user or not user.password_reset_expires_at:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid or expired password reset token")
    if as_utc(user.password_reset_expires_at) <= now_utc():
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Password reset token has expired")

    db.users.update_one(
        {"_id": str(user.id)},
        {
            "$set": {
                "password_hash": hash_password(data.new_password),
                "password_reset_token_hash": None,
                "password_reset_expires_at": None,
                "failed_login_attempts": 0,
                "locked_until": None,
                "updated_at": now_utc(),
            }
        },
    )
    # Revoke all active refresh tokens upon password reset
    db.refresh_tokens.update_many({"user_id": str(user.id)}, {"$set": {"is_revoked": True}})
    record_audit_log(
        db,
        actor_user_id=user.id,
        action="auth.password_reset",
        resource_type="user",
        resource_id=user.id,
        request=request,
    )
    clear_auth_cookies(response)
    AUTH_EVENTS.labels(event="reset_password", outcome="success").inc()
    return MessageOut(message="Password has been reset successfully. Please log in with your new password.")
