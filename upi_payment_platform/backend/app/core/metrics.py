from prometheus_client import Counter
from prometheus_fastapi_instrumentator import Instrumentator

PAYMENTS_CREATED = Counter(
    "upi_payments_created_total",
    "Total payment links created or attempted",
    ["status", "upi_only"],
)

WEBHOOKS_PROCESSED = Counter(
    "upi_webhooks_received_total",
    "Total Razorpay webhooks received",
    ["event_type", "outcome"],
)

REFUNDS_INITIATED = Counter(
    "upi_refunds_initiated_total",
    "Total payment refunds initiated",
    ["status"],
)

AUTH_EVENTS = Counter(
    "upi_auth_events_total",
    "Total authentication lifecycle events",
    ["event", "outcome"],
)


def setup_metrics(app) -> None:
    """Attach Prometheus HTTP instrumentation and expose /metrics."""
    Instrumentator(
        should_group_status_codes=True,
        should_ignore_untemplated=True,
        excluded_handlers=["/metrics", "/health", "/ready"],
    ).instrument(app).expose(app, endpoint="/metrics", include_in_schema=False)
