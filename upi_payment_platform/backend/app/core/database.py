from collections.abc import Generator
from pymongo import ASCENDING, DESCENDING, MongoClient
from pymongo.database import Database
from pymongo.errors import CollectionInvalid, OperationFailure
from .config import settings


def build_mongo_client(uri: str | None = None) -> MongoClient:
    """Create a timezone-aware PyMongo client with connection pooling."""
    return MongoClient(
        uri or settings.mongodb_uri,
        maxPoolSize=settings.mongodb_max_pool_size,
        minPoolSize=settings.mongodb_min_pool_size,
        tz_aware=True,
        serverSelectionTimeoutMS=5000,
    )


mongo_client: MongoClient = build_mongo_client()


def get_database() -> Database:
    """Return the configured MongoDB database instance."""
    return mongo_client[settings.mongodb_db_name]


def get_db() -> Generator[Database, None, None]:
    """Yield the MongoDB database per request."""
    yield get_database()


def _ensure_collection_validator(db: Database, name: str, validator: dict) -> None:
    try:
        db.create_collection(name, validator=validator)
    except CollectionInvalid:
        try:
            db.command("collMod", name, validator=validator)
        except OperationFailure:
            pass


def ensure_indexes_and_validators(db: Database) -> None:
    """Create MongoDB JSON schema validators and unique/query indexes idempotently."""
    _ensure_collection_validator(
        db,
        "payments",
        {
            "$jsonSchema": {
                "bsonType": "object",
                "required": ["_id", "user_id", "idempotency_key", "amount_paise", "refunded_paise", "currency"],
                "properties": {
                    "amount_paise": {"bsonType": "int", "minimum": 1},
                    "refunded_paise": {"bsonType": "int", "minimum": 0},
                    "currency": {"enum": ["INR"]},
                },
            }
        },
    )
    _ensure_collection_validator(
        db,
        "refunds",
        {
            "$jsonSchema": {
                "bsonType": "object",
                "required": ["_id", "payment_id", "initiated_by_user_id", "idempotency_key", "amount_paise"],
                "properties": {
                    "amount_paise": {"bsonType": "int", "minimum": 1},
                },
            }
        },
    )

    db.roles.create_index([("name", ASCENDING)], unique=True, name="uq_roles_name")

    db.users.create_index([("email", ASCENDING)], unique=True, name="uq_users_email")
    db.users.create_index([("role_id", ASCENDING)], name="ix_users_role_id")
    db.users.create_index([("email_verification_token_hash", ASCENDING)], name="ix_users_email_verify_hash")
    db.users.create_index([("password_reset_token_hash", ASCENDING)], name="ix_users_pw_reset_hash")

    db.refresh_tokens.create_index([("token_hash", ASCENDING)], unique=True, name="uq_refresh_token_hash")
    db.refresh_tokens.create_index([("user_id", ASCENDING)], name="ix_refresh_user_id")
    db.refresh_tokens.create_index([("family_id", ASCENDING)], name="ix_refresh_family_id")
    db.refresh_tokens.create_index([("is_revoked", ASCENDING)], name="ix_refresh_is_revoked")
    db.refresh_tokens.create_index([("expires_at", ASCENDING)], name="ix_refresh_expires_at")

    db.payments.create_index(
        [("user_id", ASCENDING), ("idempotency_key", ASCENDING)],
        unique=True,
        name="uq_payment_user_idempotency",
    )
    db.payments.create_index([("provider_reference", ASCENDING)], unique=True, name="uq_payment_provider_reference")
    db.payments.create_index(
        [("provider_link_id", ASCENDING)],
        unique=True,
        partialFilterExpression={"provider_link_id": {"$type": "string"}},
        name="uq_payment_provider_link_id",
    )
    db.payments.create_index(
        [("provider_qr_id", ASCENDING)],
        unique=True,
        partialFilterExpression={"provider_qr_id": {"$type": "string"}},
        name="uq_payment_provider_qr_id",
    )
    db.payments.create_index([("provider_payment_id", ASCENDING)], name="ix_payments_provider_payment_id")
    db.payments.create_index([("status", ASCENDING)], name="ix_payments_status")
    db.payments.create_index([("user_id", ASCENDING), ("created_at", DESCENDING)], name="ix_payments_user_created")
    db.payments.create_index([("created_at", DESCENDING)], name="ix_payments_created_at")

    db.payment_events.create_index(
        [("provider_event_id", ASCENDING)],
        unique=True,
        name="uq_payment_event_provider_event_id",
    )
    db.payment_events.create_index([("payment_id", ASCENDING)], name="ix_payment_events_payment_id")
    db.payment_events.create_index([("event_type", ASCENDING)], name="ix_payment_events_event_type")
    db.payment_events.create_index([("received_at", DESCENDING)], name="ix_payment_events_received_at")

    db.refunds.create_index([("idempotency_key", ASCENDING)], unique=True, name="uq_refunds_idempotency_key")
    db.refunds.create_index(
        [("provider_refund_id", ASCENDING)],
        unique=True,
        partialFilterExpression={"provider_refund_id": {"$type": "string"}},
        name="uq_refunds_provider_refund_id",
    )
    db.refunds.create_index([("payment_id", ASCENDING)], name="ix_refunds_payment_id")
    db.refunds.create_index([("initiated_by_user_id", ASCENDING)], name="ix_refunds_initiated_by")
    db.refunds.create_index([("status", ASCENDING)], name="ix_refunds_status")

    db.audit_logs.create_index([("actor_user_id", ASCENDING)], name="ix_audit_actor_user_id")
    db.audit_logs.create_index([("action", ASCENDING)], name="ix_audit_action")
    db.audit_logs.create_index([("resource_type", ASCENDING)], name="ix_audit_resource_type")
    db.audit_logs.create_index([("resource_id", ASCENDING)], name="ix_audit_resource_id")
    db.audit_logs.create_index([("request_id", ASCENDING)], name="ix_audit_request_id")
    db.audit_logs.create_index([("created_at", DESCENDING)], name="ix_audit_created_at")
