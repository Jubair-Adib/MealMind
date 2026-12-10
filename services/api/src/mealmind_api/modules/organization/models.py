"""University reference data (academic units, residential halls) and student profiles."""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Identity,
    Index,
    Integer,
    String,
    UniqueConstraint,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from mealmind_api.db.base import Base
from mealmind_api.db.enums import (
    AcademicUnitKind,
    DataSource,
    DuVerificationStatus,
    LocationMethod,
    Residency,
    SyntheticDataset,
)
from mealmind_api.db.types import (
    SYNTHETIC_DATASET_CHECK,
    GeographyPoint,
    TimestampMixin,
    institution_fk,
    str_enum,
    synthetic_dataset_column,
)


class AcademicUnit(TimestampMixin, Base):
    """A department or institute."""

    __tablename__ = "academic_units"
    __table_args__ = (
        UniqueConstraint("institution_id", "name", name="uq_academic_units_institution_name"),
        UniqueConstraint(
            "institution_id", "short_name", name="uq_academic_units_institution_short_name"
        ),
        UniqueConstraint("id", "institution_id", name="uq_academic_units_id_institution"),
        CheckConstraint(SYNTHETIC_DATASET_CHECK, name="synthetic_dataset_consistent"),
    )

    id: Mapped[int] = mapped_column(Integer, Identity(), primary_key=True)
    institution_id: Mapped[int] = institution_fk()
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    short_name: Mapped[str | None] = mapped_column(String(32))
    kind: Mapped[AcademicUnitKind] = mapped_column(
        str_enum(AcademicUnitKind, "academic_unit_kind"), nullable=False
    )
    faculty_name: Mapped[str | None] = mapped_column(String(200))
    is_active: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default=text("true")
    )
    data_source: Mapped[DataSource] = mapped_column(
        str_enum(DataSource, "academic_unit_data_source"), nullable=False
    )
    is_synthetic: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=text("false")
    )
    synthetic_dataset: Mapped[SyntheticDataset | None] = synthetic_dataset_column("academic_unit")


class ResidentialHall(TimestampMixin, Base):
    __tablename__ = "residential_halls"
    __table_args__ = (
        Index("ix_residential_halls_location", "location", postgresql_using="gist"),
        UniqueConstraint("institution_id", "name", name="uq_residential_halls_institution_name"),
        UniqueConstraint(
            "institution_id", "short_name", name="uq_residential_halls_institution_short_name"
        ),
        UniqueConstraint("id", "institution_id", name="uq_residential_halls_id_institution"),
        CheckConstraint(SYNTHETIC_DATASET_CHECK, name="synthetic_dataset_consistent"),
        CheckConstraint(
            "location IS NULL OR location_method IS NOT NULL", name="location_has_method"
        ),
    )

    id: Mapped[int] = mapped_column(Integer, Identity(), primary_key=True)
    institution_id: Mapped[int] = institution_fk()
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    short_name: Mapped[str | None] = mapped_column(String(32))
    # WGS84 point (SRID 4326); optional until surveyed or taken from a cited reference.
    location: Mapped[object | None] = mapped_column(GeographyPoint())
    location_method: Mapped[LocationMethod | None] = mapped_column(
        str_enum(LocationMethod, "residential_hall_location_method")
    )
    # Citation for externally sourced coordinates, e.g. "OpenStreetMap way 337747606".
    location_source: Mapped[str | None] = mapped_column(String(200))
    is_active: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default=text("true")
    )
    data_source: Mapped[DataSource] = mapped_column(
        str_enum(DataSource, "residential_hall_data_source"), nullable=False
    )
    is_synthetic: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=text("false")
    )
    synthetic_dataset: Mapped[SyntheticDataset | None] = synthetic_dataset_column(
        "residential_hall"
    )


class StudentProfile(TimestampMixin, Base):
    """One-to-one with users. Contains no student ID number (data minimisation)."""

    __tablename__ = "student_profiles"
    __table_args__ = (
        CheckConstraint("char_length(btrim(display_name)) >= 2", name="display_name_min"),
        CheckConstraint(
            "admission_session IS NULL OR admission_session ~ '^[0-9]{4}-[0-9]{2}$'",
            name="admission_session_format",
        ),
        # VERIFIED if and only if a confirmed institutional email address is recorded (ADR 0023).
        CheckConstraint(
            "(du_verification_status = 'verified') = "
            "(du_verified_at IS NOT NULL AND du_verified_email IS NOT NULL)",
            name="du_verified_requires_email",
        ),
        # A profile, its account, department and hall all belong to the same institution.
        ForeignKeyConstraint(
            ["user_id", "institution_id"],
            ["users.id", "users.institution_id"],
            name="fk_student_profiles_user_institution",
            onupdate="CASCADE",
        ),
        ForeignKeyConstraint(
            ["academic_unit_id", "institution_id"],
            ["academic_units.id", "academic_units.institution_id"],
            name="fk_student_profiles_unit_institution",
        ),
        ForeignKeyConstraint(
            ["residential_hall_id", "institution_id"],
            ["residential_halls.id", "residential_halls.institution_id"],
            name="fk_student_profiles_hall_institution",
        ),
    )

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    institution_id: Mapped[int] = institution_fk()
    display_name: Mapped[str] = mapped_column(String(80), nullable=False)
    academic_unit_id: Mapped[int | None] = mapped_column(
        ForeignKey("academic_units.id", ondelete="RESTRICT"), index=True
    )
    residential_hall_id: Mapped[int | None] = mapped_column(
        ForeignKey("residential_halls.id", ondelete="RESTRICT"), index=True
    )
    residency: Mapped[Residency | None] = mapped_column(str_enum(Residency, "residency"))
    admission_session: Mapped[str | None] = mapped_column(String(7))
    du_verification_status: Mapped[DuVerificationStatus] = mapped_column(
        str_enum(DuVerificationStatus, "du_verification_status"),
        nullable=False,
        default=DuVerificationStatus.UNVERIFIED,
        server_default=DuVerificationStatus.UNVERIFIED.value,
    )
    du_verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # The confirmed address that granted VERIFIED; a different current email means unverified.
    du_verified_email: Mapped[str | None] = mapped_column(String(254))
    # Legacy (document review, retired by ADR 0023): never written or read any more.
    du_verification_request_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("student_verification_requests.id", ondelete="RESTRICT")
    )
