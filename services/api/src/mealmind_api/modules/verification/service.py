"""DU-student verification workflow.

A student describes the evidence they will present (e.g. their DU ID card, shown in person);
an administrator checks it and records a decision note. An account becomes DU-verified ONLY
through an approved request reviewed by a different, admin user. Email verification is a
separate concern and never implies DU-student status. No DU email domain is required.
"""

from __future__ import annotations

import base64
import binascii
import os
import re
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from mealmind_api.core.config import REPO_ROOT
from mealmind_api.core.errors import AppError, ConflictError, ForbiddenError, NotFoundError
from mealmind_api.db.enums import (
    DuVerificationStatus,
    UserRole,
    VerificationEvidenceType,
    VerificationRequestStatus,
)
from mealmind_api.modules.audit.service import record_audit
from mealmind_api.modules.identity.models import User
from mealmind_api.modules.organization.models import AcademicUnit, StudentProfile
from mealmind_api.modules.organization.service import profile_is_complete
from mealmind_api.modules.verification.models import StudentVerificationRequest

MAX_PROOF_BYTES = 1_500_000
_SAFE_NAME_RE = re.compile(r"[^A-Za-z0-9._-]+")


class ProofValidationError(AppError):
    status_code = 422
    code = "validation_error"


def _proof_root() -> Path:
    root = (REPO_ROOT / ".data" / "verification_proofs").resolve()
    root.mkdir(parents=True, exist_ok=True, mode=0o700)
    return root


def _sniff_proof(data: bytes) -> tuple[str, str]:
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png", ".png"
    if data.startswith(b"\xff\xd8\xff"):
        return "image/jpeg", ".jpg"
    if len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp", ".webp"
    if data.startswith(b"%PDF-"):
        return "application/pdf", ".pdf"
    raise ProofValidationError(
        "Unsupported ID proof format. Upload a PNG, JPG, WebP image or a PDF document."
    )


def _decode_proof(raw_b64: str, filename: str | None) -> tuple[bytes, str, str, str]:
    payload = raw_b64.strip()
    if payload.startswith("data:") and "," in payload:
        payload = payload.split(",", 1)[1]
    try:
        raw = base64.b64decode(payload, validate=True)
    except (binascii.Error, ValueError) as exc:
        raise ProofValidationError("Uploaded ID proof could not be decoded.") from exc
    if not 1 <= len(raw) <= MAX_PROOF_BYTES:
        raise ProofValidationError("ID proof file must be between 1 byte and 1.5 MB.")
    content_type, ext = _sniff_proof(raw)
    base_name = Path(filename or f"id-proof{ext}").name
    clean_name = _SAFE_NAME_RE.sub("_", base_name).strip("._") or f"id-proof{ext}"
    if len(clean_name) > 200:
        clean_name = clean_name[:200]
    return raw, content_type, ext, clean_name


def _remove_proof_file(file_key: str | None) -> None:
    if not file_key:
        return
    root = _proof_root()
    target = (root / file_key).resolve()
    if target.is_relative_to(root) and target.is_file():
        target.unlink(missing_ok=True)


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
    proof_data_base64: str | None = None,
    proof_filename: str | None = None,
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

    request_id = uuid.uuid4()
    file_key: str | None = None
    clean_name: str | None = None
    content_type: str | None = None
    size_bytes: int | None = None
    if proof_data_base64 is not None:
        raw, content_type, ext, clean_name = _decode_proof(proof_data_base64, proof_filename)
        file_key = f"{request_id}{ext}"
        target = (_proof_root() / file_key).resolve()
        fd = os.open(target, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "wb") as fh:
            fh.write(raw)
        size_bytes = len(raw)

    request = StudentVerificationRequest(
        id=request_id,
        user_id=user.id,
        institution_id=user.institution_id,
        evidence_type=evidence_type,
        evidence_description=evidence_description.strip(),
        proof_file_key=file_key,
        proof_original_name=clean_name,
        proof_content_type=content_type,
        proof_size_bytes=size_bytes,
    )
    db.add(request)
    profile.du_verification_status = DuVerificationStatus.PENDING
    try:
        db.flush()
    except Exception:
        _remove_proof_file(file_key)
        raise
    # Evidence text is NOT copied into the audit log (it may contain personal details).
    record_audit(
        db,
        "verification.submitted",
        actor_id=user.id,
        target_type="verification_request",
        target_id=request.id,
        details={"evidence_type": evidence_type.value, "has_proof": file_key is not None},
    )
    return request


def get_proof_file(db: Session, viewer: User, request_id: uuid.UUID) -> tuple[bytes, str, str]:
    """Return (bytes, content_type, filename) for the applicant or same-institution staff."""
    request = db.get(StudentVerificationRequest, request_id)
    if request is None:
        raise NotFoundError("Verification request not found.")
    is_owner = request.user_id == viewer.id
    is_staff = (
        viewer.role in (UserRole.ADMIN, UserRole.MODERATOR)
        and viewer.institution_id == request.institution_id
    )
    if not (is_owner or is_staff):
        raise ForbiddenError("You do not have permission to view this ID proof.")
    if not request.proof_file_key or not request.proof_content_type:
        raise NotFoundError("No ID proof was attached to this request.")
    root = _proof_root()
    target = (root / request.proof_file_key).resolve()
    if not target.is_relative_to(root) or not target.is_file():
        raise NotFoundError("ID proof file is unavailable.")
    return (
        target.read_bytes(),
        request.proof_content_type,
        request.proof_original_name or request.proof_file_key,
    )


def withdraw_request(db: Session, user: User, request_id: uuid.UUID) -> StudentVerificationRequest:
    request = db.get(StudentVerificationRequest, request_id, with_for_update=True)
    if request is None or request.user_id != user.id:
        raise NotFoundError("Verification request not found.")
    if request.status != VerificationRequestStatus.PENDING:
        raise ConflictError("Only pending requests can be withdrawn.", code="not_pending")
    request.status = VerificationRequestStatus.WITHDRAWN
    old_key = request.proof_file_key
    request.proof_file_key = None
    request.proof_original_name = None
    request.proof_content_type = None
    request.proof_size_bytes = None
    profile = _profile(db, user.id)
    profile.du_verification_status = DuVerificationStatus.UNVERIFIED
    _remove_proof_file(old_key)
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
