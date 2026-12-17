from tests.conftest import auth_header_for


def test_user_profile_update_change_password_and_history_filters(client, customer_user) -> None:
    headers = auth_header_for(customer_user)

    # Health, readiness, metrics endpoints
    assert client.get("/health").status_code == 200
    assert client.get("/ready").status_code == 200
    assert client.get("/metrics").status_code == 200

    # Profile update
    patch_resp = client.patch(
        "/api/v1/users/me",
        json={"full_name": "Aarav K. Sharma", "phone": "9988776655", "business_name": "Sharma Digital"},
        headers=headers,
    )
    assert patch_resp.status_code == 200
    assert patch_resp.json()["full_name"] == "Aarav K. Sharma"
    assert patch_resp.json()["phone"] == "+919988776655"

    # Wrong current password rejected
    bad_pw = client.post(
        "/api/v1/users/me/change-password",
        json={"current_password": "WrongPass!1234", "new_password": "NewStrongPass!123"},
        headers=headers,
    )
    assert bad_pw.status_code == 400

    # Valid password change succeeds
    ok_pw = client.post(
        "/api/v1/users/me/change-password",
        json={"current_password": "StrongPass!12345", "new_password": "NewStrongPass!123"},
        headers=headers,
    )
    assert ok_pw.status_code == 200

    # Verify login works with updated password
    login_resp = client.post(
        "/api/v1/auth/login",
        json={"email": customer_user.email, "password": "NewStrongPass!123"},
    )
    assert login_resp.status_code == 200

    # Create two payments and test history search & status filter
    client.post(
        "/api/v1/payments/create-link",
        json={"amount_rupees": 120, "description": "Coffee Beans"},
        headers=headers,
    )
    client.post(
        "/api/v1/payments/create-link",
        json={"amount_rupees": 450, "description": "Tea Sampler"},
        headers=headers,
    )
    hist = client.get("/api/v1/payments/history?q=Coffee&status=created", headers=headers)
    assert hist.status_code == 200
    assert hist.json()["total"] == 1
    assert hist.json()["items"][0]["description"] == "Coffee Beans"
