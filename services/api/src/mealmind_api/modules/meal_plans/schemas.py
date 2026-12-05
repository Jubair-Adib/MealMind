"""Student meal intentions API schemas ("Plan your next meal", Feature 03)."""

from __future__ import annotations

import uuid
from datetime import date, datetime

from pydantic import BaseModel, Field

from mealmind_api.db.enums import MealTime, SyntheticDataset
from mealmind_api.schemas.common import StrictModel


class PlanItemOut(BaseModel):
    id: uuid.UUID
    name: str
    price_bdt: int | None = Field(description="Current listed price in whole taka, if known.")
    meal_times: list[MealTime] = Field(description="Meal periods the canteen serves this item in.")


class PlanPlaceOut(BaseModel):
    id: uuid.UUID
    name: str
    slug: str
    category_name: str
    area_name: str | None
    is_synthetic: bool
    synthetic_dataset: SyntheticDataset | None
    items: list[PlanItemOut]


class PlanOptionsOut(BaseModel):
    first_day: date = Field(description="Earliest day a plan can be made for (today, Dhaka).")
    last_day: date = Field(description="Latest day a plan can be made for.")
    places: list[PlanPlaceOut]


class MealIntentionIn(StrictModel):
    place_id: uuid.UUID
    menu_item_id: uuid.UUID


class MealIntentionOut(BaseModel):
    service_date: date
    meal_time: MealTime
    place_id: uuid.UUID
    place_name: str
    place_slug: str
    menu_item_id: uuid.UUID
    item_name: str
    price_bdt: int | None
    updated_at: datetime
