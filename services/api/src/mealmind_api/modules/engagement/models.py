"""Reviews, reports, moderation, preferences, favourites and visits (schema only in Phase 2)."""

from __future__ import annotations

import uuid
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    PrimaryKeyConstraint,
    SmallInteger,
    String,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from mealmind_api.db.base import Base
from mealmind_api.db.enums import (
    DuVerificationStatus,
    ModerationActionType,
    ModerationTargetType,
    ReportReason,
    ReportStatus,
    ReviewStatus,
    SyntheticDataset,
    VisitSource,
)
from mealmind_api.db.types import (
    SYNTHETIC_DATASET_CHECK,
    CreatedAtMixin,
    TimestampMixin,
    str_enum,
    synthetic_dataset_column,
    uuid_pk,
)


def _rating_check(column: str, *, nullable: bool) -> CheckConstraint:
    expr = f"{column} BETWEEN 1 AND 5"
    if nullable:
        expr = f"{column} IS NULL OR {expr}"
    return CheckConstraint(expr, name=f"{column}_range")


class Review(TimestampMixin, Base):
    """Fast structured rating (1-5) plus optional short comment. One per user per place.

    Withdrawn reviews keep their row (so the author can re-publish by editing); hidden ones
    are moderator decisions recorded in ``moderation_actions``. Aggregates only count
    ``published`` reviews.
    """

    __tablename__ = "reviews"
    __table_args__ = (
        UniqueConstraint("place_id", "author_id"),
        _rating_check("rating_overall", nullable=False),
        _rating_check("rating_food_quality", nullable=False),
        _rating_check("rating_hygiene", nullable=True),
        _rating_check("rating_environment", nullable=True),
        _rating_check("rating_value", nullable=True),
        _rating_check("rating_taste", nullable=True),
        CheckConstraint("comment IS NULL OR char_length(comment) <= 1000", name="comment_length"),
        CheckConstraint(SYNTHETIC_DATASET_CHECK, name="synthetic_dataset_consistent"),
        # Synthetic identities can never appear as genuinely DU-verified reviewers; demo data
        # may only use the separately labelled simulation flag.
        CheckConstraint(
            "author_du_status <> 'verified' OR NOT is_synthetic", name="synthetic_never_verified"
        ),
        CheckConstraint(
            "NOT simulated_du_verified OR is_synthetic", name="simulation_only_synthetic"
        ),
        Index("ix_reviews_place_status_created", "place_id", "status", "created_at"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    place_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("food_places.id", ondelete="CASCADE"), nullable=False
    )
    author_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    rating_overall: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    rating_food_quality: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    rating_taste: Mapped[int | None] = mapped_column(SmallInteger)
    # Hygiene is a subjective student observation, never an official certification.
    rating_hygiene: Mapped[int | None] = mapped_column(SmallInteger)
    rating_environment: Mapped[int | None] = mapped_column(SmallInteger)
    rating_value: Mapped[int | None] = mapped_column(SmallInteger)
    comment: Mapped[str | None] = mapped_column(Text)
    visited_on: Mapped[date | None] = mapped_column(Date)
    status: Mapped[ReviewStatus] = mapped_column(
        str_enum(ReviewStatus, "review_status"),
        nullable=False,
        default=ReviewStatus.PUBLISHED,
        server_default=ReviewStatus.PUBLISHED.value,
    )
    # Author's DU-verification state when submitted (shown as a badge; not re-derived later).
    author_du_status: Mapped[DuVerificationStatus] = mapped_column(
        str_enum(DuVerificationStatus, "review_author_du_status"), nullable=False
    )
    is_synthetic: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=text("false")
    )
    synthetic_dataset: Mapped[SyntheticDataset | None] = synthetic_dataset_column("review")
    # Demo data only: "this synthetic reviewer plays a verified student" (always labelled).
    simulated_du_verified: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=text("false")
    )


class ReviewReport(CreatedAtMixin, Base):
    __tablename__ = "review_reports"
    __table_args__ = (
        UniqueConstraint("review_id", "reporter_id"),
        CheckConstraint("details IS NULL OR char_length(details) <= 1000", name="details_length"),
        CheckConstraint("(status = 'open') = (resolved_at IS NULL)", name="resolution_consistent"),
        Index("ix_review_reports_status_created", "status", "created_at"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    review_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("reviews.id", ondelete="CASCADE"), nullable=False
    )
    reporter_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    reason: Mapped[ReportReason] = mapped_column(
        str_enum(ReportReason, "report_reason"), nullable=False
    )
    details: Mapped[str | None] = mapped_column(Text)
    status: Mapped[ReportStatus] = mapped_column(
        str_enum(ReportStatus, "report_status"),
        nullable=False,
        default=ReportStatus.OPEN,
        server_default=ReportStatus.OPEN.value,
    )
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    resolved_by_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL")
    )


class ModerationAction(CreatedAtMixin, Base):
    """Immutable record of a moderator decision on exactly one target."""

    __tablename__ = "moderation_actions"
    __table_args__ = (
        CheckConstraint(
            "(target_type = 'review' AND review_id IS NOT NULL AND target_user_id IS NULL "
            "AND place_id IS NULL) OR "
            "(target_type = 'user' AND target_user_id IS NOT NULL AND review_id IS NULL "
            "AND place_id IS NULL) OR "
            "(target_type = 'food_place' AND place_id IS NOT NULL AND review_id IS NULL "
            "AND target_user_id IS NULL)",
            name="exactly_one_target",
        ),
        CheckConstraint("char_length(btrim(reason)) >= 3", name="reason_min"),
        Index("ix_moderation_actions_target", "target_type", "created_at"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    moderator_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    action: Mapped[ModerationActionType] = mapped_column(
        str_enum(ModerationActionType, "moderation_action_type"), nullable=False
    )
    target_type: Mapped[ModerationTargetType] = mapped_column(
        str_enum(ModerationTargetType, "moderation_target_type"), nullable=False
    )
    review_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("reviews.id", ondelete="RESTRICT"), index=True
    )
    target_user_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"), index=True
    )
    place_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("food_places.id", ondelete="RESTRICT"), index=True
    )
    report_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("review_reports.id", ondelete="SET NULL")
    )
    reason: Mapped[str] = mapped_column(String(1000), nullable=False)


class UserPreferenceProfile(TimestampMixin, Base):
    """Explicit preferences for the weighted score S = Σ w_k · component_k.

    Server defaults equal the cohort-level default weights of the recommendation engine
    (docs/RECOMMENDATIONS.md §4); ``uses_default_weights`` stays true until the student
    changes them.
    """

    __tablename__ = "user_preference_profiles"
    __table_args__ = (
        *(
            CheckConstraint(f"{w} >= 0 AND {w} <= 1", name=f"{w}_range")
            for w in (
                "weight_price",
                "weight_distance",
                "weight_quality",
                "weight_hygiene",
                "weight_environment",
                "weight_rating",
            )
        ),
        CheckConstraint(
            "abs(weight_price + weight_distance + weight_quality + weight_hygiene "
            "+ weight_environment + weight_rating - 1) <= 0.005",
            name="weights_sum_to_one",
        ),
        CheckConstraint(
            "max_budget_bdt IS NULL OR max_budget_bdt BETWEEN 1 AND 100000",
            name="max_budget_range",
        ),
        CheckConstraint(
            "max_walk_minutes IS NULL OR max_walk_minutes BETWEEN 1 AND 120",
            name="max_walk_minutes_range",
        ),
        CheckConstraint("budget_flexibility_pct BETWEEN 0 AND 50", name="budget_flexibility_range"),
    )

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    # Hard budget filter in whole taka (applied before scoring).
    max_budget_bdt: Mapped[int | None] = mapped_column(Integer)
    default_campus_area_id: Mapped[int | None] = mapped_column(
        ForeignKey("campus_areas.id", ondelete="SET NULL")
    )
    max_walk_minutes: Mapped[int | None] = mapped_column(SmallInteger)
    # How far above the budget a place's typical item may be and still score on price
    # (the hard budget filter always uses the budget itself).
    budget_flexibility_pct: Mapped[int] = mapped_column(
        SmallInteger, nullable=False, default=25, server_default="25"
    )
    vegetarian_only: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=text("false")
    )
    weight_price: Mapped[Decimal] = mapped_column(
        Numeric(4, 3), nullable=False, server_default="0.173"
    )
    weight_distance: Mapped[Decimal] = mapped_column(
        Numeric(4, 3), nullable=False, server_default="0.189"
    )
    weight_quality: Mapped[Decimal] = mapped_column(
        Numeric(4, 3), nullable=False, server_default="0.177"
    )
    weight_hygiene: Mapped[Decimal] = mapped_column(
        Numeric(4, 3), nullable=False, server_default="0.185"
    )
    weight_environment: Mapped[Decimal] = mapped_column(
        Numeric(4, 3), nullable=False, server_default="0.143"
    )
    weight_rating: Mapped[Decimal] = mapped_column(
        Numeric(4, 3), nullable=False, server_default="0.133"
    )
    uses_default_weights: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default=text("true")
    )


class UserFavorite(Base):
    __tablename__ = "user_favorites"
    __table_args__ = (
        PrimaryKeyConstraint("user_id", "place_id"),
        CheckConstraint(SYNTHETIC_DATASET_CHECK, name="synthetic_dataset_consistent"),
    )

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    place_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("food_places.id", ondelete="CASCADE"), nullable=False, index=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    is_synthetic: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=text("false")
    )
    synthetic_dataset: Mapped[SyntheticDataset | None] = synthetic_dataset_column("user_favorite")


class PlaceVisit(CreatedAtMixin, Base):
    __tablename__ = "place_visits"
    __table_args__ = (UniqueConstraint("user_id", "place_id", "visited_on"),)

    id: Mapped[uuid.UUID] = uuid_pk()
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    place_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("food_places.id", ondelete="CASCADE"), nullable=False, index=True
    )
    visited_on: Mapped[date] = mapped_column(Date, nullable=False)
    source: Mapped[VisitSource] = mapped_column(
        str_enum(VisitSource, "visit_source"), nullable=False
    )
