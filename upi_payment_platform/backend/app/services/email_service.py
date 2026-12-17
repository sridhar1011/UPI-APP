from dataclasses import dataclass
from email.message import EmailMessage
import logging
import smtplib
from ..core.config import settings
from ..core.security import mask_email

logger = logging.getLogger(__name__)


@dataclass
class OutboundEmail:
    to_email: str
    subject: str
    body: str
    action_url: str


# In-memory capture used in automated tests or local dev inspection when SMTP is unconfigured.
_dev_outbox: list[OutboundEmail] = []


def get_dev_outbox() -> list[OutboundEmail]:
    return list(_dev_outbox)


def clear_dev_outbox() -> None:
    _dev_outbox.clear()


def _deliver_email(to_email: str, subject: str, body: str, action_url: str) -> None:
    if settings.smtp_host:
        msg = EmailMessage()
        msg["Subject"] = subject
        msg["From"] = settings.smtp_from_email
        msg["To"] = to_email
        msg.set_content(body)
        with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=10) as client:
            if settings.smtp_use_tls:
                client.starttls()
            if settings.smtp_username and settings.smtp_password:
                client.login(settings.smtp_username, settings.smtp_password)
            client.send_message(msg)
        logger.info("Sent email notification to %s (%s)", mask_email(to_email), subject)
        return

    # Local dev / test fallback when SMTP_HOST is not configured
    _dev_outbox.append(OutboundEmail(to_email=to_email, subject=subject, body=body, action_url=action_url))
    if settings.environment == "development":
        # Never print raw secret tokens in staging/production logs; only helpful in local dev mode.
        logger.info("DEV EMAIL OUTBOX [%s] to=%s url=%s", subject, mask_email(to_email), action_url)
    else:
        logger.info("Email queued in test outbox [%s] to=%s", subject, mask_email(to_email))


def send_verification_email(to_email: str, full_name: str, raw_token: str) -> None:
    verify_url = f"{settings.frontend_url.rstrip('/')}/verify-email?token={raw_token}"
    subject = f"{settings.app_name} — Verify your email address"
    body = (
        f"Hello {full_name},\n\n"
        f"Please verify your email address by opening the link below:\n"
        f"{verify_url}\n\n"
        f"This link expires in {settings.email_verification_hours} hours.\n"
        f"If you did not create this account, you can safely ignore this message.\n"
    )
    _deliver_email(to_email, subject, body, verify_url)


def send_password_reset_email(to_email: str, full_name: str, raw_token: str) -> None:
    reset_url = f"{settings.frontend_url.rstrip('/')}/reset-password?token={raw_token}"
    subject = f"{settings.app_name} — Password reset request"
    body = (
        f"Hello {full_name},\n\n"
        f"We received a request to reset your password. Open the link below to set a new password:\n"
        f"{reset_url}\n\n"
        f"This link expires in {settings.password_reset_minutes} minutes.\n"
        f"If you did not request a password reset, please ignore this message.\n"
    )
    _deliver_email(to_email, subject, body, reset_url)
