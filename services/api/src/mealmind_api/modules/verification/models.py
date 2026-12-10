"""DU-student verification requests (separate from email/account verification)."""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    String,
    Text,
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from mealmind_api.db.base import Base
from mealmind_api.db.enums import VerificationEvidenceType, VerificationRequestStatus
from mealmind_api.db.types import TimestampMixin, institution_fk, str_enum, uuid_pk


class StudentVerificationRequest(TimestampMixin, Base):
    """LEGACY: document-based DU verification requests, retired by ADR 0023.

    Students are now verified by confirming an institutional email address. The table (and the
    ID-proof columns of migration 0020) is kept so no historical row is deleted without an
    explicitly approved migration; no API, service or page reads or writes it.
    """

    __tablename__ = "student_verification_requests"
    __table_args__ = (
        CheckConstraint(
            "char_length(btrim(evidence_description)) BETWEEN 10 AND 1000",
            name="evidence_description_length",
        ),
        CheckConstraint(
            "status NOT IN ('approved', 'rejected') OR (reviewed_by_id IS NOT NULL "
            "AND reviewed_at IS NOT NULL AND char_length(btrim(decision_note)) >= 3)",
            name="decision_requires_reviewer",
        ),
        CheckConstraint(
            "status <> 'pending' OR (reviewed_by_id IS NULL AND reviewed_at IS NULL)",
            name="pending_not_reviewed",
        ),
        CheckConstraint(
            "reviewed_by_id IS NULL OR reviewed_by_id <> user_id", name="no_self_review"
        ),
        Index(
            "uq_student_verification_requests_one_pending",
            "user_id",
            unique=True,
            postgresql_where=text("status = 'pending'"),
        ),
        Index("ix_student_verification_requests_status_submitted", "status", "submitted_at"),
        # Requests are decided under the applicant's institution's verification policy.
        ForeignKeyConstraint(
            ["user_id", "institution_id"],
            ["users.id", "users.institution_id"],
            name="fk_student_verification_requests_user_institution",
            onupdate="CASCADE",
        ),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    institution_id: Mapped[int] = institution_fk()
    evidence_type: Mapped[VerificationEvidenceType] = mapped_column(
        str_enum(VerificationEvidenceType, "verification_evidence_type"), nullable=False
    )
    evidence_description: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[VerificationRequestStatus] = mapped_column(
        str_enum(VerificationRequestStatus, "verification_request_status"),
        nullable=False,
        default=VerificationRequestStatus.PENDING,
        server_default=VerificationRequestStatus.PENDING.value,
    )
    submitted_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    reviewed_by_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT")
    )
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    decision_note: Mapped[str | None] = mapped_column(String(1000))
    proof_file_key: Mapped[str | None] = mapped_column(String(255))
    proof_original_name: Mapped[str | None] = mapped_column(String(255))
    proof_content_type: Mapped[str | None] = mapped_column(String(64))
    proof_size_bytes: Mapped[int | None] = mapped_column(Integer)
