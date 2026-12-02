"""Review, rating-summary, report and moderation contracts (Phase 5)."""

from __future__ import annotations

import uuid
from datetime import date, datetime
from typing import Annotated, Literal

from pydantic import BaseModel, Field

from mealmind_api.db.enums import (
    DuVerificationStatus,
    ModerationActionType,
    ReportReason,
    ReportStatus,
    ReviewStatus,
    SyntheticDataset,
)
from mealmind_api.schemas.common import StrictModel
from mealmind_api.schemas.text import CleanText

Rating = Annotated[int, Field(ge=1, le=5)]
Comment = Annotated[str, Field(max_length=1000), CleanText]
Reason = Annotated[str, Field(min_length=3, max_length=1000), CleanText]
ReviewSort = Literal["newest", "oldest", "highest", "lowest"]

RATING_FIELDS = (
    "rating_overall",
    "rating_taste",
    "rating_food_quality",
    "rating_hygiene",
    "rating_environment",
    "rating_value",
)


class ReviewInput(StrictModel):
    """One structured review. Overall and food quality are required; the rest are optional so
    a review takes ~30 seconds. Missing hygiene is "not rated", never "good hygiene"."""

    rating_overall: Rating
    rating_food_quality: Rating
    rating_taste: Rating | None = None
    rating_hygiene: Rating | None = None
    rating_environment: Rating | None = None
    rating_value: Rating | None = None
    comment: Comment | None = None
    visited_on: date | None = Field(
        default=None, description="Visit date (Asia/Dhaka); not in the future, within a year."
    )


class ReviewPlaceRef(BaseModel):
    slug: str
    name: str
    is_synthetic: bool


class ReviewAuthor(BaseModel):
    display_name: str
    # Snapshot of the author's DU-verification state when the review was last submitted.
    du_status: DuVerificationStatus
    is_verified_du_student: bool = Field(
        description="True only for real accounts verified by an administrator."
    )
    simulated_verified: bool = Field(
        description="Demo data only: a synthetic reviewer *playing* a verified student."
    )
    is_synthetic: bool
    synthetic_dataset: SyntheticDataset | None


class ReviewOut(BaseModel):
    id: uuid.UUID
    place: ReviewPlaceRef
    author: ReviewAuthor
    rating_overall: int
    rating_taste: int | None
    rating_food_quality: int
    rating_hygiene: int | None
    rating_environment: int | None
    rating_value: int | None
    comment: str | None
    visited_on: date | None
    status: ReviewStatus
    is_own: bool
    edited: bool
    created_at: datetime
    updated_at: datetime


class DimensionSummary(BaseModel):
    mean: float | None = Field(description="Mean 1-5; null when nobody rated this dimension.")
    count: int


class RatingSummary(BaseModel):
    """Published student reviews only. Every mean is shown with its count."""

    review_count: int
    verified_review_count: int = Field(description="Reviews by administrator-verified DU students.")
    overall: DimensionSummary
    taste: DimensionSummary
    food_quality: DimensionSummary
    hygiene: DimensionSummary
    environment: DimensionSummary
    value: DimensionSummary
    distribution: dict[str, int] = Field(description="Overall rating 1-5 -> number of reviews.")
    last_review_at: datetime | None
    synthetic_review_count: int
    hygiene_note: str = (
        "Hygiene ratings are subjective student impressions, not an official food-safety "
        "inspection or certification."
    )


class ReviewListResponse(BaseModel):
    summary: RatingSummary
    items: list[ReviewOut]
    total: int
    limit: int
    offset: int
    sort: ReviewSort


class ReportInput(StrictModel):
    reason: ReportReason
    details: Annotated[str, Field(max_length=1000), CleanText] | None = None


class ReportOut(BaseModel):
    id: uuid.UUID
    reason: ReportReason
    details: str | None
    status: ReportStatus
    created_at: datetime
    resolved_at: datetime | None


class ModerationDecision(StrictModel):
    reason: Reason
    report_id: uuid.UUID | None = None


class ModerationActionOut(BaseModel):
    id: uuid.UUID
    action: ModerationActionType
    reason: str
    moderator_display_name: str | None
    created_at: datetime


class QueueItem(BaseModel):
    review: ReviewOut
    open_reports: list[ReportOut]
    report_count: int
    history: list[ModerationActionOut]


class AccountReviewOut(ReviewOut):
    moderation_note: str | None = Field(
        default=None, description="Shown to the author when a moderator hid the review."
    )
