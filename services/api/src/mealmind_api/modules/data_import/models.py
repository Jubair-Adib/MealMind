"""Import batches: provenance record of every committed dataset import."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Integer, String, Text, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from mealmind_api.db.base import Base
from mealmind_api.db.enums import ImportKind
from mealmind_api.db.types import str_enum, uuid_pk


class ImportBatch(Base):
    """One committed CSV import. The original file is kept verbatim (non-destructive)."""

    __tablename__ = "import_batches"
    __table_args__ = (
        CheckConstraint("char_length(content_sha256) = 64", name="sha256_length"),
        CheckConstraint(
            "row_count >= 0 AND created_count >= 0 AND updated_count >= 0 "
            "AND unchanged_count >= 0 "
            "AND created_count + updated_count + unchanged_count = row_count",
            name="counts_consistent",
        ),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    kind: Mapped[ImportKind] = mapped_column(str_enum(ImportKind, "import_kind"), nullable=False)
    filename: Mapped[str] = mapped_column(String(255), nullable=False)
    # Identical files (same kind + SHA-256) are imported once; re-submission is a no-op.
    content_sha256: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    raw_content: Mapped[str] = mapped_column(Text, nullable=False)
    row_count: Mapped[int] = mapped_column(Integer, nullable=False)
    created_count: Mapped[int] = mapped_column(Integer, nullable=False)
    updated_count: Mapped[int] = mapped_column(Integer, nullable=False)
    unchanged_count: Mapped[int] = mapped_column(Integer, nullable=False)
    summary: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    imported_by_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL")
    )
    committed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
