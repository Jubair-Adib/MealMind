"""Email delivery abstraction.

Backends (``EMAIL_BACKEND``):

* ``dev_outbox`` writes each message as a JSON file under `.tmp/mail/` (gitignored, owner-only
  permissions) so developers and E2E tests can follow verification links. Development/test
  only; Settings validation forbids it elsewhere.
* ``smtp`` sends real email through an SMTP server (Python standard library, no extra
  dependency), e.g. Gmail with an App Password: STARTTLS on port 587, or implicit TLS on 465.
  Certificates are always verified.
* ``disabled`` drops messages.

Recipients, bodies and credentials are never logged (bodies carry one-time tokens).
"""

from __future__ import annotations

import json
import logging
import os
import smtplib
import ssl
import uuid
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from email.message import EmailMessage as MimeMessage
from email.utils import formatdate, make_msgid
from pathlib import Path
from typing import Literal

from mealmind_api.core.config import REPO_ROOT, Settings
from mealmind_api.core.errors import AppError

logger = logging.getLogger(__name__)


class EmailDeliveryError(AppError):
    """The mail server could not be reached or refused the message."""

    status_code = 503
    code = "email_unavailable"


@dataclass(frozen=True)
class EmailMessage:
    to: str
    subject: str
    body: str
    kind: str


def _outbox_dir(settings: Settings) -> Path:
    path = Path(settings.dev_mail_outbox_dir)
    return path if path.is_absolute() else REPO_ROOT / path


def _write_outbox(message: EmailMessage, settings: Settings) -> None:
    outbox = _outbox_dir(settings)
    outbox.mkdir(parents=True, exist_ok=True, mode=0o700)
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%S%f")
    target = outbox / f"{stamp}-{uuid.uuid4().hex[:8]}.json"
    fd = os.open(target, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as fh:
        json.dump({**asdict(message), "created_at": stamp}, fh, ensure_ascii=False, indent=2)
    logger.info("Dev email written to outbox (%s)", message.kind)


def build_mime(message: EmailMessage, settings: Settings) -> MimeMessage:
    mime = MimeMessage()
    mime["From"] = settings.smtp_from or ""
    mime["To"] = message.to
    mime["Subject"] = message.subject
    mime["Date"] = formatdate(localtime=False, usegmt=True)
    sender_domain = (settings.smtp_from or "mealmind.local").rsplit("@", 1)[-1].strip(">")
    mime["Message-ID"] = make_msgid(domain=sender_domain)
    mime.set_content(message.body)
    return mime


_SYSTEM_CA_BUNDLES = (
    "/etc/ssl/cert.pem",  # macOS / BSD
    "/etc/ssl/certs/ca-certificates.crt",  # Debian / Ubuntu
    "/etc/pki/tls/certs/ca-bundle.crt",  # RHEL / Fedora
)


def _smtp_ssl_context() -> ssl.SSLContext:
    """Return a verifying TLS context, falling back to the OS CA bundle when Python has none."""
    context = ssl.create_default_context()
    if context.cert_store_stats().get("x509_ca", 0) == 0:
        for candidate in _SYSTEM_CA_BUNDLES:
            if Path(candidate).is_file():
                context.load_verify_locations(cafile=candidate)
                break
    return context


def _send_smtp(message: EmailMessage, settings: Settings) -> None:
    host = settings.smtp_host or ""
    context = _smtp_ssl_context()
    timeout = settings.smtp_timeout_seconds
    try:
        smtp: smtplib.SMTP
        if settings.smtp_port == 465:
            smtp = smtplib.SMTP_SSL(host, settings.smtp_port, timeout=timeout, context=context)
        else:
            smtp = smtplib.SMTP(host, settings.smtp_port, timeout=timeout)
        with smtp:
            if settings.smtp_port != 465:
                smtp.starttls(context=context)
            if settings.smtp_username and settings.smtp_password:
                smtp.login(settings.smtp_username, settings.smtp_password.get_secret_value())
            smtp.send_message(build_mime(message, settings))
    except (smtplib.SMTPException, OSError) as exc:
        # The exception type only: messages can echo addresses or server replies.
        logger.warning("SMTP delivery failed for %s message (%s)", message.kind, type(exc).__name__)
        raise EmailDeliveryError(
            "The email could not be sent right now. Please try again in a few minutes."
        ) from exc
    logger.info("Email sent via SMTP (%s)", message.kind)


def delivery_mode(settings: Settings) -> Literal["email", "dev_outbox", "disabled"]:
    """Where messages go with these settings (shown to the user after a resend)."""
    if settings.email_backend == "dev_outbox" and settings.is_dev_like:
        return "dev_outbox"
    if settings.email_backend == "smtp":
        return "email"
    return "disabled"


def send_email(message: EmailMessage, settings: Settings) -> None:
    if settings.email_backend == "dev_outbox" and settings.is_dev_like:
        _write_outbox(message, settings)
        return
    if settings.email_backend == "smtp":
        _send_smtp(message, settings)
        return
    logger.warning("Email delivery is not configured; %s message dropped", message.kind)
