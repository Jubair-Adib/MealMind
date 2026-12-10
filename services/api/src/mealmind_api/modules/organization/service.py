"""Student profile and reference-data logic."""

from __future__ import annotations

import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from mealmind_api.core.errors import AppError, NotFoundError
from mealmind_api.db.enums import DuVerificationStatus, Residency
from mealmind_api.modules.identity import student_email
from mealmind_api.modules.identity.models import User
from mealmind_api.modules.identity.schemas import ProfileOut, ReferenceOut
from mealmind_api.modules.institutions.service import dataset_visible
from mealmind_api.modules.organization.models import AcademicUnit, ResidentialHall, StudentProfile


def get_profile(db: Session, user_id: uuid.UUID) -> StudentProfile | None:
    return db.get(StudentProfile, user_id)


def profile_is_complete(profile: StudentProfile) -> bool:
    return (
        profile.academic_unit_id is not None
        and profile.residency is not None
        and profile.admission_session is not None
        and (profile.residency == Residency.NON_RESIDENT or profile.residential_hall_id is not None)
    )


def to_profile_out(db: Session, profile: StudentProfile) -> ProfileOut:
    user = db.get(User, profile.user_id)
    if user is None:  # profiles are deleted with their account (ON DELETE CASCADE)
        raise NotFoundError("Account not found.")
    unit = db.get(AcademicUnit, profile.academic_unit_id) if profile.academic_unit_id else None
    hall = (
        db.get(ResidentialHall, profile.residential_hall_id)
        if profile.residential_hall_id
        else None
    )
    return ProfileOut(
        display_name=profile.display_name,
        academic_unit=ReferenceOut.model_validate(unit) if unit else None,
        residential_hall=ReferenceOut.model_validate(hall) if hall else None,
        residency=profile.residency,
        admission_session=profile.admission_session,
        du_verification_status=student_email.current_status(profile, user),
        du_verified_at=(
            profile.du_verified_at
            if student_email.current_status(profile, user) == DuVerificationStatus.VERIFIED
            else None
        ),
        student_email_domain_accepted=student_email.domain_is_accepted(
            user.email, student_email.accepted_domains(db, user.institution_id)
        ),
        is_complete=profile_is_complete(profile),
    )


def update_profile(
    db: Session,
    profile: StudentProfile,
    *,
    display_name: str,
    academic_unit_id: int | None,
    residential_hall_id: int | None,
    residency: Residency | None,
    admission_session: str | None,
) -> StudentProfile:
    if academic_unit_id is not None:
        unit = db.get(AcademicUnit, academic_unit_id)
        if unit is None or not unit.is_active or unit.institution_id != profile.institution_id:
            raise NotFoundError(
                "Department or institute not found.", code="academic_unit_not_found"
            )
    if residential_hall_id is not None:
        hall = db.get(ResidentialHall, residential_hall_id)
        if hall is None or not hall.is_active or hall.institution_id != profile.institution_id:
            raise NotFoundError("Residential hall not found.", code="hall_not_found")
    if residency in (Residency.RESIDENT, Residency.ATTACHED) and residential_hall_id is None:
        raise AppError(
            "Select the hall you live in or are attached to.",
            code="hall_required",
            details=[
                {"loc": ["body", "residential_hall_id"], "msg": "Required for this residency."}
            ],
        )
    profile.display_name = display_name.strip()
    profile.academic_unit_id = academic_unit_id
    profile.residential_hall_id = residential_hall_id
    profile.residency = residency
    profile.admission_session = admission_session
    return profile


def list_academic_units(
    db: Session, institution_id: int, datasets: tuple[str, ...]
) -> list[AcademicUnit]:
    return list(
        db.execute(
            select(AcademicUnit)
            .where(
                AcademicUnit.is_active.is_(True),
                AcademicUnit.institution_id == institution_id,
                dataset_visible(AcademicUnit.synthetic_dataset, datasets),
            )
            .order_by(AcademicUnit.name)
        ).scalars()
    )


def list_halls(
    db: Session, institution_id: int, datasets: tuple[str, ...]
) -> list[ResidentialHall]:
    return list(
        db.execute(
            select(ResidentialHall)
            .where(
                ResidentialHall.is_active.is_(True),
                ResidentialHall.institution_id == institution_id,
                dataset_visible(ResidentialHall.synthetic_dataset, datasets),
            )
            .order_by(ResidentialHall.name)
        ).scalars()
    )
