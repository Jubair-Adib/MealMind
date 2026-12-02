"""Review, report and moderation endpoints (Phase 5)."""

from __future__ import annotations

import uuid
from typing import Annotated, Literal

from fastapi import APIRouter, Query, Response, status

from mealmind_api.core.errors import NotFoundError
from mealmind_api.modules.catalog.models import FoodPlace
from mealmind_api.modules.catalog.router import PublicScope
from mealmind_api.modules.catalog.service import PlaceFilters, public_place_by_slug
from mealmind_api.modules.engagement import moderation, service
from mealmind_api.modules.engagement import schemas as s
from mealmind_api.modules.engagement.models import Review
from mealmind_api.modules.identity.deps import (
    CsrfProtected,
    CurrentAuth,
    DbDep,
    OptionalAuth,
    SettingsDep,
    StaffAuth,
)
from mealmind_api.modules.organization.models import StudentProfile
from mealmind_api.schemas.common import Page
from mealmind_api.schemas.errors import error_responses

router = APIRouter(tags=["reviews"])
moderation_router = APIRouter(prefix="/moderation", tags=["moderation"])

READ_ERRORS = error_responses(404, 422)
WRITE_ERRORS = error_responses(401, 403, 404, 409, 422, 429)
STAFF_ERRORS = error_responses(401, 403, 404, 409, 422)


def _place(db: DbDep, slug: str, scope: PlaceFilters) -> FoodPlace:
    place = public_place_by_slug(db, slug, scope)
    if place is None:
        raise NotFoundError("Food place not found.")
    return place


def _out(db: DbDep, review: Review, place: FoodPlace, ctx: CurrentAuth) -> s.ReviewOut:
    profile = db.get(StudentProfile, review.author_id)
    return service.review_out(review, place, profile.display_name if profile else None, ctx.user)


@router.get(
    "/places/{slug}/reviews",
    response_model=s.ReviewListResponse,
    responses=READ_ERRORS,
    summary="Published student reviews with rating summary and distribution",
)
def list_reviews(
    slug: str,
    db: DbDep,
    scope: PublicScope,
    ctx: OptionalAuth,
    sort: s.ReviewSort = "newest",
    limit: Annotated[int, Query(ge=1, le=50)] = 10,
    offset: Annotated[int, Query(ge=0, le=10_000)] = 0,
) -> s.ReviewListResponse:
    place = _place(db, slug, scope)
    return service.list_reviews(
        db, place, ctx.user if ctx else None, sort=sort, limit=limit, offset=offset
    )


@router.get(
    "/places/{slug}/reviews/me",
    response_model=s.ReviewOut,
    responses=WRITE_ERRORS,
    summary="Your review of this place (any status)",
)
def my_review(slug: str, db: DbDep, scope: PublicScope, ctx: CurrentAuth) -> s.ReviewOut:
    place = _place(db, slug, scope)
    review = service.my_review(db, ctx.user, place)
    if review is None:
        raise NotFoundError("You have not reviewed this place yet.")
    return _out(db, review, place, ctx)


@router.put(
    "/places/{slug}/reviews/me",
    response_model=s.ReviewOut,
    responses=WRITE_ERRORS,
    dependencies=[CsrfProtected],
    summary="Create or edit your review (one per place)",
)
def put_review(
    slug: str,
    body: s.ReviewInput,
    response: Response,
    db: DbDep,
    settings: SettingsDep,
    scope: PublicScope,
    ctx: CurrentAuth,
) -> s.ReviewOut:
    place = _place(db, slug, scope)
    review, created = service.upsert_review(db, settings, ctx.user, place, body)
    db.commit()
    if created:
        response.status_code = status.HTTP_201_CREATED
    return _out(db, review, place, ctx)


@router.delete(
    "/places/{slug}/reviews/me",
    response_model=s.ReviewOut,
    responses=WRITE_ERRORS,
    dependencies=[CsrfProtected],
    summary="Withdraw your review (can be re-published by editing)",
)
def withdraw_review(slug: str, db: DbDep, scope: PublicScope, ctx: CurrentAuth) -> s.ReviewOut:
    place = _place(db, slug, scope)
    review = service.withdraw_review(db, ctx.user, place)
    db.commit()
    return _out(db, review, place, ctx)


@router.get(
    "/me/reviews",
    response_model=Page[s.AccountReviewOut],
    responses=error_responses(401),
    summary="Your review history (all statuses)",
)
def account_reviews(
    db: DbDep,
    ctx: CurrentAuth,
    limit: Annotated[int, Query(ge=1, le=50)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> Page[s.AccountReviewOut]:
    items, total = service.account_reviews(db, ctx.user, limit=limit, offset=offset)
    return Page[s.AccountReviewOut](items=items, total=total, limit=limit, offset=offset)


@router.post(
    "/reviews/{review_id}/reports",
    response_model=s.ReportOut,
    status_code=status.HTTP_201_CREATED,
    responses=WRITE_ERRORS,
    dependencies=[CsrfProtected],
    summary="Report a review to the moderators",
)
def report_review(
    review_id: uuid.UUID, body: s.ReportInput, db: DbDep, settings: SettingsDep, ctx: CurrentAuth
) -> s.ReportOut:
    report = moderation.report_review(db, settings, ctx.user, review_id, body)
    db.commit()
    return moderation._report_out(report)


# ---- Moderation (moderator or admin) ----------------------------------------------------------


@moderation_router.get(
    "/reviews",
    response_model=Page[s.QueueItem],
    responses=STAFF_ERRORS,
    summary="Moderation queue: reported/held reviews (open) or hidden reviews",
)
def moderation_queue(
    db: DbDep,
    ctx: StaffAuth,
    state: Literal["open", "hidden"] = "open",
    limit: Annotated[int, Query(ge=1, le=50)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> Page[s.QueueItem]:
    items, total = moderation.queue(db, ctx.user, state=state, limit=limit, offset=offset)
    return Page[s.QueueItem](items=items, total=total, limit=limit, offset=offset)


def _decision(action: Literal["hide", "restore"]):  # type: ignore[no-untyped-def]
    def endpoint(
        review_id: uuid.UUID, body: s.ModerationDecision, db: DbDep, ctx: StaffAuth
    ) -> s.QueueItem:
        fn = moderation.hide_review if action == "hide" else moderation.restore_review
        review = fn(db, ctx.user, review_id, body)
        db.commit()
        place = db.get(FoodPlace, review.place_id)
        assert place is not None  # noqa: S101 - FK
        profile = db.get(StudentProfile, review.author_id)
        return s.QueueItem(
            review=service.review_out(
                review, place, profile.display_name if profile else None, ctx.user
            ),
            open_reports=[],
            report_count=0,
            history=moderation.review_history(db, ctx.user, review.id),
        )

    return endpoint


for _action in ("hide", "restore"):
    moderation_router.add_api_route(
        f"/reviews/{{review_id}}/{_action}",
        _decision(_action),
        methods=["POST"],
        response_model=s.QueueItem,
        responses=STAFF_ERRORS,
        dependencies=[CsrfProtected],
        summary=f"{_action.capitalize()} a review (reason required; audit-logged)",
    )


@moderation_router.post(
    "/reports/{report_id}/dismiss",
    response_model=s.ReportOut,
    responses=STAFF_ERRORS,
    dependencies=[CsrfProtected],
    summary="Dismiss one report (reason required; audit-logged)",
)
def dismiss_report(
    report_id: uuid.UUID, body: s.ModerationDecision, db: DbDep, ctx: StaffAuth
) -> s.ReportOut:
    report = moderation.dismiss_report(db, ctx.user, report_id, body)
    db.commit()
    return moderation._report_out(report)


@moderation_router.get(
    "/reviews/{review_id}/history",
    response_model=list[s.ModerationActionOut],
    responses=STAFF_ERRORS,
    summary="Moderation audit trail of a review",
)
def review_history(review_id: uuid.UUID, db: DbDep, ctx: StaffAuth) -> list[s.ModerationActionOut]:
    return moderation.review_history(db, ctx.user, review_id)
