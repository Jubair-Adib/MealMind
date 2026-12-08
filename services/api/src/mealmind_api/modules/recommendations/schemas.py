"""Recommendation, preference, consent and feedback contracts (Phase 6; learned ranking Phase 7)."""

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
RankerKey = Literal["auto", "ml", "weighted"]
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
    survey_share: float | None = Field(
        default=None,
        description=(
            "Share of survey respondents (n=51) whose top priority on a limited budget matches "
            "this mode; null for best overall. Cohort evidence, not a popularity ranking."
        ),
    )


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


class MLFactorOut(BaseModel):
    key: str
    label: str
    effect: float = Field(
        description="Measured change in the model score if this factor group had typical "
        "(training-average) values instead of this place's values (occlusion)."
    )
    share: float = Field(description="|effect| / sum of |effects| for this place.")
    direction: Literal["up", "down"]
    detail: str = Field(description="The stored facts behind the factor (counts, prices, ...).")


class MLItemOut(BaseModel):
    """Learned-ranker output for one place (only when the ML ranker ordered the list)."""

    score: float = Field(description="Raw model score; only the order within a request matters.")
    match: float = Field(description="Percentile of the score among validation predictions.")
    confidence: float = Field(
        description="Rating evidence (Phase 6 confidence) x share of inputs inside the range "
        "seen in training."
    )
    confidence_label: Literal["high", "medium", "low"]
    in_distribution: float
    weighted_rank: int = Field(description="Rank this place has under the Phase 6 formula.")
    personalized: bool = Field(description="True when your own history was used.")
    summary: str
    factors: list[MLFactorOut]


class RecommendationItem(BaseModel):
    rank: int
    place: RecommendedPlace
    score: float
    confidence: float
    confidence_label: Literal["high", "medium", "low"]
    components: list[ComponentOut]
    explanation: Explanation
    ml: MLItemOut | None = None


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


class RankerOut(BaseModel):
    kind: Literal["ml", "weighted"]
    requested: RankerKey
    model_version: str | None = None
    model_label: str | None = None
    trained_on: Literal["synthetic", "real", "unknown"] | None = None
    fallback_reason: str | None = None
    fallback_message: str | None = None
    personalization: Literal["history", "preferences", "none"] = "none"
    history_sessions: int = 0
    notice: str | None = None


class RecommendationResponse(BaseModel):
    run_id: uuid.UUID | None = Field(
        description="Set only when the student allowed recommendation history to be saved."
    )
    algorithm_version: str
    ranker: RankerOut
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


class CompareEntryOut(BaseModel):
    eligible: bool = Field(description="Passes the hard filters (budget, closed, walk limit ...).")
    excluded_reason: str | None
    rank: int | None = Field(description="Position among eligible places in this mode.")
    item: RecommendationItem


class CompareResponse(BaseModel):
    """2-3 places scored with the same preferences, budget and starting point."""

    mode: ModeOut
    context: RecommendationContext
    places: list[CompareEntryOut] = Field(description="In the order requested.")
    best: dict[str, list[str]] = Field(
        description="Row (price, walk, quality, hygiene, environment, reviews, match) -> slugs "
        "of the best place(s). A row is present only when at least two places have evidence."
    )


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
        "click",
        "save",
        "dismiss",
        "helpful",
        "not_helpful",
        "too_expensive",
        "too_far",
        "visit_intent",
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


# ---- Learned ranker information (Phase 7) ------------------------------------------------


class MetricCell(BaseModel):
    mean: float
    ci95: list[float]
    n: int | None = None


class HeadlineMetric(BaseModel):
    ml: MetricCell
    weighted_baseline: MetricCell
    difference: dict[str, float]


class ModelInfoOut(BaseModel):
    """Public description of the ranker serving this deployment (no files, no training data)."""

    available: bool
    ranker: Literal["ml", "weighted"]
    fallback_reason: str | None
    fallback_message: str | None
    model_version: str | None = None
    model_label: str | None = None
    objective: str | None = None
    trained_at: datetime | None = None
    feature_version: str | None = None
    feature_count: int | None = None
    training_data: dict[str, Any] | None = None
    evaluation_kind: Literal["synthetic", "real"] | None = None
    headline: dict[str, dict[str, HeadlineMetric]] | None = None
    notice: str | None = None


class ActivationOut(BaseModel):
    id: uuid.UUID
    model_version: str | None
    action: str
    reason: str
    actor_display: str | None
    created_at: datetime


class ModelSummaryOut(BaseModel):
    version: str
    trained_at: datetime
    model_family: str
    model_label: str
    objective: str
    feature_version: str
    feature_count: int
    trained_on: str
    dataset: dict[str, Any]
    splits: dict[str, Any]
    promotion_gate: dict[str, Any]
    metrics_summary: dict[str, Any]
    config_sha256: str
    active: bool
    loadable: bool
    load_error: str | None


class ModelListOut(BaseModel):
    institution_id: int
    active_version: str | None
    serving: ModelInfoOut
    models: list[ModelSummaryOut]
    activations: list[ActivationOut]


class ModelDetailOut(BaseModel):
    summary: ModelSummaryOut
    features: list[dict[str, str]]
    training_config: dict[str, Any]
    runtime: dict[str, str]
    evaluation: dict[str, Any]
    report_markdown: str


class ActivationInput(StrictModel):
    model_version: (
        Annotated[str, Field(min_length=3, max_length=64, pattern=r"^[a-z0-9][a-z0-9-]{2,63}$")]
        | None
    ) = Field(description="Version to activate; null turns learned ranking off.")
    reason: Annotated[str, Field(min_length=3, max_length=500), CleanText]


class RollbackInput(StrictModel):
    reason: Annotated[str, Field(min_length=3, max_length=500), CleanText]


# ---- Hall and department picks (Feature 08) ---------------------------------------------------

CampusSectionKey = Literal[
    "department_popular", "hall_popular", "near_department", "trending_near_you", "hidden_gems"
]
CampusSectionStatus = Literal[
    "ok", "empty", "needs_department", "needs_hall", "needs_location", "no_department_area"
]


class CampusPickOut(BaseModel):
    item: RecommendationItem
    final_score: float  # (1 - w) * score + w * popularity; = score for hidden gems
    popularity: float
    students: int | None  # distinct students behind the signal (None for hidden gems)
    signal: str  # human-readable reason, e.g. "5 CSE students rated it 4★ or more"


class CampusSectionOut(BaseModel):
    key: CampusSectionKey
    title: str
    rule: str
    status: CampusSectionStatus
    anchor: AreaOut | None  # where walking distances are measured from
    picks: list[CampusPickOut]


class CampusPicksResponse(BaseModel):
    department: str | None
    hall: str | None
    context: RecommendationContext
    popularity_weight: float
    min_students: int
    sections: list[CampusSectionOut]
    notes: list[str]
