"""/api/v1/verification (students) and /api/v1/admin/verification-requests (staff)."""

from __future__ import annotations

import uuid
from datetime import datetime

from fastapi import APIRouter, Query, Response
from pydantic import BaseModel, ConfigDict, Field

from mealmind_api.db.enums import (
    DuVerificationStatus,
    VerificationEvidenceType,
    VerificationRequestStatus,
)
from mealmind_api.modules.identity.deps import (
    AdminAuth,
    CsrfProtected,
    CurrentAuth,
    DbDep,
    StaffAuth,
)
from mealmind_api.modules.organization.service import get_profile
from mealmind_api.modules.verification import service
from mealmind_api.schemas.common import Page, StrictModel
from mealmind_api.schemas.errors import error_responses

router = APIRouter(prefix="/verification", tags=["verification"])
admin_router = APIRouter(prefix="/admin/verification-requests", tags=["admin"])

ERRORS = error_responses(401, 403, 404, 409, 422)


class VerificationSubmitRequest(StrictModel):
    evidence_type: VerificationEvidenceType
    evidence_description: str = Field(
        min_length=10,
        max_length=1000,
        description=("Describe the ID proof you uploaded or will show an administrator."),
    )
    proof_data_base64: str | None = Field(
        default=None,
        max_length=2_200_000,
        description="Optional base64-encoded PNG, JPG, WebP, or PDF ID proof (max 1.5 MB raw).",
    )
    proof_filename: str | None = Field(default=None, max_length=255)


class DecisionRequest(StrictModel):
    decision_note: str = Field(
        min_length=3,
        max_length=1000,
        description="What was checked, e.g. 'DU ID card checked in person at the help desk'.",
    )


class VerificationRequestOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    evidence_type: VerificationEvidenceType
    evidence_description: str
    status: VerificationRequestStatus
    submitted_at: datetime
    reviewed_at: datetime | None
    decision_note: str | None
    has_proof: bool = False
    proof_original_name: str | None = None
    proof_content_type: str | None = None
    proof_size_bytes: int | None = None


class MyVerificationStatus(BaseModel):
    du_verification_status: DuVerificationStatus
    du_verified_at: datetime | None
    requests: list[VerificationRequestOut]


class ReviewQueueItem(VerificationRequestOut):
    user_id: uuid.UUID
    applicant_email: str
    applicant_display_name: str | None
    applicant_academic_unit: str | None
    applicant_is_synthetic: bool


def _status(db: DbDep, ctx: CurrentAuth) -> MyVerificationStatus:
    profile = get_profile(db, ctx.user.id)
    return MyVerificationStatus(
        du_verification_status=(
            profile.du_verification_status if profile else DuVerificationStatus.UNVERIFIED
        ),
        du_verified_at=profile.du_verified_at if profile else None,
        requests=[
            VerificationRequestOut.model_validate(r)
            for r in service.list_my_requests(db, ctx.user.id)
        ],
    )


@router.get(
    "/du",
    response_model=MyVerificationStatus,
    responses=ERRORS,
    summary="My DU-student verification status and requests",
)
def my_status(db: DbDep, ctx: CurrentAuth) -> MyVerificationStatus:
    return _status(db, ctx)


@router.post(
    "/du",
    response_model=MyVerificationStatus,
    status_code=201,
    dependencies=[CsrfProtected],
    responses=ERRORS,
    summary="Submit a DU-student verification request",
)
def submit(body: VerificationSubmitRequest, db: DbDep, ctx: CurrentAuth) -> MyVerificationStatus:
    service.submit_request(
        db,
        ctx.user,
        evidence_type=body.evidence_type,
        evidence_description=body.evidence_description,
        proof_data_base64=body.proof_data_base64,
        proof_filename=body.proof_filename,
    )
    db.commit()
    return _status(db, ctx)


@router.get(
    "/du/{request_id}/proof",
    responses=ERRORS,
    summary="Download or preview the attached ID proof (applicant or staff)",
)
def download_proof(request_id: uuid.UUID, db: DbDep, ctx: CurrentAuth) -> Response:
    data, content_type, filename = service.get_proof_file(db, ctx.user, request_id)
    disposition = "inline" if content_type.startswith("image/") else "attachment"
    return Response(
        content=data,
        media_type=content_type,
        headers={
            "Content-Disposition": f'{disposition}; filename="{filename}"',
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "no-store",
        },
    )


@router.post(
    "/du/{request_id}/withdraw",
    response_model=MyVerificationStatus,
    dependencies=[CsrfProtected],
    responses=ERRORS,
    summary="Withdraw my pending request",
)
def withdraw(request_id: uuid.UUID, db: DbDep, ctx: CurrentAuth) -> MyVerificationStatus:
    service.withdraw_request(db, ctx.user, request_id)
    db.commit()
    return _status(db, ctx)


@admin_router.get(
    "",
    response_model=Page[ReviewQueueItem],
    responses=ERRORS,
    summary="Verification review queue (moderator or admin)",
)
def review_queue(
    db: DbDep,
    ctx: StaffAuth,
    status: VerificationRequestStatus | None = VerificationRequestStatus.PENDING,
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
) -> Page[ReviewQueueItem]:
    rows, total = service.list_requests(
        db, institution_id=ctx.user.institution_id, status=status, limit=limit, offset=offset
    )
    return Page[ReviewQueueItem](
        items=[
            ReviewQueueItem(
                **VerificationRequestOut.model_validate(row.request).model_dump(),
                user_id=row.request.user_id,
                applicant_email=row.email,
                applicant_display_name=row.display_name,
                applicant_academic_unit=row.academic_unit,
                applicant_is_synthetic=row.is_synthetic,
            )
            for row in rows
        ],
        total=total,
        limit=limit,
        offset=offset,
    )


def _decide(
    request_id: uuid.UUID, body: DecisionRequest, db: DbDep, ctx: AdminAuth, approve: bool
) -> VerificationRequestOut:
    request = service.decide_request(
        db, ctx.user, request_id, approve=approve, decision_note=body.decision_note
    )
    db.commit()
    return VerificationRequestOut.model_validate(request)


@admin_router.post(
    "/{request_id}/approve",
    response_model=VerificationRequestOut,
    dependencies=[CsrfProtected],
    responses=ERRORS,
    summary="Approve after checking the evidence (admin only)",
)
def approve(
    request_id: uuid.UUID, body: DecisionRequest, db: DbDep, ctx: AdminAuth
) -> VerificationRequestOut:
    return _decide(request_id, body, db, ctx, approve=True)


@admin_router.post(
    "/{request_id}/reject",
    response_model=VerificationRequestOut,
    dependencies=[CsrfProtected],
    responses=ERRORS,
    summary="Reject with a reason (admin only)",
)
def reject(
    request_id: uuid.UUID, body: DecisionRequest, db: DbDep, ctx: AdminAuth
) -> VerificationRequestOut:
    return _decide(request_id, body, db, ctx, approve=False)
