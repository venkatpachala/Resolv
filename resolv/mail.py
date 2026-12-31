"""Email for owners. With SMTP_HOST set it sends through the legacy mailer; without it (local
development) it writes the message to the log, so the reset link can be opened from logs/dev.log."""
from __future__ import annotations

from observability.logging import get_logger
from resolv.config import env

logger = get_logger("resolv.mail")


def send(to: str, subject: str, text: str) -> None:
    if env("SMTP_HOST"):
        from controlplane.mail import send_email

        send_email(to, subject, text)
        return
    from controlplane.settings import production

    if production():  # never put a reset link in production logs
        logger.error("email not sent: SMTP_HOST is not set (subject: %s)", subject)
        return
    logger.info("email not sent (no SMTP_HOST); local copy follows\nTo: %s\nSubject: %s\n\n%s", to, subject, text)
