"""Canteen demand prediction API schemas (admin only)."""

from __future__ import annotations

import uuid
from datetime import date, datetime
from typing import Annotated, Literal, Self

from pydantic import BaseModel, Field, model_validator

from mealmind_api.db.enums import MealTime
from mealmind_api.modules.canteen_demand.models import MAX_QUANTITY
from mealmind_api.schemas.common import StrictModel
from mealmind_api.schemas.text import CleanLine

Quantity = Annotated[int, Field(ge=0, le=MAX_QUANTITY)]
Note = Annotated[str, Field(min_length=1, max_length=160), CleanLine]


# ---- Places ---------------------------------------------------------------------------------


class DemandPlaceOut(BaseModel):
    id: uuid.UUID
    name: str
    slug: str
    category_slug: str
    category_name: str
    is_synthetic: bool
    recorded_days: int = Field(description="Distinct days with at least one sales record.")
    first_sales_date: date | None
    latest_sales_date: date | None


# ---- Calendar -------------------------------------------------------------------------------


class CalendarDayIn(StrictModel):
    is_exam: bool = False
    is_holiday: bool = False
    is_event: bool = False
    note: Note | None = None


class CalendarDayOut(BaseModel):
    is_exam: bool
    is_holiday: bool
    is_event: bool
    note: str | None
    recorded: bool = Field(description="False = no calendar entry (treated as a regular day).")


# ---- Day sheet (record sales and pre-orders) ------------------------------------------------


class DaySheetRow(BaseModel):
    menu_item_id: uuid.UUID
    item_name: str
    meal_time: MealTime
    current_price_bdt: int | None
    is_available: bool
    price_bdt: int | None = Field(description="Price recorded with the sales (whole taka).")
    prepared_qty: int | None
    sold_qty: int | None
    leftover_qty: int | None
    sold_out: bool
    pre_order_count: int | None
    student_plans: int = Field(
        0, description="Students who planned this meal in the app (Feature 03, read-only)."
    )


class DaySheetOut(BaseModel):
    place: DemandPlaceOut
    day: date
    can_record_sales: bool = Field(description="False for future days (pre-orders only).")
    calendar: CalendarDayOut
    rows: list[DaySheetRow]


class DayEntryIn(StrictModel):
    """One item and meal time. Leave every sales field empty to clear that day's record."""

    menu_item_id: uuid.UUID
    meal_time: MealTime
    prepared_qty: Quantity | None = None
    sold_qty: Quantity | None = None
    leftover_qty: Quantity | None = None
    sold_out: bool = False
    price_bdt: Annotated[int, Field(ge=1, le=100_000)] | None = None
    pre_order_count: Quantity | None = None

    @model_validator(mode="after")
    def _consistent(self) -> Self:
        if (self.prepared_qty is None) != (self.sold_qty is None):
            raise ValueError("Enter both the prepared and the sold quantity, or neither.")
        if self.prepared_qty is None:
            if self.leftover_qty is not None or self.sold_out:
                raise ValueError("Leftover and sell-out need prepared and sold quantities.")
            return self
        assert self.sold_qty is not None  # noqa: S101 (narrowed by the check above)
        if self.sold_qty > self.prepared_qty:
            raise ValueError("Sold cannot be more than prepared.")
        if self.leftover_qty is not None and self.leftover_qty > self.prepared_qty - self.sold_qty:
            raise ValueError("Leftover cannot be more than prepared minus sold.")
        if self.sold_out and self.sold_qty != self.prepared_qty:
            raise ValueError("Sold out means everything prepared was sold.")
        return self


class DaySheetIn(StrictModel):
    calendar: CalendarDayIn | None = Field(
        default=None, description="Calendar flags for the day; omit to leave them unchanged."
    )
    entries: list[DayEntryIn] = Field(default_factory=list, max_length=400)

    @model_validator(mode="after")
    def _unique(self) -> Self:
        keys = [(e.menu_item_id, e.meal_time) for e in self.entries]
        if len(keys) != len(set(keys)):
            raise ValueError("Each item and meal time may appear only once.")
        return self


# ---- Forecast -------------------------------------------------------------------------------


class ForecastItem(BaseModel):
    menu_item_id: uuid.UUID
    item_name: str
    meal_time: MealTime
    price_bdt: int | None
    pre_orders: int | None
    student_plans: int | None = Field(
        None, description="Student meal plans in the app; included in pre_orders."
    )
    predicted: float | None = Field(description="Expected meals sold (None = no history).")
    range_low: int | None = Field(description="10th percentile (learned model only).")
    range_high: int | None = Field(description="90th percentile (learned model only).")
    recommended_prep: int | None
    sold_same_day_last_week: int | None
    actual_sold: int | None = Field(description="Recorded sales, when the date is in the past.")


class MealTotal(BaseModel):
    meal_time: MealTime
    predicted: float
    recommended_prep: int


class ForecastTotals(BaseModel):
    predicted: float
    range_low: int | None
    range_high: int | None
    recommended_prep: int
    pre_orders: int
    student_plans: int = 0
    actual_sold: int | None


class MetricRow(BaseModel):
    mae: float | None
    rmse: float | None
    wape: float | None
    bias: float | None
    rows: int
    range_coverage: float | None = None


class DailyPoint(BaseModel):
    day: date
    actual: int
    predicted: float
    baseline: float | None


class ForecastEvaluation(BaseModel):
    train_through: date
    test_days: int
    model: MetricRow
    baseline_same_weekday: MetricRow
    baseline_last_7_days: MetricRow
    daily: list[DailyPoint] = Field(description="Hold-out period, out-of-sample, newest last.")


class ForecastOut(BaseModel):
    place: DemandPlaceOut
    target_date: date
    latest_sales_date: date | None
    method: Literal["model", "baseline", "insufficient_history"]
    model_version: str | None
    trained_through: date | None
    history_days: int
    training_rows: int
    shortage_cost: float
    waste_cost: float
    critical_ratio: float
    calendar: CalendarDayOut
    totals: ForecastTotals
    meals: list[MealTotal]
    items: list[ForecastItem]
    evaluation: ForecastEvaluation | None
    synthetic: bool
    notes: list[str]


# ---- Manager dashboard (Feature 02) -----------------------------------------------------------


class DashboardItem(BaseModel):
    menu_item_id: uuid.UUID
    item_name: str
    sold: int
    prepared: int
    leftover: int | None = Field(description="None when no meal period of the item has it.")
    sold_out: bool = Field(description="Sold out in at least one meal period.")
    revenue_bdt: int | None = Field(
        description="Sold times the price charged (or the current price); None if no price."
    )


class DashboardOut(BaseModel):
    place: DemandPlaceOut
    day: date = Field(
        description="The day shown: the requested one, else today if recorded, "
        "else the latest recorded day."
    )
    is_today: bool
    has_records: bool
    meals_sold: int
    meals_prepared: int
    leftover: int | None
    leftover_unrecorded: int = Field(description="Item rows without a recorded leftover.")
    revenue_bdt: int = Field(description="Estimated: sold times price (whole taka).")
    revenue_unpriced_items: int = Field(description="Items left out of revenue (no price).")
    sold_same_day_last_week: int | None
    rating_average: float | None = Field(description="Mean overall review rating (1-5).")
    rating_count: int
    student_plans_next_day: int = Field(description="Student meal plans for the next day.")
    synthetic: bool
    items: list[DashboardItem]


# ---- Manager assignment (admin) ---------------------------------------------------------------


class ManagerOut(BaseModel):
    user_id: uuid.UUID
    email: str
    display_name: str | None
    is_synthetic: bool
    assigned_at: datetime


class ManagerAssignIn(StrictModel):
    email: Annotated[str, Field(min_length=3, max_length=254)]
