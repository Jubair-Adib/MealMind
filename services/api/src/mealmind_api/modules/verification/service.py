"""DU-student verification workflow.

A student describes the evidence they will present (e.g. their DU ID card, shown in person);
an administrator checks it and records a decision note. An account becomes DU-verified ONLY
through an approved request reviewed by a different, admin user. Email verification is a
separate concern and never implies DU-student status. No DU email domain is required.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import UTC, datetime

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from mealmind_api.core.errors import ConflictError, ForbiddenError, NotFoundError
from mealmind_api.db.enums import (
    DuVerificationStatus,
    VerificationEvidenceType,
    VerificationRequestStatus,
)
from mealmind_api.modules.audit.service import record_audit
from mealmind_api.modules.identity.models import User
from mealmind_api.modules.organization.models import AcademicUnit, StudentProfile
from mealmind_api.modules.organization.service import profile_is_complete
from mealmind_api.modules.verification.models import StudentVerificationRequest


def _profile(db: Session, user_id: uuid.UUID) -> StudentProfile:
    profile = db.get(StudentProfile, user_id, with_for_update=True)
    if profile is None:
        raise NotFoundError("Profile not found.")
    return profile


def list_my_requests(db: Session, user_id: uuid.UUID) -> list[StudentVerificationRequest]:
    return list(
        db.execute(
            select(StudentVerificationRequest)
            .where(StudentVerificationRequest.user_id == user_id)
            .order_by(StudentVerificationRequest.submitted_at.desc())
        ).scalars()
    )


def submit_request(
    db: Session,
    user: User,
    *,
    evidence_type: VerificationEvidenceType,
    evidence_description: str,
) -> StudentVerificationRequest:
    profile = _profile(db, user.id)
    if user.is_synthetic:
        raise ConflictError(
            "Synthetic development accounts cannot be DU-verified.", code="synthetic_account"
        )
    if not profile_is_complete(profile):
        raise ConflictError(
            "Complete your student profile before requesting verification.",
            code="profile_incomplete",
        )
    if profile.du_verification_status == DuVerificationStatus.VERIFIED:
        raise ConflictError("You are already a verified DU student.", code="already_verified")
    if profile.du_verification_status == DuVerificationStatus.PENDING:
        raise ConflictError("You already have a pending request.", code="request_pending")
    request = StudentVerificationRequest(
        user_id=user.id,
        institution_id=user.institution_id,
        evidence_type=evidence_type,
        evidence_description=evidence_description.strip(),
    )
    db.add(request)
    profile.du_verification_status = DuVerificationStatus.PENDING
    db.flush()
    # Evidence text is NOT copied into the audit log (it may contain personal details).
    record_audit(
        db,
        "verification.submitted",
        actor_id=user.id,
        target_type="verification_request",
        target_id=request.id,
        details={"evidence_type": evidence_type.value},
    )
    return request


def withdraw_request(db: Session, user: User, request_id: uuid.UUID) -> StudentVerificationRequest:
    request = db.get(StudentVerificationRequest, request_id, with_for_update=True)
    if request is None or request.user_id != user.id:
        raise NotFoundError("Verification request not found.")
    if request.status != VerificationRequestStatus.PENDING:
        raise ConflictError("Only pending requests can be withdrawn.", code="not_pending")
    request.status = VerificationRequestStatus.WITHDRAWN
    profile = _profile(db, user.id)
    profile.du_verification_status = DuVerificationStatus.UNVERIFIED
    record_audit(
        db,
        "verification.withdrawn",
        actor_id=user.id,
        target_type="verification_request",
        target_id=request.id,
    )
    return request


def decide_request(
    db: Session,
    reviewer: User,
    request_id: uuid.UUID,
    *,
    approve: bool,
    decision_note: str,
) -> StudentVerificationRequest:
    request = db.get(StudentVerificationRequest, request_id, with_for_update=True)
    # Each institution verifies only its own students (under its own policy).
    if request is None or request.institution_id != reviewer.institution_id:
        raise NotFoundError("Verification request not found.")
    if request.user_id == reviewer.id:
        raise ForbiddenError("You cannot review your own verification request.")
    if request.status != VerificationRequestStatus.PENDING:
        raise ConflictError("This request has already been resolved.", code="not_pending")
    applicant = db.get(User, request.user_id)
    if approve and (applicant is None or applicant.is_synthetic):
        raise ConflictError(
            "Synthetic development accounts cannot be DU-verified.", code="synthetic_account"
        )
    now = datetime.now(UTC)
    request.status = (
        VerificationRequestStatus.APPROVED if approve else VerificationRequestStatus.REJECTED
    )
    request.reviewed_by_id = reviewer.id
    request.reviewed_at = now
    request.decision_note = decision_note.strip()
    profile = _profile(db, request.user_id)
    if approve:
        profile.du_verification_status = DuVerificationStatus.VERIFIED
        profile.du_verified_at = now
        profile.du_verification_request_id = request.id
    else:
        profile.du_verification_status = DuVerificationStatus.REJECTED
        profile.du_verified_at = None
        profile.du_verification_request_id = None
    record_audit(
        db,
        "verification.approved" if approve else "verification.rejected",
        actor_id=reviewer.id,
        target_type="verification_request",
        target_id=request.id,
        details={"applicant_id": str(request.user_id)},
    )
    return request


@dataclass(frozen=True)
class ReviewQueueRow:
    request: StudentVerificationRequest
    email: str
    display_name: str | None
    academic_unit: str | None
    is_synthetic: bool


def list_requests(
    db: Session,
    *,
    institution_id: int,
    status: VerificationRequestStatus | None,
    limit: int,
    offset: int,
) -> tuple[list[ReviewQueueRow], int]:
    count = (
        select(func.count())
        .select_from(StudentVerificationRequest)
        .where(StudentVerificationRequest.institution_id == institution_id)
    )
    if status is not None:
        count = count.where(StudentVerificationRequest.status == status)
    stmt = (
        select(
            StudentVerificationRequest,
            User.email,
            StudentProfile.display_name,
            AcademicUnit.name,
            User.is_synthetic,
        )
        .join(User, User.id == StudentVerificationRequest.user_id)
        .outerjoin(StudentProfile, StudentProfile.user_id == User.id)
        .outerjoin(AcademicUnit, AcademicUnit.id == StudentProfile.academic_unit_id)
        .where(StudentVerificationRequest.institution_id == institution_id)
        .order_by(StudentVerificationRequest.submitted_at.asc(), StudentVerificationRequest.id)
        .limit(limit)
        .offset(offset)
    )
    if status is not None:
        stmt = stmt.where(StudentVerificationRequest.status == status)
    rows = [
        ReviewQueueRow(request=r, email=e, display_name=d, academic_unit=u, is_synthetic=s)
        for r, e, d, u, s in db.execute(stmt).all()
    ]
    return rows, db.execute(count).scalar_one()
