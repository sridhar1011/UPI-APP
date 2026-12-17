"""CLI utility to create or promote a platform administrator securely in MongoDB."""
import argparse
import getpass
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.core.database import ensure_indexes_and_validators, get_database
from app.core.security import hash_password, now_utc, validate_password_complexity
from app.models import User
from app.services.seed import ensure_default_roles


def main() -> None:
    parser = argparse.ArgumentParser(description="Create or promote an admin account.")
    parser.add_argument("--email", required=True, help="Admin email address")
    parser.add_argument("--name", default="Platform Admin", help="Full name")
    parser.add_argument("--password", default=None, help="Admin password (prompted if omitted)")
    args = parser.parse_args()

    password = args.password or getpass.getpass("Enter admin password (min 12 chars, mixed complexity): ")
    validate_password_complexity(password)

    db = get_database()
    ensure_indexes_and_validators(db)
    roles = ensure_default_roles(db)
    email = args.email.lower().strip()
    existing = db.users.find_one({"email": email})
    if existing:
        db.users.update_one(
            {"_id": existing["_id"]},
            {
                "$set": {
                    "role_id": str(roles["admin"].id),
                    "is_active": True,
                    "is_email_verified": True,
                    "password_hash": hash_password(password),
                    "updated_at": now_utc(),
                }
            },
        )
        print(f"Promoted existing user {email} to admin.")
        return

    admin = User(
        email=email,
        full_name=args.name,
        password_hash=hash_password(password),
        role_id=roles["admin"].id,
        is_active=True,
        is_email_verified=True,
    )
    db.users.insert_one(admin.to_mongo())
    print(f"Created admin user {email}.")


if __name__ == "__main__":
    main()
