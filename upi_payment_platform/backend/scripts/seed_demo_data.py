"""Populate realistic local demo/sandbox data across all 7 PostgreSQL tables.

Refuses to run in staging/production environments.
"""
from datetime import timedelta
import sys
import uuid
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy import select
from app.core.config import settings
from app.core.database import SessionLocal
from app.core.security import hash_password, now_utc
from app.models import AuditLog, Payment, PaymentEvent, Refund, User
from app.services.seed import ensure_default_roles


def main() -> None:
    if settings.is_production:
        raise SystemExit("Refusing to seed demo data in staging/production.")

    now = now_utc()
    with SessionLocal() as db:
        roles = ensure_default_roles(db)

        def get_or_create_user(email: str, full_name: str, role_name: str, business: str | None = None) -> User:
            existing = db.scalar(select(User).where(User.email == email))
            if existing:
                return existing
            user = User(
                role_id=roles[role_name].id,
                email=email,
                full_name=full_name,
                phone="+919876543210",
                business_name=business,
                password_hash=hash_password("DemoUser!2026"),
                is_active=True,
                is_email_verified=True,
                last_login_at=now - timedelta(hours=2),
            )
            db.add(user)
            db.flush()
            return user

        admin = get_or_create_user("admin@example.com", "Platform Admin", "admin", "UPIPay Ops")
        support = get_or_create_user("support@example.com", "Neha Kulkarni", "support", "UPIPay Support")
        merchant1 = get_or_create_user("aarav.merchant@example.com", "Aarav Sharma", "customer", "Sharma Digital UPI")
        merchant2 = get_or_create_user("priya.store@example.com", "Priya Nair", "customer", "Nair Organic Mart")

        # Skip if demo payments already exist
        if db.scalar(select(Payment).where(Payment.provider_reference == "demo_ref_paid_001")):
            db.commit()
            print("Demo data already exists in database.")
            return

        samples = [
            {
                "user": merchant1,
                "ref": "demo_ref_paid_001",
                "plink": "plink_demo_001",
                "pay_id": "pay_demo_upi_001",
                "amount": 149900,
                "refunded": 0,
                "desc": "Invoice #1041 - Annual SaaS License",
                "payer": "Rohan Verma",
                "status": "paid",
                "days_ago": 3,
                "event": "payment_link.paid",
            },
            {
                "user": merchant1,
                "ref": "demo_ref_paid_002",
                "plink": "plink_demo_002",
                "pay_id": "pay_demo_upi_002",
                "amount": 55000,
                "refunded": 0,
                "desc": "Order #882 - Bluetooth Keyboard",
                "payer": "Ananya Joshi",
                "status": "paid",
                "days_ago": 1,
                "event": "payment_link.paid",
            },
            {
                "user": merchant2,
                "ref": "demo_ref_refunded_003",
                "plink": "plink_demo_003",
                "pay_id": "pay_demo_upi_003",
                "amount": 80000,
                "refunded": 30000,
                "desc": "Grocery Basket #519 (Partial Refund)",
                "payer": "Vikram Mehta",
                "status": "partially_refunded",
                "days_ago": 2,
                "event": "payment_link.paid",
            },
            {
                "user": merchant2,
                "ref": "demo_ref_created_004",
                "plink": "plink_demo_004",
                "pay_id": None,
                "amount": 25000,
                "refunded": 0,
                "desc": "Pending UPI Collect - Order #520",
                "payer": "Sneha Rao",
                "status": "created",
                "days_ago": 0,
                "event": "payment_link.created",
            },
            {
                "user": merchant1,
                "ref": "demo_ref_failed_005",
                "plink": "plink_demo_005",
                "pay_id": "pay_demo_upi_005",
                "amount": 120000,
                "refunded": 0,
                "desc": "Order #883 - UPI Timeout Demo",
                "payer": "Karan Gill",
                "status": "failed",
                "days_ago": 4,
                "event": "payment.failed",
            },
        ]

        created_payments: dict[str, Payment] = {}
        for item in samples:
            ts = now - timedelta(days=item["days_ago"], hours=1)
            p = Payment(
                user_id=item["user"].id,
                idempotency_key=f"seed-{item['ref']}",
                amount_paise=item["amount"],
                refunded_paise=item["refunded"],
                currency="INR",
                description=item["desc"],
                customer_name=item["payer"],
                customer_email=f"{item['payer'].lower().replace(' ', '.')}@example.com",
                customer_phone="+919811122233",
                upi_only=True,
                provider="razorpay",
                provider_link_id=item["plink"],
                provider_payment_id=item["pay_id"],
                provider_reference=item["ref"],
                payment_url=f"https://rzp.io/i/{item['ref'][-6:]}",
                status=item["status"],
                failure_reason="UPI collect request expired before approval" if item["status"] == "failed" else None,
                paid_at=ts if item["status"] in {"paid", "partially_refunded"} else None,
                created_at=ts,
                updated_at=ts,
            )
            db.add(p)
            db.flush()
            created_payments[item["ref"]] = p

            db.add(
                PaymentEvent(
                    provider_event_id=f"evt_seed_{item['ref']}",
                    payment_id=p.id,
                    event_type=item["event"],
                    source="webhook" if item["status"] != "created" else "system",
                    payload_summary={"status": item["status"], "provider_link_id": item["plink"]},
                    received_at=ts,
                )
            )

        refunded_payment = created_payments["demo_ref_refunded_003"]
        refund = Refund(
            payment_id=refunded_payment.id,
            initiated_by_user_id=admin.id,
            idempotency_key="seed-refund-003",
            provider_refund_id="rfnd_demo_003",
            amount_paise=30000,
            reason="Out-of-stock item partial refund",
            status="processed",
            created_at=now - timedelta(days=1),
        )
        db.add(refund)
        db.flush()

        db.add(
            AuditLog(
                actor_user_id=admin.id,
                action="payment.refund_initiated",
                resource_type="refund",
                resource_id=str(refund.id),
                ip_address="127.0.0.1",
                request_id=str(uuid.uuid4()),
                details={"payment_id": str(refunded_payment.id), "amount_paise": 30000},
            )
        )
        db.add(
            AuditLog(
                actor_user_id=support.id,
                action="admin.dashboard_viewed",
                resource_type="dashboard",
                ip_address="127.0.0.1",
                request_id=str(uuid.uuid4()),
                details={"note": "Seeded sample support audit event"},
            )
        )

        db.commit()
        print("Seeded sample PostgreSQL records across roles, users, payments, payment_events, refunds, and audit_logs.")


if __name__ == "__main__":
    main()
