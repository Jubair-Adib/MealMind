"""Student reviews: eligibility, anti-spam, CRUD, listing and rating aggregates.

Eligibility (docs/REVIEWS.md):
* signed in with an active account and (by default) a confirmed email address;
* the place is published, not archived, and belongs to this deployment's institution;
* one review per account per place (editing replaces it; withdrawing keeps the row);
* synthetic accounts may only review synthetic places -- real establishments never receive
  synthetic reviews or ratings;
* DU verification is NOT required; verified DU students get a badge (snapshot of their status
  when they last submitted).
"""

from __future__ import annotations

import re
import uuid
from datetime import UTC, date, datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from sqlalchemy import and_, case, func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from mealmind_api.core.config import Settings
from mealmind_api.core.errors import (
    AppError,
    ConflictError,
    ForbiddenError,
    NotFoundError,
    RateLimitedError,
)
from mealmind_api.db.enums import DuVerificationStatus, ReviewStatus
from mealmind_api.modules.audit.service import record_audit
from mealmind_api.modules.catalog.models import FoodPlace, PlaceRatingSummary
from mealmind_api.modules.engagement import schemas as s
from mealmind_api.modules.engagement.models import Review
from mealmind_api.modules.identity.models import User
from mealmind_api.modules.identity.rate_limit import consume
from mealmind_api.modules.organization.models import StudentProfile

DHAKA = ZoneInfo("Asia/Dhaka")
MAX_VISIT_AGE_DAYS = 365
DUPLICATE_WINDOW_DAYS = 30
_URL = re.compile(r"(https?://|www\.|\b[a-z0-9-]+\.(com|net|org|xyz|info|bd)\b)", re.I)
_REPEAT = re.compile(r"(.)\1{9,}")
# Dimension name -> (sum column, count column) in place_rating_summaries / Review attribute.
DIMENSIONS = {
    "taste": "rating_taste",
    "food_quality": "rating_food_quality",
    "hygiene": "rating_hygiene",
    "environment": "rating_environment",
    "value": "rating_value",
}


class ReviewValidationError(AppError):
    status_code = 422
    code = "validation_error"


def _field_error(field: str, message: str) -> ReviewValidationError:
    return ReviewValidationError(message, details=[{"loc": ["body", field], "msg": message}])


def now() -> datetime:
    return datetime.now(UTC)


def today_dhaka() -> date:
    return now().astimezone(DHAKA).date()


# ---- Visibility --------------------------------------------------------------------------


def counted_review() -> Any:
    """Reviews that count publicly: published, and never synthetic reviews on real places."""
    return and_(
        Review.status == ReviewStatus.PUBLISHED,
        (FoodPlace.is_synthetic.is_(True)) | (Review.is_synthetic.is_(False)),
    )


# ---- Aggregates ---------------------------------------------------------------------------


def recalculate_summary(db: Session, place_id: uuid.UUID) -> None:
    """Rebuild the place's rating aggregate from scratch (after any review/moderation change).

    Full recomputation (instead of incremental +/-) cannot drift and is cheap per place.
    """
    db.flush()
    cols: list[Any] = [
        func.count().label("review_count"),
        func.coalesce(func.sum(Review.rating_overall), 0).label("overall_sum"),
        func.max(Review.created_at).label("last_review_at"),
    ]
    for name, attr in DIMENSIONS.items():
        column = getattr(Review, attr)
        cols.append(func.coalesce(func.sum(column), 0).label(f"{name}_sum"))
        if name != "food_quality":
            cols.append(func.count(column).label(f"{name}_count"))
    row = db.execute(
        select(*cols)
        .select_from(Review)
        .join(FoodPlace, FoodPlace.id == Review.place_id)
        .where(Review.place_id == place_id, counted_review())
    ).one()
    values = dict(row._mapping)
    stmt = insert(PlaceRatingSummary).values(place_id=place_id, **values)
    db.execute(
        stmt.on_conflict_do_update(
            index_elements=[PlaceRatingSummary.place_id],
            set_={**values, "updated_at": func.clock_timestamp()},
        )
    )


def _mean(total: int | None, count: int) -> float | None:
    return round(total / count, 2) if count and total is not None else None


def rating_summary(db: Session, place: FoodPlace) -> s.RatingSummary:
    base = (
        select(Review)
        .join(FoodPlace, FoodPlace.id == Review.place_id)
        .where(Review.place_id == place.id, counted_review())
        .subquery()
    )
    agg = db.execute(
        select(
            func.count(),
            func.sum(base.c.rating_overall),
            func.max(base.c.created_at),
            func.count().filter(
                base.c.author_du_status == DuVerificationStatus.VERIFIED,
                base.c.is_synthetic.is_(False),
            ),
            func.count().filter(base.c.is_synthetic.is_(True)),
            *[
                expr
                for attr in DIMENSIONS.values()
                for expr in (func.sum(base.c[attr]), func.count(base.c[attr]))
            ],
        )
    ).one()
    count = int(agg[0])
    dims = {}
    for i, name in enumerate(DIMENSIONS):
        total, n = agg[5 + 2 * i], int(agg[6 + 2 * i])
        dims[name] = s.DimensionSummary(mean=_mean(total, n), count=n)
    distribution = {str(k): 0 for k in range(1, 6)}
    for value, n in db.execute(
        select(base.c.rating_overall, func.count()).group_by(base.c.rating_overall)
    ).all():
        distribution[str(value)] = int(n)
    return s.RatingSummary(
        review_count=count,
        verified_review_count=int(agg[3]),
        overall=s.DimensionSummary(mean=_mean(agg[1], count), count=count),
        distribution=distribution,
        last_review_at=agg[2],
        synthetic_review_count=int(agg[4]),
        **dims,
    )


# ---- Output -------------------------------------------------------------------------------


def review_out(
    review: Review, place: FoodPlace, display_name: str | None, viewer: User | None
) -> s.ReviewOut:
    return s.ReviewOut(**_review_fields(review, place, display_name, viewer))


def _review_fields(
    review: Review, place: FoodPlace, display_name: str | None, viewer: User | None
) -> dict[str, Any]:
    verified = review.author_du_status == DuVerificationStatus.VERIFIED and not review.is_synthetic
    return {
        "id": review.id,
        "place": s.ReviewPlaceRef(
            slug=place.slug, name=place.name, is_synthetic=place.is_synthetic
        ),
        "author": s.ReviewAuthor(
            display_name=display_name or "Student",
            du_status=review.author_du_status,
            is_verified_du_student=verified,
            simulated_verified=review.simulated_du_verified,
            is_synthetic=review.is_synthetic,
            synthetic_dataset=review.synthetic_dataset,
        ),
        "rating_overall": review.rating_overall,
        "rating_taste": review.rating_taste,
        "rating_food_quality": review.rating_food_quality,
        "rating_hygiene": review.rating_hygiene,
        "rating_environment": review.rating_environment,
        "rating_value": review.rating_value,
        "comment": review.comment,
        "visited_on": review.visited_on,
        "status": review.status,
        "is_own": viewer is not None and viewer.id == review.author_id,
        "edited": review.updated_at - review.created_at > timedelta(minutes=1),
        "created_at": review.created_at,
        "updated_at": review.updated_at,
    }


SORTS: dict[str, tuple[Any, ...]] = {
    "newest": (Review.created_at.desc(), Review.id),
    "oldest": (Review.created_at.asc(), Review.id),
    "highest": (Review.rating_overall.desc(), Review.created_at.desc(), Review.id),
    "lowest": (Review.rating_overall.asc(), Review.created_at.desc(), Review.id),
}


def list_reviews(
    db: Session,
    place: FoodPlace,
    viewer: User | None,
    *,
    sort: s.ReviewSort,
    limit: int,
    offset: int,
) -> s.ReviewListResponse:
    stmt = (
        select(Review, StudentProfile.display_name)
        .join(FoodPlace, FoodPlace.id == Review.place_id)
        .outerjoin(StudentProfile, StudentProfile.user_id == Review.author_id)
        .where(Review.place_id == place.id, counted_review())
    )
    total = db.execute(select(func.count()).select_from(stmt.subquery())).scalar_one()
    rows = db.execute(stmt.order_by(*SORTS[sort]).limit(limit).offset(offset)).all()
    return s.ReviewListResponse(
        summary=rating_summary(db, place),
        items=[review_out(r, place, name, viewer) for r, name in rows],
        total=int(total),
        limit=limit,
        offset=offset,
        sort=sort,
    )


# ---- Eligibility and anti-spam --------------------------------------------------------------


def _check_eligible(settings: Settings, user: User, place: FoodPlace) -> None:
    if settings.review_requires_verified_email and user.email_verified_at is None:
        raise ForbiddenError(
            "Confirm your email address before writing reviews.", code="email_not_verified"
        )
    if user.is_synthetic and not place.is_synthetic:
        raise ForbiddenError(
            "Synthetic accounts cannot review real food places.", code="synthetic_account"
        )


def _check_rate(db: Session, settings: Settings, user: User) -> None:
    for window, limit in ((3600, settings.reviews_per_hour), (86400, settings.reviews_per_day)):
        hits, start, size = consume(
            db, settings, scope=f"review:write:{window}", key=str(user.id), window_seconds=window
        )
        if hits > limit:
            retry = max(1, int((start + timedelta(seconds=size) - now()).total_seconds()))
            raise RateLimitedError(
                "You are submitting reviews too quickly. Please try again later.",
                headers={"Retry-After": str(retry)},
            )


def _check_content(db: Session, user: User, place: FoodPlace, data: s.ReviewInput) -> None:
    if data.visited_on is not None:
        today = today_dhaka()
        if data.visited_on > today:
            raise _field_error("visited_on", "The visit date cannot be in the future.")
        if data.visited_on < today - timedelta(days=MAX_VISIT_AGE_DAYS):
            raise _field_error("visited_on", "Only visits from the last 12 months can be reviewed.")
    comment = (data.comment or "").strip()
    if not comment:
        return
    if _URL.search(comment):
        raise _field_error("comment", "Links are not allowed in reviews.")
    if _REPEAT.search(comment) or (len(comment) >= 20 and len(set(comment.lower())) < 5):
        raise _field_error("comment", "This comment looks like spam. Please write a short review.")
    # The same text pasted on several places is a classic spam pattern.
    since = now() - timedelta(days=DUPLICATE_WINDOW_DAYS)
    duplicate = db.execute(
        select(Review.id).where(
            Review.author_id == user.id,
            Review.place_id != place.id,
            Review.created_at >= since,
            func.lower(func.btrim(Review.comment)) == comment.lower(),
        )
    ).first()
    if duplicate is not None and len(comment) >= 15:
        raise ConflictError(
            "You already posted this exact comment on another place.", code="duplicate_review"
        )


# ---- Author actions -------------------------------------------------------------------------


def my_review(db: Session, user: User, place: FoodPlace) -> Review | None:
    return db.execute(
        select(Review).where(Review.place_id == place.id, Review.author_id == user.id)
    ).scalar_one_or_none()


def _profile(db: Session, user: User) -> StudentProfile | None:
    return db.get(StudentProfile, user.id)


def upsert_review(
    db: Session, settings: Settings, user: User, place: FoodPlace, data: s.ReviewInput
) -> tuple[Review, bool]:
    """Create or edit the author's review. Returns (review, created)."""
    _check_eligible(settings, user, place)
    existing = my_review(db, user, place)
    if existing is not None and existing.status in (
        ReviewStatus.HIDDEN,
        ReviewStatus.REMOVED,
        ReviewStatus.PENDING,
    ):
        raise ConflictError(
            "This review is under moderation and cannot be edited.", code="review_moderated"
        )
    _check_rate(db, settings, user)
    _check_content(db, user, place, data)
    profile = _profile(db, user)
    du_status = profile.du_verification_status if profile else DuVerificationStatus.UNVERIFIED
    if user.is_synthetic and du_status == DuVerificationStatus.VERIFIED:  # defence in depth
        du_status = DuVerificationStatus.UNVERIFIED
    fields = {name: getattr(data, name) for name in s.RATING_FIELDS}
    fields["comment"] = (data.comment or "").strip() or None
    fields["visited_on"] = data.visited_on
    created = existing is None
    if existing is None:
        review = Review(
            place_id=place.id,
            author_id=user.id,
            author_du_status=du_status,
            is_synthetic=user.is_synthetic,
            synthetic_dataset=user.synthetic_dataset,
            status=ReviewStatus.PUBLISHED,
            **fields,
        )
        db.add(review)
    else:
        review = existing
        for name, value in fields.items():
            setattr(review, name, value)
        review.author_du_status = du_status
        review.status = ReviewStatus.PUBLISHED  # re-publishing a withdrawn review
        review.updated_at = now()
    db.flush()
    recalculate_summary(db, place.id)
    record_audit(
        db,
        "review.created" if created else "review.updated",
        actor_id=user.id,
        target_type="review",
        target_id=review.id,
        details={"place_id": str(place.id)},
    )
    return review, created


def withdraw_review(db: Session, user: User, place: FoodPlace) -> Review:
    review = my_review(db, user, place)
    if review is None or review.status == ReviewStatus.WITHDRAWN:
        raise NotFoundError("You have no published review for this place.")
    if review.status != ReviewStatus.PUBLISHED:
        raise ConflictError(
            "This review is under moderation and cannot be withdrawn.", code="review_moderated"
        )
    review.status = ReviewStatus.WITHDRAWN
    review.updated_at = now()
    db.flush()
    recalculate_summary(db, place.id)
    record_audit(
        db, "review.withdrawn", actor_id=user.id, target_type="review", target_id=review.id
    )
    return review


def account_reviews(
    db: Session, user: User, *, limit: int, offset: int
) -> tuple[list[s.AccountReviewOut], int]:
    from mealmind_api.modules.engagement.models import ModerationAction  # local: avoid cycle

    latest_note = (
        select(ModerationAction.reason)
        .where(ModerationAction.review_id == Review.id)
        .order_by(ModerationAction.created_at.desc())
        .limit(1)
        .scalar_subquery()
    )
    stmt = (
        select(Review, FoodPlace, StudentProfile.display_name, latest_note.label("note"))
        .join(FoodPlace, FoodPlace.id == Review.place_id)
        .outerjoin(StudentProfile, StudentProfile.user_id == Review.author_id)
        .where(Review.author_id == user.id)
    )
    total = db.execute(select(func.count()).select_from(stmt.subquery())).scalar_one()
    rows = db.execute(
        stmt.order_by(Review.updated_at.desc(), Review.id).limit(limit).offset(offset)
    ).all()
    items = [
        s.AccountReviewOut(
            **_review_fields(r, p, name, user),
            moderation_note=note if r.status == ReviewStatus.HIDDEN else None,
        )
        for r, p, name, note in rows
    ]
    return items, int(total)


def status_order() -> Any:
    """Moderation queue ordering helper (pending first)."""
    return case((Review.status == ReviewStatus.PENDING, 0), else_=1)
