"""SMTP transport for verification and durable operator notifications."""
from dataclasses import dataclass, field
from email.errors import HeaderParseError
from email.headerregistry import Address
import json
import os
import re
import smtplib
import ssl
from email.message import EmailMessage

import httpx


def send_email(to: str, subject: str, text: str = "", sealed_text: str = "") -> None:
    from controlplane.provenance import current
    if current() != "LIVE":
        raise ValueError("Notification delivery requires qualified LIVE provenance")
    if sealed_text:
        from controlplane.vault import open_seal
        text = open_seal(sealed_text)
    host = os.environ["SMTP_HOST"]
    sender = os.environ["SMTP_FROM"]
    message = EmailMessage()
    message["From"], message["To"], message["Subject"] = sender, to, subject
    message.set_content(text)
    with smtplib.SMTP(host, int(os.getenv("SMTP_PORT", "587")), timeout=10) as smtp:
        smtp.starttls(context=ssl.create_default_context())
        if os.getenv("SMTP_USERNAME"):
            smtp.login(os.environ["SMTP_USERNAME"], os.environ["SMTP_PASSWORD"])
        smtp.send_message(message)


class MailConfigurationError(ValueError):
    """Authentication mail cannot safely run with the configured settings."""


class MailDeliveryError(RuntimeError):
    """An allowlisted error code that can safely be persisted by the worker."""

    def __init__(self, code: str, *, retryable: bool, retry_after: int | None = None):
        super().__init__(code)
        self.code = code
        self.retryable = retryable
        self.retry_after = retry_after


@dataclass(frozen=True)
class AuthMailSettings:
    mode: str
    sender: str = ""
    host: str = ""
    port: int = 0
    tls: str = ""
    username: str = field(default="", repr=False)
    credential: str = field(default="", repr=False)


def _mailbox(value: str) -> Address:
    if not value or len(value) > 254:
        raise ValueError("invalid mailbox")
    try:
        address = Address(addr_spec=value)
    except HeaderParseError:
        raise ValueError("invalid mailbox") from None
    if not address.username or not address.domain or address.addr_spec != value:
        raise ValueError("invalid mailbox")
    return address


def synthetic_mailbox(value: str) -> bool:
    try:
        return _mailbox(value).domain.lower().endswith(".test")
    except ValueError:
        return False


def auth_mail_settings() -> AuthMailSettings:
    """Resolve merchant authentication transport without contacting providers."""
    from controlplane.settings import production

    mode = os.getenv("AUTH_EMAIL_MODE", "disabled")
    if mode == "disabled":
        return AuthMailSettings(mode)
    if mode == "capture":
        if os.getenv("APP_ENV") != "test":
            raise MailConfigurationError("Capture requires the disposable test environment")
        return AuthMailSettings(mode)
    if mode not in {"smtp_sink", "smtp", "resend"}:
        raise MailConfigurationError("Unknown authentication email mode")

    sender = os.getenv("AUTH_EMAIL_FROM", "")
    try:
        _mailbox(sender)
    except ValueError:
        raise MailConfigurationError("Configure an authentication sender address") from None
    if mode == "resend":
        credential = os.getenv("AUTH_RESEND_API_KEY", "").strip()
        if not credential:
            raise MailConfigurationError("Configure an authentication email API key")
        return AuthMailSettings(mode, sender, credential=credential)

    host = os.getenv("AUTH_SMTP_HOST", "")
    tls = os.getenv("AUTH_SMTP_TLS", "starttls")
    username = os.getenv("AUTH_SMTP_USERNAME", "")
    credential = os.getenv("AUTH_SMTP_PASSWORD", "")
    default_port = "1025" if mode == "smtp_sink" else ("465" if tls == "implicit" else "587")
    try:
        port = int(os.getenv("AUTH_SMTP_PORT", default_port))
    except ValueError:
        raise MailConfigurationError("Invalid authentication SMTP port") from None
    if not host or not 1 <= port <= 65535:
        raise MailConfigurationError("Configure an authentication SMTP host and port")
    if mode == "smtp_sink":
        if production() or host not in {"127.0.0.1", "::1"} or username or credential:
            raise MailConfigurationError("SMTP sink requires nonproduction loopback without credentials")
    elif tls not in {"starttls", "implicit"} or not username or not credential:
        raise MailConfigurationError("SMTP email requires verified TLS and authentication credentials")
    return AuthMailSettings(mode, sender, host, port, tls, username, credential)


def _retry_after(response: httpx.Response) -> int | None:
    raw = response.headers.get("retry-after", "")
    return min(int(raw), 3600) if raw.isascii() and raw.isdigit() and len(raw) <= 7 else None


def _resend(settings: AuthMailSettings, *, to: str, subject: str, text: str, key: str) -> str:
    try:
        with httpx.Client(timeout=10.0, trust_env=False, follow_redirects=False) as client:
            with client.stream(
                "POST", "https://api.resend.com/emails",
                headers={"Authorization": f"Bearer {settings.credential}", "Idempotency-Key": key},
                json={"from": settings.sender, "to": [to], "subject": subject, "text": text},
            ) as response:
                status = response.status_code
                if not 200 <= status < 300:
                    retryable = status in {408, 409, 429} or status >= 500
                    code = "provider_retryable" if retryable else "provider_rejected"
                    raise MailDeliveryError(code, retryable=retryable,
                                            retry_after=_retry_after(response))
                content = bytearray()
                for block in response.iter_bytes(chunk_size=4096):
                    content.extend(block)
                    if len(content) > 8192:
                        raise MailDeliveryError("provider_response_invalid", retryable=True)
                try:
                    payload = json.loads(content)
                except (ValueError, UnicodeError):
                    raise MailDeliveryError("provider_response_invalid", retryable=True) from None
                if not isinstance(payload, dict) or not isinstance(payload.get("id"), str) or not payload["id"]:
                    raise MailDeliveryError("provider_response_invalid", retryable=True)
    except httpx.RequestError:
        raise MailDeliveryError("provider_network_failure", retryable=True) from None
    return "provider_accepted"


def _smtp(settings: AuthMailSettings, *, to: str, subject: str, text: str, key: str) -> str:
    try:
        message = EmailMessage()
        message["From"], message["To"], message["Subject"] = settings.sender, to, subject
        suffix = _mailbox(settings.sender).domain
        message["Message-ID"] = f"<{key}@{suffix}>"
        if settings.host.lower().rstrip(".") == "smtp.resend.com":
            message["Resend-Idempotency-Key"] = key
        message.set_content(text)
    except ValueError:
        raise MailDeliveryError("notification_invalid", retryable=False) from None

    sink = settings.mode == "smtp_sink"
    try:
        if not sink and settings.tls == "implicit":
            smtp = smtplib.SMTP_SSL(settings.host, settings.port, timeout=10,
                                    context=ssl.create_default_context())
        else:
            smtp = smtplib.SMTP(settings.host, settings.port, timeout=10)
        try:
            if not sink:
                if settings.tls == "starttls":
                    smtp.starttls(context=ssl.create_default_context())
                smtp.login(settings.username, settings.credential)
            smtp.send_message(message)
        finally:
            # Once DATA is accepted, a broken QUIT cannot trigger a duplicate retry.
            try:
                smtp.quit()
            except (OSError, smtplib.SMTPException):
                smtp.close()
    except smtplib.SMTPRecipientsRefused as exc:
        retryable = any(400 <= code < 500 for code, _ in exc.recipients.values())
        raise MailDeliveryError("smtp_recipient_refused", retryable=retryable) from None
    except smtplib.SMTPResponseException as exc:
        raise MailDeliveryError("smtp_rejected", retryable=400 <= exc.smtp_code < 500) from None
    except (smtplib.SMTPNotSupportedError, ssl.SSLCertVerificationError):
        raise MailDeliveryError("smtp_security_failure", retryable=False) from None
    except (OSError, smtplib.SMTPException):
        raise MailDeliveryError("smtp_network_failure", retryable=True) from None
    return "sink_accepted" if sink else "provider_accepted"


def send_auth_email(settings: AuthMailSettings, *, to: str, subject: str, sealed_text: str,
                    job_id: str, kind: str) -> str:
    """Deliver one eligible merchant-auth job and return an acceptance status."""
    from controlplane.provenance import current
    from controlplane.vault import open_seal

    if current() != "LIVE" or settings.mode not in {"smtp_sink", "smtp", "resend"}:
        raise MailDeliveryError("auth_email_delivery_disabled", retryable=False)
    try:
        _mailbox(to)
        if not sealed_text.startswith("enc:v2:") or not re.fullmatch(r"[0-9a-f]{32}", job_id):
            raise ValueError("invalid sealed message")
        text = open_seal(sealed_text)
        if not text:
            raise ValueError("empty sealed message")
    except ValueError:
        raise MailDeliveryError("notification_invalid", retryable=False) from None
    if settings.mode == "smtp_sink" and not synthetic_mailbox(to):
        raise MailDeliveryError("sink_recipient_not_synthetic", retryable=False)
    if kind == "signup_verification":
        if re.fullmatch(r"[0-9]{6}", text) is None:
            raise MailDeliveryError("notification_invalid", retryable=False)
        text = f"Your Resolv email verification code is {text}. Enter it in the registration page."
    elif kind == "password_reset":
        text = f"Open this link to reset your Resolv password. It expires in 30 minutes.\n\n{text}"
    send = _resend if settings.mode == "resend" else _smtp
    return send(settings, to=to, subject=subject, text=text, key=f"resolv-auth-{job_id}")
