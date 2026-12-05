"""Crowd and waiting-time reports (Feature 07, live crowd monitor).

One row per report. Reports are kept (they are short, timestamped observations) but only the
last ``LIVE_MINUTES`` count as live; older ones are never shown as the current status.
Provenance follows the reporting account; synthetic accounts cannot report on real places
(service guard). Composite keys keep the account and the place in one institution.
"""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKeyConstraint,
    Identity,
    Index,
    Uuid,
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from mealmind_api.db.base import Base
from mealmind_api.db.enums import CrowdLevel, CrowdSource, SyntheticDataset, WaitBand
from mealmind_api.db.types import (
    SYNTHETIC_DATASET_CHECK,
    institution_fk,
    str_enum,
    synthetic_dataset_column,
)


class CrowdReport(Base):
    __tablename__ = "crowd_reports"
    __table_args__ = (
        ForeignKeyConstraint(
            ["user_id", "institution_id"],
            ["users.id", "users.institution_id"],
            name="fk_crowd_reports_user_institution",
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["place_id", "institution_id"],
            ["food_places.id", "food_places.institution_id"],
            name="fk_crowd_reports_place_institution",
            ondelete="CASCADE",
        ),
        Index("ix_crowd_reports_place_reported", "place_id", "reported_at"),
        Index("ix_crowd_reports_user_reported", "user_id", "reported_at"),
        CheckConstraint(SYNTHETIC_DATASET_CHECK, name="synthetic_dataset_consistent"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), primary_key=True)
    place_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    user_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    institution_id: Mapped[int] = institution_fk()
    source: Mapped[CrowdSource] = mapped_column(
        str_enum(CrowdSource, "crowd_report_source"), nullable=False
    )
    level: Mapped[CrowdLevel] = mapped_column(
        str_enum(CrowdLevel, "crowd_report_level"), nullable=False
    )
    wait_band: Mapped[WaitBand] = mapped_column(
        str_enum(WaitBand, "crowd_report_wait_band"), nullable=False
    )
    reported_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    is_synthetic: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=text("false")
    )
    synthetic_dataset: Mapped[SyntheticDataset | None] = synthetic_dataset_column("crowd_report")
