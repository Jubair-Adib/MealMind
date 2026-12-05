"""Smart meal combo API schemas (Feature 04)."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

from mealmind_api.db.enums import SyntheticDataset
from mealmind_api.modules.meal_combos.combos import FoodGroup


class ComboItemOut(BaseModel):
    id: uuid.UUID
    name: str
    price_bdt: int
    price_checked_at: datetime | None = Field(description="When the price was last verified.")
    groups: list[FoodGroup] = Field(description="Wanted food groups this item covers.")


class ComboPlaceOut(BaseModel):
    id: uuid.UUID
    slug: str
    name: str
    category_name: str
    area_name: str | None
    rating_average: float | None
    rating_count: int
    synthetic_dataset: SyntheticDataset | None


class ComboOut(BaseModel):
    place: ComboPlaceOut
    items: list[ComboItemOut]
    total_bdt: int
    saved_bdt: int = Field(description="Budget minus total: what the student keeps.")
    covered: list[FoodGroup]
    missing: list[FoodGroup] = Field(description="Wanted groups this place cannot add in budget.")
    protein_g: float | None = Field(
        default=None,
        description="Sum of the items' recorded protein per serving; null unless every item has "
        "recorded nutrition (never guessed).",
    )
    protein_basis: Literal["estimate", "verified"] | None = Field(
        default=None, description="verified only when every item's nutrition is verified."
    )


class ComboResponse(BaseModel):
    budget_bdt: int
    wanted: list[FoodGroup]
    places_considered: int = Field(description="Places with at least one affordable wanted item.")
    combos: list[ComboOut] = Field(
        description="Best combo per place: most wanted groups first, then cheapest."
    )
