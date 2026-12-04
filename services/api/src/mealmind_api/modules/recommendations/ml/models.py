"""Which learned ranker serves each institution (append-only activation log)."""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Index, String, text
from sqlalchemy.orm import Mapped, mapped_column

from mealmind_api.db.base import Base
from mealmind_api.db.types import institution_fk, uuid_pk


class MLModelActivation(Base):
    """One activation decision. The latest row per institution is in force; a row without a
    model means "learned ranking off" (the weighted engine serves). ``artifact_sha256`` pins
    the exact file: the server refuses to load an artifact whose hash differs."""

    __tablename__ = "ml_model_activations"
    __table_args__ = (
        CheckConstraint("action IN ('activate', 'deactivate', 'rollback')", name="action_known"),
        CheckConstraint(
            "(model_version IS NULL) = (artifact_sha256 IS NULL)", name="version_hash_pair"
        ),
        CheckConstraint(
            "(action = 'deactivate') = (model_version IS NULL)", name="deactivate_without_model"
        ),
        CheckConstraint(
            "artifact_sha256 IS NULL OR artifact_sha256 ~ '^[0-9a-f]{64}$'", name="sha256_format"
        ),
        CheckConstraint(
            "model_version IS NULL OR model_version ~ '^[a-z0-9][a-z0-9-]{2,63}$'",
            name="version_format",
        ),
        CheckConstraint("char_length(btrim(reason)) >= 3", name="reason_min"),
        Index("ix_ml_model_activations_institution_created", "institution_id", "created_at"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    institution_id: Mapped[int] = institution_fk()
    model_version: Mapped[str | None] = mapped_column(String(64))
    artifact_sha256: Mapped[str | None] = mapped_column(String(64))
    action: Mapped[str] = mapped_column(String(16), nullable=False)
    reason: Mapped[str] = mapped_column(String(500), nullable=False)
    actor_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    # clock_timestamp(): several decisions in one transaction still get distinct, ordered times.
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=text("clock_timestamp()")
    )
