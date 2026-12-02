"""Write audit events. Callers must never pass secrets, raw IPs or evidence text in details."""

from __future__ import annotations

import uuid
from typing import Any, Literal

from sqlalchemy.orm import Session

from mealmind_api.core.request_context import get_request_id
from mealmind_api.modules.audit.models import AuditLog

Outcome = Literal["success", "failure", "denied"]


def record_audit(
    db: Session,
    action: str,
    *,
    outcome: Outcome = "success",
    actor_id: uuid.UUID | None = None,
    target_type: str | None = None,
    target_id: str | uuid.UUID | None = None,
    details: dict[str, Any] | None = None,
) -> None:
    """Add an audit row to the current transaction (the caller commits)."""
    db.add(
        AuditLog(
            action=action,
            outcome=outcome,
            actor_user_id=actor_id,
            target_type=target_type,
            target_id=str(target_id) if target_id is not None else None,
            request_id=get_request_id(),
            details=details or {},
        )
    )
