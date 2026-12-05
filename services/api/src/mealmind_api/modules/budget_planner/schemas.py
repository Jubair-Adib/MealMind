"""Meal budget planner API shapes (Feature 09)."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, model_validator

from mealmind_api.db.enums import MealTime, SyntheticDataset
from mealmind_api.modules.budget_planner.rules import MAX_DAYS, MAX_PER_DAY, MIN_DAYS, MIN_PER_DAY

Pct = Annotated[int, Field(ge=0, le=100)]


class Shares(BaseModel):
    model_config = ConfigDict(extra="forbid")

    breakfast: Pct
    lunch: Pct
    snacks: Pct
    dinner: Pct

    @model_validator(mode="after")
    def _sum_100(self) -> Shares:
        if self.breakfast + self.lunch + self.snacks + self.dinner != 100:
            raise ValueError("Meal shares must add up to 100 %.")
        return self

    def by_meal(self) -> dict[MealTime, int]:
        return {MealTime(k): v for k, v in self.model_dump().items()}


class BudgetPlanIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    total_bdt: Annotated[int, Field(ge=MIN_PER_DAY, le=MAX_PER_DAY * MAX_DAYS)]
    days: Annotated[int, Field(ge=MIN_DAYS, le=MAX_DAYS)]
    shares: Shares

    @model_validator(mode="after")
    def _per_day(self) -> BudgetPlanIn:
        per = self.total_bdt // self.days
        if not MIN_PER_DAY <= per <= MAX_PER_DAY:
            raise ValueError(
                f"That is Tk {per} per day; choose between Tk {MIN_PER_DAY} and "
                f"Tk {MAX_PER_DAY} per day."
            )
        return self


class MealAmountOut(BaseModel):
    meal: MealTime
    share_pct: int
    amount_bdt: int


class BudgetPlanOut(BaseModel):
    saved: bool  # False = the example allocation, not saved yet
    total_bdt: int
    days: int
    per_day_bdt: int
    shares: Shares
    meals: list[MealAmountOut]
    updated_at: datetime | None


class OptionPlaceOut(BaseModel):
    id: uuid.UUID
    slug: str
    name: str
    area_name: str | None
    rating_average: float | None
    rating_count: int
    synthetic_dataset: SyntheticDataset | None


class MealOptionOut(BaseModel):
    item_id: uuid.UUID
    item_name: str
    price_bdt: int
    place: OptionPlaceOut


class MealOptionsOut(BaseModel):
    meal: MealTime
    amount_bdt: int
    items_within: int  # menu items for this meal at or under the amount
    places_within: int
    options: list[MealOptionOut]  # best-rated place first, one item per place
    cheapest_bdt: int | None  # cheapest item recorded for this meal at all
    shortfall_bdt: int | None  # cheapest - amount, when nothing fits


class BudgetOptionsOut(BaseModel):
    plan: BudgetPlanOut  # the allocation these options are for (saved=false)
    meals: list[MealOptionsOut]
    categories: dict[str, list[str]]  # meal -> menu categories counted for it
