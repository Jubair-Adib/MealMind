"""Provenance of generated synthetic datasets."""

from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy import BigInteger, CheckConstraint, String
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from mealmind_api.db.base import Base
from mealmind_api.db.enums import SyntheticDataset
from mealmind_api.db.types import CreatedAtMixin, str_enum, uuid_pk


class SyntheticDatasetRun(CreatedAtMixin, Base):
    """One successful generation of a synthetic dataset (machine-readable provenance)."""

    __tablename__ = "synthetic_dataset_runs"
    __table_args__ = (CheckConstraint("char_length(content_sha256) = 64", name="sha256_length"),)

    id: Mapped[uuid.UUID] = uuid_pk()
    dataset: Mapped[SyntheticDataset] = mapped_column(
        str_enum(SyntheticDataset, "synthetic_dataset_run_dataset"), nullable=False, index=True
    )
    generator_version: Mapped[str] = mapped_column(String(32), nullable=False)
    seed: Mapped[int] = mapped_column(BigInteger, nullable=False)
    # Generation parameters and resulting row counts.
    parameters: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    counts: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    # Hash of the generated content: equal seeds + versions must give equal hashes.
    content_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
