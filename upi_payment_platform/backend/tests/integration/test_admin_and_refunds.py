from tests.conftest import auth_header_for, sign_razorpay_payload


def test_rbac_admin_dashboard_refunds_user_management_and_audit_logs(
    client, customer_user, support_user, admin_user
) -> None:
    cust_headers = auth_header_for(customer_user)
    support_headers = auth_header_for(support_user)
    admin_headers = auth_header_for(admin_user)

    # Create and pay a payment via signed webhook
    payment = client.post(
        "/api/v1/payments/create-link",
        json={"amount_rupees": 1000, "description": "Annual SaaS Plan"},
        headers=cust_headers,
    ).json()
    paid_payload = {
        "event": "payment_link.paid",
        "payload": {
            "payment_link": {"entity": {"id": payment["provider_link_id"], "reference_id": payment["provider_reference"], "status": "paid"}},
            "payment": {"entity": {"id": "pay_for_refund_1", "method": "upi", "status": "captured"}},
        },
    }
    raw, sig = sign_razorpay_payload(paid_payload)
    assert (
        client.post(
            "/api/v1/webhooks/razorpay",
            content=raw,
            headers={"X-Razorpay-Signature": sig, "X-Razorpay-Event-Id": "evt_paid_refund_1"},
        ).status_code
        == 200
    )

    # 1. Customer is forbidden from admin endpoints and refunds
    assert client.get("/api/v1/admin/dashboard", headers=cust_headers).status_code == 403
    assert client.get("/api/v1/admin/users", headers=cust_headers).status_code == 403
    assert (
        client.post(
            f"/api/v1/payments/{payment['id']}/refund",
            json={"reason": "Customer requested"},
            headers=cust_headers,
        ).status_code
        == 403
    )

    # 2. Support role has read access to dashboard/users/audit-logs, but NOT mutations
    assert client.get("/api/v1/admin/dashboard", headers=support_headers).status_code == 200
    assert client.get("/api/v1/admin/audit-logs", headers=support_headers).status_code == 200
    assert (
        client.patch(
            f"/api/v1/admin/users/{customer_user.id}",
            json={"is_active": False},
            headers=support_headers,
        ).status_code
        == 403
    )
    assert (
        client.post(
            f"/api/v1/payments/{payment['id']}/refund",
            json={"reason": "Support attempt"},
            headers=support_headers,
        ).status_code
        == 403
    )

    # 3. Admin initiates partial refund (₹400) then remaining refund (₹600)
    r1 = client.post(
        f"/api/v1/payments/{payment['id']}/refund",
        json={"amount_rupees": 400, "reason": "Partial cancellation"},
        headers={**admin_headers, "Idempotency-Key": "rfnd-idem-1"},
    )
    assert r1.status_code == 201
    assert r1.json()["amount_paise"] == 40000
    assert r1.json()["status"] == "processed"

    # Over-refund attempt (> remaining ₹600) fails with 400
    over_refund = client.post(
        f"/api/v1/payments/{payment['id']}/refund",
        json={"amount_rupees": 700, "reason": "Too much"},
        headers=admin_headers,
    )
    assert over_refund.status_code == 400

    # Remaining full refund
    r2 = client.post(
        f"/api/v1/payments/{payment['id']}/refund",
        json={"reason": "Remaining refund"},
        headers={**admin_headers, "Idempotency-Key": "rfnd-idem-2"},
    )
    assert r2.status_code == 201
    assert r2.json()["amount_paise"] == 60000

    # Further refund fails with 409 because status is now refunded
    r3 = client.post(
        f"/api/v1/payments/{payment['id']}/refund",
        json={"reason": "Extra"},
        headers=admin_headers,
    )
    assert r3.status_code == 409

    # 4. Admin dashboard KPIs reflect totals
    dash = client.get("/api/v1/admin/dashboard", headers=admin_headers).json()
    assert dash["total_payments"] == 1
    assert dash["refunded_payments"] == 1
    assert dash["gross_collected_paise"] == 100000
    assert dash["total_refunded_paise"] == 100000
    assert dash["net_collected_paise"] == 0
    assert len(dash["daily_volume"]) == 14

    # 5. Admin search payments and user management
    search = client.get("/api/v1/admin/payments?q=SaaS", headers=admin_headers).json()
    assert search["total"] == 1

    # Self-deactivation blocked
    assert (
        client.patch(
            f"/api/v1/admin/users/{admin_user.id}",
            json={"is_active": False},
            headers=admin_headers,
        ).status_code
        == 400
    )

    # Deactivate customer
    deact = client.patch(
        f"/api/v1/admin/users/{customer_user.id}",
        json={"is_active": False},
        headers=admin_headers,
    )
    assert deact.status_code == 200
    assert deact.json()["is_active"] is False

    # Audit logs contain refund & user update actions
    audits = client.get("/api/v1/admin/audit-logs", headers=admin_headers).json()
    actions = {item["action"] for item in audits["items"]}
    assert "payment.refund_initiated" in actions
    assert "admin.update_user" in actions
