from tests.conftest import auth_header_for, sign_razorpay_payload


def test_payment_lifecycle_idempotency_qr_webhook_and_receipt(
    client, customer_user, second_customer_user, fake_razorpay
) -> None:
    headers = auth_header_for(customer_user)

    # 1. Create payment link with idempotency key
    create_payload = {
        "amount_rupees": 500.50,
        "description": "Design invoice #42",
        "upi_only": True,
        "generate_provider_qr": True,
        "expires_in_minutes": 60,
    }
    idem_headers = {**headers, "Idempotency-Key": "idem-order-42-unique"}
    r1 = client.post("/api/v1/payments/create-link", json=create_payload, headers=idem_headers)
    assert r1.status_code == 201
    p1 = r1.json()
    assert p1["amount_paise"] == 50050
    assert p1["currency"] == "INR"
    assert p1["upi_only"] is True
    assert p1["provider_link_id"].startswith("plink_")
    assert p1["provider_qr_id"].startswith("qr_")

    # Replay same idempotency key -> returns existing payment without hitting provider twice
    r2 = client.post("/api/v1/payments/create-link", json=create_payload, headers=idem_headers)
    assert r2.status_code == 201
    assert r2.json()["id"] == p1["id"]
    assert len(fake_razorpay.created_links) == 1

    # Reusing same idempotency key with different payload -> 409 conflict
    r_conflict = client.post(
        "/api/v1/payments/create-link",
        json={**create_payload, "amount_rupees": 999},
        headers=idem_headers,
    )
    assert r_conflict.status_code == 409

    # 2. QR PNG endpoint returns valid PNG
    qr_resp = client.get(f"/api/v1/payments/{p1['id']}/qr", headers=headers)
    assert qr_resp.status_code == 200
    assert qr_resp.headers["content-type"] == "image/png"
    assert qr_resp.content.startswith(b"\x89PNG")

    # 3. Receipt unavailable while unpaid
    unpaid_receipt = client.get(f"/api/v1/payments/{p1['id']}/receipt", headers=headers)
    assert unpaid_receipt.status_code == 409

    # 4. Access isolation: second customer cannot read or download QR
    other_headers = auth_header_for(second_customer_user)
    assert client.get(f"/api/v1/payments/{p1['id']}", headers=other_headers).status_code == 404
    assert client.get(f"/api/v1/payments/{p1['id']}/qr", headers=other_headers).status_code == 404

    # 5. Webhook rejects invalid signature or missing event ID
    webhook_payload = {
        "event": "payment_link.paid",
        "payload": {
            "payment_link": {
                "entity": {
                    "id": p1["provider_link_id"],
                    "reference_id": p1["provider_reference"],
                    "status": "paid",
                }
            },
            "payment": {
                "entity": {
                    "id": "pay_razorpay_upi_001",
                    "method": "upi",
                    "status": "captured",
                    "created_at": 1760000000,
                }
            },
        },
    }
    raw_body, valid_sig = sign_razorpay_payload(webhook_payload)

    bad_sig_resp = client.post(
        "/api/v1/webhooks/razorpay",
        content=raw_body,
        headers={"X-Razorpay-Signature": "deadbeef", "X-Razorpay-Event-Id": "evt_001"},
    )
    assert bad_sig_resp.status_code == 400

    missing_evt_resp = client.post(
        "/api/v1/webhooks/razorpay",
        content=raw_body,
        headers={"X-Razorpay-Signature": valid_sig},
    )
    assert missing_evt_resp.status_code == 400

    # Valid signed webhook transitions payment to paid
    ok_webhook = client.post(
        "/api/v1/webhooks/razorpay",
        content=raw_body,
        headers={"X-Razorpay-Signature": valid_sig, "X-Razorpay-Event-Id": "evt_001"},
    )
    assert ok_webhook.status_code == 200
    assert ok_webhook.json() == {"received": True, "duplicate": False}

    # Duplicate webhook is safely ignored
    dup_webhook = client.post(
        "/api/v1/webhooks/razorpay",
        content=raw_body,
        headers={"X-Razorpay-Signature": valid_sig, "X-Razorpay-Event-Id": "evt_001"},
    )
    assert dup_webhook.status_code == 200
    assert dup_webhook.json() == {"received": True, "duplicate": True}

    # 6. Payment detail reflects paid status + events, and PDF receipt now downloads
    detail_resp = client.get(f"/api/v1/payments/{p1['id']}", headers=headers)
    assert detail_resp.status_code == 200
    detail = detail_resp.json()
    assert detail["status"] == "paid"
    assert detail["provider_payment_id"] == "pay_razorpay_upi_001"
    assert len(detail["events"]) == 2  # create + webhook paid

    receipt_resp = client.get(f"/api/v1/payments/{p1['id']}/receipt", headers=headers)
    assert receipt_resp.status_code == 200
    assert receipt_resp.headers["content-type"] == "application/pdf"
    assert receipt_resp.content.startswith(b"%PDF-")


def test_payment_failure_webhook_and_server_reconciliation(client, customer_user, fake_razorpay) -> None:
    headers = auth_header_for(customer_user)
    created = client.post(
        "/api/v1/payments/create-link",
        json={"amount_rupees": 200, "description": "Book order"},
        headers=headers,
    ).json()

    # Failure webhook marks payment failed
    fail_payload = {
        "event": "payment.failed",
        "payload": {
            "payment": {
                "entity": {
                    "id": "pay_fail_1",
                    "error_description": "UPI collect request timed out",
                    "notes": {"local_payment_id": created["id"]},
                }
            }
        },
    }
    raw_fail, sig_fail = sign_razorpay_payload(fail_payload)
    assert (
        client.post(
            "/api/v1/webhooks/razorpay",
            content=raw_fail,
            headers={"X-Razorpay-Signature": sig_fail, "X-Razorpay-Event-Id": "evt_fail_1"},
        ).status_code
        == 200
    )

    detail = client.get(f"/api/v1/payments/{created['id']}", headers=headers).json()
    assert detail["status"] == "failed"
    assert "timed out" in detail["failure_reason"]

    # Create another link and verify server-side sync reconciliation (never trusting browser params)
    created2 = client.post(
        "/api/v1/payments/create-link",
        json={"amount_rupees": 350, "description": "Server sync test"},
        headers=headers,
    ).json()
    fake_razorpay.remote_link_states[created2["provider_link_id"]] = {
        "id": created2["provider_link_id"],
        "status": "paid",
        "payments": [{"payment_id": "pay_reconciled_99", "status": "captured", "created_at": 1760000100}],
    }
    sync_resp = client.post(f"/api/v1/payments/{created2['id']}/sync", headers=headers)
    assert sync_resp.status_code == 200
    assert sync_resp.json()["status"] == "paid"
    assert sync_resp.json()["provider_payment_id"] == "pay_reconciled_99"
