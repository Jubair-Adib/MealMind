"""Email delivery abstraction.

Phase 2 ships no real provider. `dev_outbox` writes each message as a JSON file under
`.tmp/mail/` (gitignored, owner-only permissions) so developers and E2E tests can follow
verification links. `disabled` drops messages. Production must plug in a real provider;
Settings validation forbids `dev_outbox` outside development/test.
"""

from __future__ import annotations

import json
import logging
import os
import uuid
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from pathlib import Path

from mealmind_api.core.config import REPO_ROOT, Settings

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class EmailMessage:
    to: str
    subject: str
    body: str
    kind: str


def _outbox_dir(settings: Settings) -> Path:
    path = Path(settings.dev_mail_outbox_dir)
    return path if path.is_absolute() else REPO_ROOT / path


def send_email(message: EmailMessage, settings: Settings) -> None:
    if settings.email_backend == "dev_outbox" and settings.is_dev_like:
        outbox = _outbox_dir(settings)
        outbox.mkdir(parents=True, exist_ok=True, mode=0o700)
        stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%S%f")
        target = outbox / f"{stamp}-{uuid.uuid4().hex[:8]}.json"
        fd = os.open(target, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump({**asdict(message), "created_at": stamp}, fh, ensure_ascii=False, indent=2)
        logger.info("Dev email written to outbox (%s)", message.kind)
        return
    # Never log the recipient or body (they may contain tokens/personal data).
    logger.warning("Email delivery is not configured; %s message dropped", message.kind)
