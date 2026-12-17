import logging
import re
import sys
from contextvars import ContextVar
from pythonjsonlogger.json import JsonFormatter

request_id_ctx: ContextVar[str] = ContextVar("request_id", default="-")

_SENSITIVE_PATTERNS = [
    (re.compile(r"(Bearer\s+)[A-Za-z0-9\-_\.=]+", re.IGNORECASE), r"\1[REDACTED]"),
    (re.compile(r"(Basic\s+)[A-Za-z0-9\+/=]+", re.IGNORECASE), r"\1[REDACTED]"),
    (re.compile(r"(rzp_(?:test|live)_)[A-Za-z0-9]+", re.IGNORECASE), r"\1[REDACTED]"),
    (
        re.compile(
            r'("(?:password|secret|token|refresh_token|access_token|secret_key|razorpay_key_secret|razorpay_webhook_secret|upi_pin|otp|cvv|card_number)"\s*:\s*")[^"]*(")',
            re.IGNORECASE,
        ),
        r"\1[REDACTED]\2",
    ),
]


def redact_sensitive_text(text: str) -> str:
    """Mask secrets, bearer/basic tokens, and sensitive payment fields in log strings."""
    result = text
    for pattern, replacement in _SENSITIVE_PATTERNS:
        result = pattern.sub(replacement, result)
    return result


class RedactingContextFilter(logging.Filter):
    """Injects request_id and redacts secrets from log messages and args."""

    def filter(self, record: logging.LogRecord) -> bool:
        record.request_id = request_id_ctx.get("-")
        if isinstance(record.msg, str):
            record.msg = redact_sensitive_text(record.msg)
        if record.args:
            if isinstance(record.args, dict):
                record.args = {
                    k: redact_sensitive_text(str(v)) if isinstance(v, str) else v
                    for k, v in record.args.items()
                }
            elif isinstance(record.args, tuple):
                record.args = tuple(
                    redact_sensitive_text(a) if isinstance(a, str) else a for a in record.args
                )
        return True


def configure_logging(log_level: str = "INFO") -> None:
    """Configure structured JSON logging with secret redaction."""
    root = logging.getLogger()
    root.setLevel(getattr(logging, log_level.upper(), logging.INFO))
    root.handlers.clear()

    handler = logging.StreamHandler(sys.stdout)
    formatter = JsonFormatter(
        "%(asctime)s %(levelname)s %(name)s %(request_id)s %(message)s",
        rename_fields={"levelname": "level", "asctime": "timestamp"},
    )
    handler.setFormatter(formatter)
    handler.addFilter(RedactingContextFilter())
    root.addHandler(handler)

    # Silence noisy third-party loggers from leaking URLs/headers
    logging.getLogger("httpx").setLevel(logging.WARNING)
    logging.getLogger("httpcore").setLevel(logging.WARNING)
