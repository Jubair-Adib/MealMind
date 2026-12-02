"""Recommendation, preference, consent and feedback contracts (Phase 6)."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Annotated, Any, Literal

from pydantic import BaseModel, Field, model_validator

from mealmind_api.db.enums import SyntheticDataset
from mealmind_api.modules.catalog.schemas import (
    AreaOut,
    CategoryOut,
    DistanceInfo,
    PriceSummary,
    RatingBrief,
)
from mealmind_api.schemas.common import StrictModel
from mealmind_api.schemas.text import CleanText

ModeKey = Literal[
    "best_overall",
    "cheapest_acceptable",
    "best_value",
    "closest_acceptable",
    "best_quality_within_budget",
    "hygiene_focused",
]
FactorKey = Literal["price", "distance", "quality", "hygiene", "environment", "rating"]
Importance = Annotated[int, Field(ge=0, le=5)]
Weight = Annotated[float, Field(ge=0, le=1)]


class FactorWeights(BaseModel):
    price: float
    distance: float
    quality: float
    hygiene: float
    environment: float
    rating: float


class FactorImportance(StrictModel):
    """Slider positions 0-5; normalized to weights that sum to 1."""

    price: Importance
    distance: Importance
    quality: Importance
    hygiene: Importance
    environment: Importance
    rating: Importance

    @model_validator(mode="after")
    def _not_all_zero(self) -> FactorImportance:
        if not any(self.model_dump().values()):
            raise ValueError("At least one factor must matter (importance above 0).")
        return self


class PreferencesOut(BaseModel):
    weights: FactorWeights
    importance: dict[str, int]
    weights_source: Literal["cohort_default", "custom"]
    max_budget_bdt: int
    budget_flexibility_pct: int
    max_walk_minutes: int
    default_area_slug: str | None
    vegetarian_only: bool
    saved: bool = Field(description="False until the student saves preferences once.")
    cohort_default_note: str


class PreferencesInput(StrictModel):
    importance: FactorImportance | None = None
    reset_weights: bool = False
    max_budget_bdt: Annotated[int, Field(ge=10, le=5000)] | None = None
    budget_flexibility_pct: Annotated[int, Field(ge=0, le=50)] | None = None
    max_walk_minutes: Annotated[int, Field(ge=1, le=60)] | None = None
    default_area_slug: (
        Annotated[str, Field(max_length=64, pattern=r"^[a-z0-9]+(-[a-z0-9]+)*$")] | None
    ) = None
    clear_default_area: bool = False
    vegetarian_only: bool | None = None


class ModeOut(BaseModel):
    key: ModeKey
    label: str
    description: str
    rule: str
    requires_origin: bool


class ComponentOut(BaseModel):
    key: str
    label: str
    value: float = Field(description="0-1 score used for this factor.")
    weight: float = Field(description="Effective weight after mode emphasis/redistribution.")
    contribution: float = Field(description="weight x value; contributions sum to the score.")
    status: Literal["observed", "estimated", "not_used"]
    confidence: float
    details: dict[str, Any]


class Explanation(BaseModel):
    summary: str
    reasons: list[str]
    caution: str | None
    price: str
    distance: str
    distance_basis: Literal["straight_line_estimate", "none"]
    quality: str
    hygiene: str
    environment: str
    reviews: str
    missing: list[str]
    confidence: Literal["high", "medium", "low"]


class RecommendedPlace(BaseModel):
    slug: str
    name: str
    category: CategoryOut
    area: AreaOut | None
    prices: PriceSummary
    rating: RatingBrief | None
    distance: DistanceInfo | None
    is_synthetic: bool
    synthetic_dataset: SyntheticDataset | None


class RecommendationItem(BaseModel):
    rank: int
    place: RecommendedPlace
    score: float
    confidence: float
    confidence_label: Literal["high", "medium", "low"]
    components: list[ComponentOut]
    explanation: Explanation


class OriginOut(BaseModel):
    source: Literal["none", "area", "coordinates"]
    area: AreaOut | None = None


class RecommendationContext(BaseModel):
    budget_bdt: int
    budget_flexibility_pct: int
    budget_cap_bdt: int
    max_walk_minutes: int
    strict_walk_limit: bool
    vegetarian_only: bool
    include_unknown_prices: bool
    origin: OriginOut
    weights_source: Literal["cohort_default", "custom", "request"]
    weights: FactorWeights
    effective_weights: dict[str, float]
    distance_method: Literal["straight_line_estimate", "none"]


class RecommendationResponse(BaseModel):
    run_id: uuid.UUID | None = Field(
        description="Set only when the student allowed recommendation history to be saved."
    )
    algorithm_version: str
    mode: ModeOut
    context: RecommendationContext
    candidates: int
    eligible: int
    excluded: dict[str, int]
    items: list[RecommendationItem]
    insufficient_evidence: bool = Field(
        description="True when every returned item has low confidence."
    )
    notes: list[str]


class PlaceScoreResponse(BaseModel):
    mode: ModeOut
    context: RecommendationContext
    eligible: bool
    excluded_reason: str | None
    rank: int | None = Field(description="Position among eligible places in this mode.")
    item: RecommendationItem | None


class ConsentOut(BaseModel):
    granted: bool
    granted_at: datetime | None
    policy_version: str
    description: str


class ConsentInput(StrictModel):
    granted: bool


class FeedbackInput(StrictModel):
    place_slug: Annotated[str, Field(max_length=180)]
    interaction: Literal[
        "click", "save", "dismiss", "helpful", "not_helpful", "too_expensive", "too_far"
    ]
    comment: Annotated[str, Field(max_length=500), CleanText] | None = None


class FeedbackOut(BaseModel):
    id: uuid.UUID
    interaction: str
    created_at: datetime


class RunOut(BaseModel):
    run_id: uuid.UUID
    created_at: datetime
    algorithm_version: str
    mode: str
    origin_kind: str
    budget_bdt: int | None
    weights: dict[str, Any]
    filters: dict[str, Any]
    items: list[dict[str, Any]]
