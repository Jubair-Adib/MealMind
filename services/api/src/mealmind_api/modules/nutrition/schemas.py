"""API schemas for nutrition facts and the healthy-food list (Feature 06)."""

from __future__ import annotations

import uuid
from datetime import datetime
from decimal import Decimal
from typing import Annotated, Literal

from pydantic import BaseModel, Field

from mealmind_api.db.enums import NutritionBasis, SyntheticDataset
from mealmind_api.modules.nutrition.models import MAX_GRAMS, MAX_KCAL
from mealmind_api.modules.nutrition.rules import HealthTag
from mealmind_api.schemas.common import StrictModel
from mealmind_api.schemas.text import CleanLine

Grams = Annotated[Decimal, Field(ge=0, le=MAX_GRAMS, max_digits=4, decimal_places=1)]

HealthySort = Literal["price", "protein", "calories", "protein_per_taka"]


class NutritionIn(StrictModel):
    serving_description: Annotated[str, Field(min_length=1, max_length=80), CleanLine] = Field(
        description='What one serving is, e.g. "1 plate (rice, dal, bhaji)".'
    )
    serving_grams: Annotated[int, Field(ge=1, le=3000)] | None = None
    calories_kcal: Annotated[int, Field(ge=0, le=MAX_KCAL)]
    protein_g: Grams
    carbs_g: Grams
    fat_g: Grams
    basis: NutritionBasis = Field(
        description="estimate = calculated from a cited table or recipe; verified = measured or "
        "confirmed first-hand."
    )
    source: Annotated[str, Field(min_length=3, max_length=300), CleanLine] = Field(
        description="Where the values come from, e.g. the food-composition table and items used."
    )


class NutritionOut(BaseModel):
    serving_description: str
    serving_grams: int | None
    calories_kcal: int
    protein_g: float
    carbs_g: float
    fat_g: float
    energy_shares: dict[str, float] | None = Field(
        description="Share of energy from protein, carbs and fat (Atwater factors)."
    )
    basis: NutritionBasis
    source: str
    updated_at: datetime
    synthetic_dataset: SyntheticDataset | None


class HealthyPlaceOut(BaseModel):
    slug: str
    name: str
    category_name: str
    area_name: str | None
    synthetic_dataset: SyntheticDataset | None


class HealthyItemOut(BaseModel):
    id: uuid.UUID
    name: str
    price_bdt: int | None
    price_checked_at: datetime | None
    is_vegetarian: bool | None
    place: HealthyPlaceOut
    nutrition: NutritionOut
    tags: list[HealthTag]
    protein_per_taka: float | None


class HealthyItemsResponse(BaseModel):
    filters: list[HealthTag]
    rules: dict[HealthTag, str] = Field(description="The rule behind every tag.")
    items: list[HealthyItemOut]
    total: int
    limit: int
    offset: int
    items_with_nutrition: int = Field(
        description="Visible items with recorded nutrition (before filters)."
    )
