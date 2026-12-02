"""Review reporting and moderation (moderators and administrators of the same institution).

* Any eligible signed-in user may report a published review once (not their own).
* ``REVIEW_AUTO_HOLD_REPORTS`` distinct open reports put the review on hold (``pending``):
  hidden from the public and from aggregates until a moderator decides.
* Hide / restore / dismiss always need a written reason, create an immutable
  ``moderation_actions`` row plus an audit-log entry, and recalculate the place aggregate.
"""

from __future__ import annotations

import uuid
from datetime import timedelta
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from mealmind_api.core.config import Settings
from mealmind_api.core.errors import ConflictError, ForbiddenError, NotFoundError, RateLimitedError
from mealmind_api.db.enums import (
    ModerationActionType,
    ModerationTargetType,
    ReportStatus,
    ReviewStatus,
)
from mealmind_api.modules.audit.service import record_audit
from mealmind_api.modules.catalog.models import FoodPlace
from mealmind_api.modules.engagement import schemas as s
from mealmind_api.modules.engagement.models import ModerationAction, Review, ReviewReport
from mealmind_api.modules.engagement.service import (
    _review_fields,
    now,
    recalculate_summary,
    status_order,
)
from mealmind_api.modules.identity.models import User
from mealmind_api.modules.identity.rate_limit import consume
from mealmind_api.modules.organization.models import StudentProfile

AUTO_HOLD_REPORTS = 3


def _review_with_place(db: Session, review_id: uuid.UUID) -> tuple[Review, FoodPlace]:
    row = db.execute(
        select(Review, FoodPlace)
        .join(FoodPlace, FoodPlace.id == Review.place_id)
        .where(Review.id == review_id)
        .with_for_update(of=Review)
    ).first()
    if row is None:
        raise NotFoundError("Review not found.")
    return row[0], row[1]


# ---- Reporting ----------------------------------------------------------------------------


def report_review(
    db: Session, settings: Settings, reporter: User, review_id: uuid.UUID, data: s.ReportInput
) -> ReviewReport:
    review, place = _review_with_place(db, review_id)
    if review.status != ReviewStatus.PUBLISHED or place.institution_id != reporter.institution_id:
        raise NotFoundError("Review not found.")
    if review.author_id == reporter.id:
        raise ForbiddenError("You cannot report your own review.", code="own_review")
    if settings.review_requires_verified_email and reporter.email_verified_at is None:
        raise ForbiddenError(
            "Confirm your email address before reporting reviews.", code="email_not_verified"
        )
    hits, start, size = consume(
        db, settings, scope="review:report", key=str(reporter.id), window_seconds=3600
    )
    if hits > settings.review_reports_per_hour:
        retry = max(1, int((start + timedelta(seconds=size) - now()).total_seconds()))
        raise RateLimitedError(
            "Too many reports. Please try again later.", headers={"Retry-After": str(retry)}
        )
    report = ReviewReport(
        review_id=review.id, reporter_id=reporter.id, reason=data.reason, details=data.details
    )
    try:
        with db.begin_nested():
            db.add(report)
            db.flush()
    except IntegrityError:
        raise ConflictError("You already reported this review.", code="already_reported") from None
    open_reports = db.execute(
        select(func.count()).where(
            ReviewReport.review_id == review.id, ReviewReport.status == ReportStatus.OPEN
        )
    ).scalar_one()
    if open_reports >= AUTO_HOLD_REPORTS and review.status == ReviewStatus.PUBLISHED:
        review.status = ReviewStatus.PENDING
        recalculate_summary(db, place.id)
        record_audit(
            db,
            "review.auto_held",
            target_type="review",
            target_id=review.id,
            details={"open_reports": int(open_reports)},
        )
    record_audit(
        db,
        "review.reported",
        actor_id=reporter.id,
        target_type="review",
        target_id=review.id,
        details={"reason": data.reason.value},
    )
    return report


# ---- Queue ----------------------------------------------------------------------------------


def _report_out(r: ReviewReport) -> s.ReportOut:
    return s.ReportOut(
        id=r.id,
        reason=r.reason,
        details=r.details,
        status=r.status,
        created_at=r.created_at,
        resolved_at=r.resolved_at,
    )


def _history(db: Session, review_id: uuid.UUID) -> list[s.ModerationActionOut]:
    rows = db.execute(
        select(ModerationAction, StudentProfile.display_name)
        .outerjoin(StudentProfile, StudentProfile.user_id == ModerationAction.moderator_id)
        .where(ModerationAction.review_id == review_id)
        .order_by(ModerationAction.created_at.desc(), ModerationAction.id)
    ).all()
    return [
        s.ModerationActionOut(
            id=a.id,
            action=a.action,
            reason=a.reason,
            moderator_display_name=name,
            created_at=a.created_at,
        )
        for a, name in rows
    ]


def queue(
    db: Session,
    staff: User,
    *,
    state: str,
    limit: int,
    offset: int,
) -> tuple[list[s.QueueItem], int]:
    """``open``: reviews with open reports or on hold; ``hidden``: hidden reviews."""
    open_counts = (
        select(ReviewReport.review_id.label("rid"), func.count().label("n"))
        .where(ReviewReport.status == ReportStatus.OPEN)
        .group_by(ReviewReport.review_id)
        .subquery()
    )
    all_counts = (
        select(ReviewReport.review_id.label("rid"), func.count().label("n"))
        .group_by(ReviewReport.review_id)
        .subquery()
    )
    stmt: Any = (
        select(Review, FoodPlace, StudentProfile.display_name, func.coalesce(all_counts.c.n, 0))
        .join(FoodPlace, FoodPlace.id == Review.place_id)
        .outerjoin(StudentProfile, StudentProfile.user_id == Review.author_id)
        .outerjoin(open_counts, open_counts.c.rid == Review.id)
        .outerjoin(all_counts, all_counts.c.rid == Review.id)
        .where(FoodPlace.institution_id == staff.institution_id)
    )
    if state == "hidden":
        stmt = stmt.where(Review.status == ReviewStatus.HIDDEN)
    else:
        stmt = stmt.where(
            (Review.status == ReviewStatus.PENDING)
            | ((open_counts.c.n > 0) & (Review.status == ReviewStatus.PUBLISHED))
        )
    total = db.execute(select(func.count()).select_from(stmt.subquery())).scalar_one()
    rows = db.execute(
        stmt.order_by(status_order(), func.coalesce(open_counts.c.n, 0).desc(), Review.id)
        .limit(limit)
        .offset(offset)
    ).all()
    items = []
    for review, place, name, count in rows:
        reports = db.execute(
            select(ReviewReport)
            .where(ReviewReport.review_id == review.id, ReviewReport.status == ReportStatus.OPEN)
            .order_by(ReviewReport.created_at, ReviewReport.id)
        ).scalars()
        items.append(
            s.QueueItem(
                review=s.ReviewOut(**_review_fields(review, place, name, staff)),
                open_reports=[_report_out(r) for r in reports],
                report_count=int(count),
                history=_history(db, review.id),
            )
        )
    return items, int(total)


# ---- Decisions ------------------------------------------------------------------------------


def _staff_review(db: Session, staff: User, review_id: uuid.UUID) -> tuple[Review, FoodPlace]:
    review, place = _review_with_place(db, review_id)
    # Moderators act only within their own institution.
    if place.institution_id != staff.institution_id:
        raise NotFoundError("Review not found.")
    return review, place


def _resolve_reports(
    db: Session, staff: User, review: Review, status: ReportStatus, only: uuid.UUID | None
) -> None:
    stmt = select(ReviewReport).where(
        ReviewReport.review_id == review.id, ReviewReport.status == ReportStatus.OPEN
    )
    if only is not None:
        stmt = stmt.where(ReviewReport.id == only)
    for report in db.execute(stmt).scalars():
        report.status = status
        report.resolved_at = now()
        report.resolved_by_id = staff.id


def _record(
    db: Session,
    staff: User,
    review: Review,
    action: ModerationActionType,
    data: s.ModerationDecision,
) -> None:
    db.add(
        ModerationAction(
            moderator_id=staff.id,
            action=action,
            target_type=ModerationTargetType.REVIEW,
            created_at=now(),  # wall clock: keeps the trail ordered within one transaction
            review_id=review.id,
            report_id=data.report_id,
            reason=data.reason,
        )
    )
    record_audit(
        db,
        f"moderation.{action.value}",
        actor_id=staff.id,
        target_type="review",
        target_id=review.id,
        details={"reason": data.reason},
    )


def hide_review(
    db: Session, staff: User, review_id: uuid.UUID, data: s.ModerationDecision
) -> Review:
    review, place = _staff_review(db, staff, review_id)
    if review.author_id == staff.id:
        raise ForbiddenError("You cannot moderate your own review.", code="own_review")
    if review.status not in (ReviewStatus.PUBLISHED, ReviewStatus.PENDING):
        raise ConflictError("Only visible or held reviews can be hidden.", code="not_hideable")
    review.status = ReviewStatus.HIDDEN
    _resolve_reports(db, staff, review, ReportStatus.ACTIONED, None)
    _record(db, staff, review, ModerationActionType.HIDE_REVIEW, data)
    recalculate_summary(db, place.id)
    return review


def restore_review(
    db: Session, staff: User, review_id: uuid.UUID, data: s.ModerationDecision
) -> Review:
    review, place = _staff_review(db, staff, review_id)
    if review.author_id == staff.id:
        raise ForbiddenError("You cannot moderate your own review.", code="own_review")
    if review.status not in (ReviewStatus.HIDDEN, ReviewStatus.PENDING):
        raise ConflictError("Only hidden or held reviews can be restored.", code="not_hidden")
    review.status = ReviewStatus.PUBLISHED
    _resolve_reports(db, staff, review, ReportStatus.DISMISSED, None)
    _record(db, staff, review, ModerationActionType.RESTORE_REVIEW, data)
    recalculate_summary(db, place.id)
    return review


def dismiss_report(
    db: Session, staff: User, report_id: uuid.UUID, data: s.ModerationDecision
) -> ReviewReport:
    report = db.get(ReviewReport, report_id, with_for_update=True)
    if report is None:
        raise NotFoundError("Report not found.")
    review, place = _staff_review(db, staff, report.review_id)
    if report.status != ReportStatus.OPEN:
        raise ConflictError("This report is already resolved.", code="not_open")
    _resolve_reports(db, staff, review, ReportStatus.DISMISSED, report.id)
    db.add(
        ModerationAction(
            moderator_id=staff.id,
            action=ModerationActionType.DISMISS_REPORT,
            target_type=ModerationTargetType.REVIEW,
            created_at=now(),  # wall clock: keeps the trail ordered within one transaction
            review_id=review.id,
            report_id=report.id,
            reason=data.reason,
        )
    )
    record_audit(
        db,
        "moderation.report_dismissed",
        actor_id=staff.id,
        target_type="review_report",
        target_id=report.id,
        details={"reason": data.reason},
    )
    db.flush()
    remaining = db.execute(
        select(func.count()).where(
            ReviewReport.review_id == review.id, ReviewReport.status == ReportStatus.OPEN
        )
    ).scalar_one()
    if review.status == ReviewStatus.PENDING and remaining < AUTO_HOLD_REPORTS:
        review.status = ReviewStatus.PUBLISHED
        recalculate_summary(db, place.id)
    return report


def review_history(db: Session, staff: User, review_id: uuid.UUID) -> list[s.ModerationActionOut]:
    _staff_review(db, staff, review_id)
    return _history(db, review_id)
