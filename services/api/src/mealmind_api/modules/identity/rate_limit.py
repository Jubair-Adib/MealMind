"""Database-backed fixed-window rate limiting for authentication endpoints.

Shared by every API worker (state lives in PostgreSQL). Keys are HMAC digests, so neither IP
addresses nor email addresses are stored.
"""

from __future__ import annotations

import random
from datetime import UTC, datetime, timedelta

from sqlalchemy import delete
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from mealmind_api.core.config import Settings
from mealmind_api.core.errors import RateLimitedError
from mealmind_api.modules.identity.models import AuthRateLimit
from mealmind_api.modules.identity.security import keyed_digest


def _window_start(now: datetime, window_seconds: int) -> datetime:
    epoch = int(now.timestamp())
    return datetime.fromtimestamp(epoch - epoch % window_seconds, tz=UTC)


def consume(
    db: Session,
    settings: Settings,
    *,
    scope: str,
    key: str,
    window_seconds: int | None = None,
    now: datetime | None = None,
) -> tuple[int, datetime, int]:
    """Count one hit in the current fixed window; returns (hits, window_start, window)."""
    now = now or datetime.now(UTC)
    window = window_seconds or settings.rate_limit_window_seconds
    start = _window_start(now, window)
    bucket = keyed_digest(f"{scope}:{key}", settings)
    stmt = (
        insert(AuthRateLimit)
        .values(bucket=bucket, window_start=start, hits=1)
        .on_conflict_do_update(
            index_elements=[AuthRateLimit.bucket, AuthRateLimit.window_start],
            set_={"hits": AuthRateLimit.hits + 1},
        )
        .returning(AuthRateLimit.hits)
    )
    hits = int(db.execute(stmt).scalar_one())
    if random.random() < 0.01:  # noqa: S311 - opportunistic cleanup, not security-relevant
        db.execute(
            delete(AuthRateLimit).where(AuthRateLimit.window_start < now - timedelta(days=2))
        )
    db.commit()
    return hits, start, window


def try_consume(
    db: Session, settings: Settings, *, scope: str, key: str, limit: int, window_seconds: int
) -> bool:
    """Non-raising budget check (e.g. external provider quotas): True if within the limit."""
    hits, _, _ = consume(db, settings, scope=scope, key=key, window_seconds=window_seconds)
    return hits <= limit


def enforce_rate_limit(
    db: Session,
    settings: Settings,
    *,
    scope: str,
    key: str,
    limit: int,
    now: datetime | None = None,
) -> None:
    """Count one attempt and raise 429 once `limit` attempts happened in this window.

    The counter is committed immediately so failed attempts count even when the request
    later fails (e.g. wrong password).
    """
    now = now or datetime.now(UTC)
    hits, start, window = consume(db, settings, scope=scope, key=key, now=now)
    if hits > limit:
        retry_after = max(1, int((start + timedelta(seconds=window) - now).total_seconds()))
        raise RateLimitedError(
            "Too many attempts. Please wait and try again.",
            headers={"Retry-After": str(retry_after)},
        )
