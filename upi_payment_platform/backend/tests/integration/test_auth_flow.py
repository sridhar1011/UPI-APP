from urllib.parse import parse_qs, urlparse
from sqlalchemy import select

from app.core.security import CSRF_COOKIE_NAME, REFRESH_COOKIE_NAME
from app.models import AuditLog, RefreshToken, User
from app.services.email_service import get_dev_outbox


def _extract_token_from_outbox(email: str) -> str:
    for msg in reversed(get_dev_outbox()):
        if msg.to_email == email:
            parsed = urlparse(msg.action_url)
            return parse_qs(parsed.query)["token"][0]
    raise AssertionError(f"No email found for {email}")


def test_register_verify_login_refresh_rotation_reuse_detection_and_logout(client, db_session) -> None:
    # 1. Register customer
    reg_resp = client.post(
        "/api/v1/auth/register",
        json={
            "full_name": "Kiran Patel",
            "email": "kiran@example.com",
            "phone": "9876543210",
            "business_name": "Patel Traders",
            "password": "StrongPassword!2026",
        },
    )
    assert reg_resp.status_code == 201
    reg_data = reg_resp.json()
    assert reg_data["is_email_verified"] is False

    # 2. Verify email using token sent to dev outbox
    verify_token = _extract_token_from_outbox("kiran@example.com")
    verify_resp = client.post("/api/v1/auth/verify-email", json={"token": verify_token})
    assert verify_resp.status_code == 200

    # Re-using verification token fails
    reuse_verify = client.post("/api/v1/auth/verify-email", json={"token": verify_token})
    assert reuse_verify.status_code == 400

    # 3. Login -> gets short-lived access_token + HttpOnly refresh cookie + CSRF cookie
    login_resp = client.post(
        "/api/v1/auth/login",
        json={"email": "kiran@example.com", "password": "StrongPassword!2026"},
    )
    assert login_resp.status_code == 200
    login_json = login_resp.json()
    assert "access_token" in login_json
    assert "refresh_token" not in login_json  # Never exposed in JSON response
    assert login_json["user"]["is_email_verified"] is True

    first_refresh_cookie = client.cookies.get(REFRESH_COOKIE_NAME)
    csrf_cookie = client.cookies.get(CSRF_COOKIE_NAME)
    assert first_refresh_cookie
    assert csrf_cookie

    # 4. Refresh without CSRF header must fail with 403
    no_csrf_resp = client.post("/api/v1/auth/refresh")
    assert no_csrf_resp.status_code == 403

    # 5. Refresh with valid CSRF header rotates refresh token
    refresh_resp = client.post("/api/v1/auth/refresh", headers={"X-CSRF-Token": csrf_cookie})
    assert refresh_resp.status_code == 200
    new_access_token = refresh_resp.json()["access_token"]
    second_refresh_cookie = client.cookies.get(REFRESH_COOKIE_NAME)
    new_csrf_cookie = client.cookies.get(CSRF_COOKIE_NAME)
    assert second_refresh_cookie != first_refresh_cookie

    # Access protected profile endpoint
    me_resp = client.get("/api/v1/users/me", headers={"Authorization": f"Bearer {new_access_token}"})
    assert me_resp.status_code == 200
    assert me_resp.json()["email"] == "kiran@example.com"

    # 6. Simulate stolen refresh token replay: replay first_refresh_cookie
    client.cookies.set(REFRESH_COOKIE_NAME, first_refresh_cookie)
    reuse_resp = client.post("/api/v1/auth/refresh", headers={"X-CSRF-Token": new_csrf_cookie})
    assert reuse_resp.status_code == 401
    assert "reuse detected" in reuse_resp.json()["detail"].lower()

    # Entire token family must now be revoked — even second_refresh_cookie is rejected!
    client.cookies.set(REFRESH_COOKIE_NAME, second_refresh_cookie)
    client.cookies.set(CSRF_COOKIE_NAME, new_csrf_cookie)
    family_revoked_resp = client.post("/api/v1/auth/refresh", headers={"X-CSRF-Token": new_csrf_cookie})
    assert family_revoked_resp.status_code == 401

    reuse_audit = db_session.scalar(
        select(AuditLog).where(AuditLog.action == "auth.refresh_token_reuse_detected")
    )
    assert reuse_audit is not None


def test_login_lockout_and_password_reset(client, db_session, customer_user: User) -> None:
    # 5 failed attempts trigger account lockout
    for _ in range(5):
        resp = client.post(
            "/api/v1/auth/login",
            json={"email": customer_user.email, "password": "WrongPassword!999"},
        )
        assert resp.status_code == 401

    locked_resp = client.post(
        "/api/v1/auth/login",
        json={"email": customer_user.email, "password": "StrongPass!12345"},
    )
    assert locked_resp.status_code == 429

    # Forgot password + reset password unlocks and revokes sessions
    forgot_resp = client.post("/api/v1/auth/forgot-password", json={"email": customer_user.email})
    assert forgot_resp.status_code == 200
    reset_token = _extract_token_from_outbox(customer_user.email)

    reset_resp = client.post(
        "/api/v1/auth/reset-password",
        json={"token": reset_token, "new_password": "BrandNewPass!2026"},
    )
    assert reset_resp.status_code == 200

    login_after_reset = client.post(
        "/api/v1/auth/login",
        json={"email": customer_user.email, "password": "BrandNewPass!2026"},
    )
    assert login_after_reset.status_code == 200

    # Logout clears session
    csrf = client.cookies.get(CSRF_COOKIE_NAME)
    logout_resp = client.post("/api/v1/auth/logout", headers={"X-CSRF-Token": csrf})
    assert logout_resp.status_code == 200
    active_tokens = db_session.query(RefreshToken).filter(
        RefreshToken.user_id == customer_user.id, RefreshToken.is_revoked.is_(False)
    ).count()
    assert active_tokens == 0
