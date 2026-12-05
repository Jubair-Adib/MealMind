"""AI Food Assistant API schemas."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, Field, StringConstraints

from mealmind_api.db.enums import SyntheticDataset
from mealmind_api.modules.catalog import schemas as cs
from mealmind_api.modules.nutrition import schemas as ns
from mealmind_api.modules.nutrition.rules import HealthTag
from mealmind_api.modules.recommendations import schemas as rs
from mealmind_api.schemas.common import StrictModel

Intent = Literal["places", "dish", "healthy"]
ParserKind = Literal["rules", "llm"]
FallbackReason = Literal[
    "package_missing", "timeout", "api_error", "refusal", "invalid_output", "rate_limited"
]


class AssistantQueryIn(StrictModel):
    query: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=2, max_length=300)
    ] = Field(description="The question, in Bangla, English or Banglish. Never stored.")
    near_area: Annotated[
        str | None, StringConstraints(max_length=64, pattern=r"^[a-z0-9]+(-[a-z0-9]+)*$")
    ] = Field(default=None, description="Start area chosen in the UI (if the question has none).")
    near_lat: float | None = Field(default=None, ge=-90, le=90)
    near_lon: float | None = Field(default=None, ge=-180, le=180)


class ChipOut(BaseModel):
    field: str
    value: str
    matched_text: str | None = Field(
        description="The words of the question this came from (rule parser only)."
    )


class ParserOut(BaseModel):
    kind: ParserKind
    model: str | None = None
    fallback_reason: FallbackReason | None = Field(
        default=None, description="Why the configured LLM parser was not used (rules ran)."
    )


class InterpretationOut(BaseModel):
    """The search filters taken from the question (and the start point actually used)."""

    budget_bdt: int | None
    max_walk_minutes: int | None
    origin: rs.OriginOut
    origin_reason: Literal["question", "department", "chosen", "saved", "none"]
    department: str | None
    dish: str | None
    health_tags: list[HealthTag]
    vegetarian_only: bool
    mode: rs.ModeKey
    chips: list[ChipOut]


class DishPlaceOut(BaseModel):
    slug: str
    name: str
    category_name: str
    area_name: str | None
    rating: cs.RatingBrief | None
    synthetic_dataset: SyntheticDataset | None


class DishMatchOut(BaseModel):
    id: uuid.UUID
    name: str
    price_bdt: int | None
    price_checked_at: datetime | None
    is_vegetarian: bool | None
    place: DishPlaceOut
    distance: cs.DistanceInfo | None


class HealthyMatchOut(BaseModel):
    item: ns.HealthyItemOut
    distance: cs.DistanceInfo | None


class AssistantResponse(BaseModel):
    intent: Intent
    parser: ParserOut
    interpretation: InterpretationOut
    notes: list[str]
    recommendations: rs.RecommendationResponse | None = None
    dishes: list[DishMatchOut] = []
    healthy: list[HealthyMatchOut] = []
    total: int = Field(description="Matches before the display limit.")
