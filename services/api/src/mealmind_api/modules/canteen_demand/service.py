"""Canteen demand prediction: record sales and pre-orders, forecast the next service day.

* Scope: the admin's institution, and only places this deployment may show (real places, plus
  the demo dataset in demo mode or the dev fixtures in development).
* Provenance: every sales, pre-order and calendar row written for a place inherits the place's
  provenance, so real places only ever get real records and demo places only demo records.
  The calendar used for a forecast is the one with the place's provenance.
* Forecasting is ``mealmind_ml.demand.forecasting``; models are fitted in-process on the
  place's own history (deterministic) and cached by a fingerprint of that data, so a new or
  corrected record always produces a freshly fitted model. No model files are stored.
"""

from __future__ import annotations

import hashlib
import math
import threading
import uuid
from collections import OrderedDict
from collections.abc import Collection
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd
from sqlalchemy import ColumnElement, and_, func, or_, select
from sqlalchemy.orm import Session

from mealmind_api.core.config import Settings
from mealmind_api.core.errors import AppError, NotFoundError
from mealmind_api.db.enums import DataSource, MealTime, SyntheticDataset
from mealmind_api.modules.audit.service import record_audit
from mealmind_api.modules.canteen_demand import schemas as s
from mealmind_api.modules.canteen_demand.models import (
    AcademicCalendarDay,
    CanteenPreOrder,
    CanteenSalesRecord,
    MealIntention,
)
from mealmind_api.modules.catalog.models import FoodPlace, MealCategory, MenuItem, PlaceCategory
from mealmind_ml.demand import forecasting

DHAKA = ZoneInfo("Asia/Dhaka")
DEMAND_CATEGORIES = ("canteen", "hall-dining")
PRE_ORDER_DAYS_AHEAD = 14
FORECAST_DAYS_AHEAD = 7
SERIES_LOOKBACK_DAYS = 28
MEAL_ORDER = {m: i for i, m in enumerate(MealTime)}
# Meal periods a menu item is normally sold in, by meal category (data-entry defaults only).
DEFAULT_MEALS: dict[str | None, tuple[MealTime, ...]] = {
    "breakfast": (MealTime.BREAKFAST,),
    "rice-meals": (MealTime.LUNCH, MealTime.DINNER),
    "fast-food": (MealTime.LUNCH, MealTime.DINNER),
    "snacks": (MealTime.SNACKS,),
    "beverages": (MealTime.SNACKS,),
    "sweets-desserts": (MealTime.SNACKS,),
}
FALLBACK_MEALS = (MealTime.LUNCH,)


class DemandValidationError(AppError):
    status_code = 422
    code = "validation_error"


def today_dhaka() -> date:
    return datetime.now(DHAKA).date()


# ---- Scope ------------------------------------------------------------------------------------


def _visible(column: Any, settings: Settings) -> ColumnElement[bool]:
    allowed = settings.visible_synthetic_datasets
    return or_(column.is_(None), column.in_(allowed)) if allowed else column.is_(None)


def _same_dataset(column: Any, dataset: SyntheticDataset | None) -> ColumnElement[bool]:
    condition: ColumnElement[bool] = column.is_(None) if dataset is None else column == dataset
    return condition


@dataclass(frozen=True)
class StudentPlans:
    """Student meal intentions (Feature 03) of one place, counted per item, meal and day."""

    counts: dict[tuple[uuid.UUID, MealTime, date], int]
    # Meal periods with at least one plan: there, an item nobody planned has 0 plans.
    slots: set[tuple[MealTime, date]]

    def count(self, item_id: uuid.UUID, meal: MealTime, day: date) -> int | None:
        found = self.counts.get((item_id, meal, day))
        if found is not None:
            return found
        return 0 if (meal, day) in self.slots else None

    def pre_orders(
        self, recorded: int | None, item_id: uuid.UUID, meal: MealTime, day: date
    ) -> int | None:
        """Pre-orders the model sees: recorded (admin-entered) plus student plans."""
        plans = self.count(item_id, meal, day)
        if recorded is None and plans is None:
            return None
        return (recorded or 0) + (plans or 0)


def _student_plans(db: Session, place_id: uuid.UUID, start: date | None, end: date) -> StudentPlans:
    stmt = (
        select(
            MealIntention.menu_item_id,
            MealIntention.meal_time,
            MealIntention.service_date,
            func.count(),
        )
        .where(MealIntention.place_id == place_id, MealIntention.service_date <= end)
        .group_by(MealIntention.menu_item_id, MealIntention.meal_time, MealIntention.service_date)
    )
    if start is not None:
        stmt = stmt.where(MealIntention.service_date >= start)
    counts = {(i, m, d): int(n) for i, m, d, n in db.execute(stmt).all()}
    return StudentPlans(counts, {(m, d) for (_, m, d) in counts})


@dataclass(frozen=True)
class PlaceStats:
    days: int
    first: date | None
    latest: date | None


def _stats(db: Session, place_ids: list[uuid.UUID]) -> dict[uuid.UUID, PlaceStats]:
    if not place_ids:
        return {}
    rows = db.execute(
        select(
            CanteenSalesRecord.place_id,
            func.count(func.distinct(CanteenSalesRecord.service_date)),
            func.min(CanteenSalesRecord.service_date),
            func.max(CanteenSalesRecord.service_date),
        )
        .where(CanteenSalesRecord.place_id.in_(place_ids))
        .group_by(CanteenSalesRecord.place_id)
    ).all()
    return {pid: PlaceStats(int(n), first, last) for pid, n, first, last in rows}


def _place_out(place: FoodPlace, category: PlaceCategory, stats: PlaceStats | None) -> Any:
    return s.DemandPlaceOut(
        id=place.id,
        name=place.name,
        slug=place.slug,
        category_slug=category.slug,
        category_name=category.name,
        is_synthetic=place.is_synthetic,
        recorded_days=stats.days if stats else 0,
        first_sales_date=stats.first if stats else None,
        latest_sales_date=stats.latest if stats else None,
    )


def list_places(
    db: Session,
    settings: Settings,
    institution_id: int,
    only: Collection[uuid.UUID] | None = None,
) -> list[s.DemandPlaceOut]:
    """Canteens and hall dining rooms, plus any other place that already has sales records.

    ``only`` limits the list to these places (a canteen manager's assigned canteens).
    """
    has_sales = select(CanteenSalesRecord.place_id).where(
        CanteenSalesRecord.place_id == FoodPlace.id
    )
    which = (
        FoodPlace.id.in_(list(only))
        if only is not None
        else or_(PlaceCategory.slug.in_(DEMAND_CATEGORIES), has_sales.exists())
    )
    rows = db.execute(
        select(FoodPlace, PlaceCategory)
        .join(PlaceCategory, PlaceCategory.id == FoodPlace.category_id)
        .where(
            FoodPlace.institution_id == institution_id,
            FoodPlace.archived_at.is_(None),
            _visible(FoodPlace.synthetic_dataset, settings),
            which,
        )
    ).all()
    stats = _stats(db, [p.id for p, _ in rows])
    out = [_place_out(p, c, stats.get(p.id)) for p, c in rows]
    # Places with recorded sales first (most history first), then by name.
    out.sort(key=lambda p: (-p.recorded_days, p.name.lower()))
    return out


def get_place(
    db: Session, settings: Settings, institution_id: int, place_id: uuid.UUID
) -> tuple[FoodPlace, PlaceCategory]:
    row = db.execute(
        select(FoodPlace, PlaceCategory)
        .join(PlaceCategory, PlaceCategory.id == FoodPlace.category_id)
        .where(
            FoodPlace.id == place_id,
            FoodPlace.institution_id == institution_id,
            FoodPlace.archived_at.is_(None),
            _visible(FoodPlace.synthetic_dataset, settings),
        )
    ).one_or_none()
    if row is None:
        raise NotFoundError("Food place not found.")
    return row[0], row[1]


def _provenance(place: FoodPlace) -> dict[str, Any]:
    return {
        "is_synthetic": place.is_synthetic,
        "synthetic_dataset": place.synthetic_dataset,
        "data_source": DataSource.SYNTHETIC_SEED
        if place.is_synthetic
        else DataSource.ADMIN_ENTERED,
    }


# ---- Calendar ---------------------------------------------------------------------------------


def _calendar_rows(
    db: Session, institution_id: int, dataset: SyntheticDataset | None, start: date, end: date
) -> dict[date, AcademicCalendarDay]:
    rows = db.execute(
        select(AcademicCalendarDay).where(
            AcademicCalendarDay.institution_id == institution_id,
            _same_dataset(AcademicCalendarDay.synthetic_dataset, dataset),
            AcademicCalendarDay.day.between(start, end),
        )
    ).scalars()
    return {r.day: r for r in rows}


def _calendar_out(row: AcademicCalendarDay | None) -> s.CalendarDayOut:
    if row is None:
        return s.CalendarDayOut(
            is_exam=False, is_holiday=False, is_event=False, note=None, recorded=False
        )
    return s.CalendarDayOut(
        is_exam=row.is_exam,
        is_holiday=row.is_holiday,
        is_event=row.is_event,
        note=row.note,
        recorded=True,
    )


def _save_calendar(
    db: Session,
    place: FoodPlace,
    day: date,
    data: s.CalendarDayIn,
    actor_id: uuid.UUID,
) -> None:
    existing = _calendar_rows(db, place.institution_id, place.synthetic_dataset, day, day).get(day)
    regular = not (data.is_exam or data.is_holiday or data.is_event or data.note)
    if regular:
        if existing is not None:
            db.delete(existing)
        return
    row = existing or AcademicCalendarDay(
        institution_id=place.institution_id, day=day, **_provenance(place)
    )
    row.is_exam, row.is_holiday, row.is_event = data.is_exam, data.is_holiday, data.is_event
    row.note = data.note
    row.updated_by_id = actor_id
    db.add(row)


# ---- Day sheet --------------------------------------------------------------------------------


def _items(db: Session, place_id: uuid.UUID) -> list[tuple[MenuItem, str | None]]:
    return [
        (item, slug)
        for item, slug in db.execute(
            select(MenuItem, MealCategory.slug)
            .outerjoin(MealCategory, MealCategory.id == MenuItem.meal_category_id)
            .where(MenuItem.place_id == place_id, MenuItem.archived_at.is_(None))
            .order_by(MenuItem.name)
        ).all()
    ]


def _check_day(day: date) -> None:
    if day > today_dhaka() + timedelta(days=PRE_ORDER_DAYS_AHEAD):
        raise DemandValidationError(
            f"Choose a date at most {PRE_ORDER_DAYS_AHEAD} days ahead (Asia/Dhaka)."
        )
    if day < date(2000, 1, 1):
        raise DemandValidationError("Choose a date after 1 January 2000.")


def day_sheet(
    db: Session, settings: Settings, institution_id: int, place_id: uuid.UUID, day: date
) -> s.DaySheetOut:
    _check_day(day)
    place, category = get_place(db, settings, institution_id, place_id)
    sales = {
        (r.menu_item_id, r.meal_time): r
        for r in db.execute(
            select(CanteenSalesRecord).where(
                CanteenSalesRecord.place_id == place.id, CanteenSalesRecord.service_date == day
            )
        ).scalars()
    }
    pre = {
        (r.menu_item_id, r.meal_time): r
        for r in db.execute(
            select(CanteenPreOrder).where(
                CanteenPreOrder.place_id == place.id, CanteenPreOrder.service_date == day
            )
        ).scalars()
    }
    plans = _student_plans(db, place.id, day, day)
    recent: dict[uuid.UUID, set[MealTime]] = {}
    for item_id, meal in db.execute(
        select(CanteenSalesRecord.menu_item_id, CanteenSalesRecord.meal_time)
        .where(
            CanteenSalesRecord.place_id == place.id,
            CanteenSalesRecord.service_date.between(day - timedelta(days=60), day),
        )
        .distinct()
    ).all():
        recent.setdefault(item_id, set()).add(meal)

    rows: list[s.DaySheetRow] = []
    for item, meal_slug in _items(db, place.id):
        planned = {m for (i, m, _) in plans.counts if i == item.id}
        recorded = {m for (i, m) in (*sales, *pre) if i == item.id} | planned
        if not item.is_available and not recorded:
            continue
        meals = set(DEFAULT_MEALS.get(meal_slug, FALLBACK_MEALS)) | recent.get(item.id, set())
        for meal in sorted(meals | recorded, key=MEAL_ORDER.__getitem__):
            rec, po = sales.get((item.id, meal)), pre.get((item.id, meal))
            rows.append(
                s.DaySheetRow(
                    menu_item_id=item.id,
                    item_name=item.name,
                    meal_time=meal,
                    current_price_bdt=item.current_price_bdt,
                    is_available=item.is_available,
                    price_bdt=rec.price_bdt if rec else None,
                    prepared_qty=rec.prepared_qty if rec else None,
                    sold_qty=rec.sold_qty if rec else None,
                    leftover_qty=rec.leftover_qty if rec else None,
                    sold_out=rec.sold_out if rec else False,
                    pre_order_count=po.pre_order_count if po else None,
                    student_plans=plans.counts.get((item.id, meal, day), 0),
                )
            )
    rows.sort(key=lambda r: (MEAL_ORDER[r.meal_time], r.item_name.lower()))
    stats = _stats(db, [place.id]).get(place.id)
    calendar = _calendar_rows(db, institution_id, place.synthetic_dataset, day, day).get(day)
    return s.DaySheetOut(
        place=_place_out(place, category, stats),
        day=day,
        can_record_sales=day <= today_dhaka(),
        calendar=_calendar_out(calendar),
        rows=rows,
    )


def save_day(
    db: Session,
    settings: Settings,
    institution_id: int,
    place_id: uuid.UUID,
    day: date,
    body: s.DaySheetIn,
    actor_id: uuid.UUID,
) -> None:
    """Upsert (or clear) the sales and pre-orders of the listed items for ``day``."""
    _check_day(day)
    place, _ = get_place(db, settings, institution_id, place_id)
    future = day > today_dhaka()
    if future and any(e.prepared_qty is not None for e in body.entries):
        raise DemandValidationError(
            "Sales can be recorded only for today or earlier; future days take pre-orders."
        )
    items = {item.id: item for item, _ in _items(db, place.id)}
    unknown = {e.menu_item_id for e in body.entries} - items.keys()
    if unknown:
        raise DemandValidationError("Some menu items do not belong to this place.")

    sales = {
        (r.menu_item_id, r.meal_time): r
        for r in db.execute(
            select(CanteenSalesRecord).where(
                CanteenSalesRecord.place_id == place.id, CanteenSalesRecord.service_date == day
            )
        ).scalars()
    }
    pre = {
        (r.menu_item_id, r.meal_time): r
        for r in db.execute(
            select(CanteenPreOrder).where(
                CanteenPreOrder.place_id == place.id, CanteenPreOrder.service_date == day
            )
        ).scalars()
    }
    prov = _provenance(place)
    changed = {"sales_saved": 0, "sales_cleared": 0, "pre_orders_saved": 0, "pre_orders_cleared": 0}
    for e in body.entries:
        key = (e.menu_item_id, e.meal_time)
        rec = sales.get(key)
        if e.prepared_qty is None or e.sold_qty is None:
            if rec is not None:
                db.delete(rec)
                changed["sales_cleared"] += 1
        else:
            if rec is None:
                rec = CanteenSalesRecord(
                    institution_id=place.institution_id,
                    place_id=place.id,
                    menu_item_id=e.menu_item_id,
                    service_date=day,
                    meal_time=e.meal_time,
                    **prov,
                )
            rec.prepared_qty, rec.sold_qty = e.prepared_qty, e.sold_qty
            rec.leftover_qty, rec.sold_out = e.leftover_qty, e.sold_out
            rec.price_bdt = e.price_bdt or items[e.menu_item_id].current_price_bdt
            rec.recorded_by_id = actor_id
            db.add(rec)
            changed["sales_saved"] += 1
        po = pre.get(key)
        if e.pre_order_count is None:
            if po is not None:
                db.delete(po)
                changed["pre_orders_cleared"] += 1
        else:
            if po is None:
                po = CanteenPreOrder(
                    institution_id=place.institution_id,
                    place_id=place.id,
                    menu_item_id=e.menu_item_id,
                    service_date=day,
                    meal_time=e.meal_time,
                    **prov,
                )
            po.pre_order_count = e.pre_order_count
            po.recorded_by_id = actor_id
            db.add(po)
            changed["pre_orders_saved"] += 1
    if body.calendar is not None:
        _save_calendar(db, place, day, body.calendar, actor_id)
    db.flush()
    record_audit(
        db,
        "canteen_demand.day_saved",
        actor_id=actor_id,
        target_type="food_place",
        target_id=place.id,
        details={"day": day.isoformat(), **changed, "calendar": body.calendar is not None},
    )


# ---- Forecast ---------------------------------------------------------------------------------


@dataclass
class _Cached:
    model: forecasting.DemandModel
    evaluation: forecasting.Evaluation


_CACHE: OrderedDict[tuple[uuid.UUID, date, str], _Cached] = OrderedDict()
_CACHE_LOCK = threading.Lock()
_CACHE_MAX = 16


def clear_cache() -> None:
    with _CACHE_LOCK:
        _CACHE.clear()


def _fingerprint(db: Session, place: FoodPlace) -> str:
    """Changes whenever a sales, pre-order, student plan or calendar row of the place changes."""
    parts: list[Any] = [forecasting.CODE_VERSION]
    for model, where in (
        (CanteenSalesRecord, CanteenSalesRecord.place_id == place.id),
        (CanteenPreOrder, CanteenPreOrder.place_id == place.id),
        (MealIntention, MealIntention.place_id == place.id),
        (
            AcademicCalendarDay,
            and_(
                AcademicCalendarDay.institution_id == place.institution_id,
                _same_dataset(AcademicCalendarDay.synthetic_dataset, place.synthetic_dataset),
            ),
        ),
    ):
        count, latest, ids = db.execute(
            select(func.count(), func.max(model.updated_at), func.sum(model.id)).where(where)
        ).one()
        parts += [count, latest.isoformat() if latest else None, ids]
    return hashlib.sha256(repr(parts).encode()).hexdigest()


def _frame(rows: list[dict[str, Any]], columns: list[str]) -> pd.DataFrame:
    return pd.DataFrame(rows, columns=columns)


def _int_or_none(value: float | None) -> int | None:
    return None if value is None or (isinstance(value, float) and math.isnan(value)) else int(value)


def _float_or_none(value: float | None) -> float | None:
    if value is None or (isinstance(value, float) and math.isnan(value)):
        return None
    return round(float(value), 1)


def _metric(row: dict[str, float]) -> s.MetricRow:
    def val(key: str) -> float | None:
        v = row.get(key)
        return None if v is None or math.isnan(v) else round(float(v), 4)

    return s.MetricRow(
        mae=val("mae"),
        rmse=val("rmse"),
        wape=val("wape"),
        bias=val("bias"),
        rows=int(row.get("rows", 0)),
        range_coverage=val("range_coverage"),
    )


def forecast(
    db: Session,
    settings: Settings,
    institution_id: int,
    place_id: uuid.UUID,
    *,
    target_date: date | None,
    shortage_cost: float,
    waste_cost: float,
) -> s.ForecastOut:
    place, category = get_place(db, settings, institution_id, place_id)
    stats = _stats(db, [place.id]).get(place.id)
    latest = stats.latest if stats else None
    tomorrow = today_dhaka() + timedelta(days=1)
    stale = latest is not None and latest < today_dhaka() - timedelta(days=1)
    if target_date is None:
        # Tomorrow, unless the records stop earlier: then the day after the latest record.
        target = latest + timedelta(days=1) if stale and latest else tomorrow
    else:
        target = target_date
        if target > today_dhaka() + timedelta(days=FORECAST_DAYS_AHEAD):
            raise DemandValidationError(
                f"Forecasts are available at most {FORECAST_DAYS_AHEAD} days ahead."
            )
        if stats and stats.first and target <= stats.first:
            raise DemandValidationError("Choose a date after the first recorded sales day.")

    sales_rows = (
        db.execute(
            select(CanteenSalesRecord).where(
                CanteenSalesRecord.place_id == place.id, CanteenSalesRecord.service_date <= target
            )
        )
        .scalars()
        .all()
    )
    pre_rows = (
        db.execute(
            select(CanteenPreOrder).where(
                CanteenPreOrder.place_id == place.id, CanteenPreOrder.service_date <= target
            )
        )
        .scalars()
        .all()
    )
    first = min((r.service_date for r in sales_rows), default=target)
    calendar = _calendar_rows(db, institution_id, place.synthetic_dataset, first, target)
    items = {item.id: (item, slug) for item, slug in _items(db, place.id)}
    recorded_pre = {
        (r.menu_item_id, r.meal_time, r.service_date): r.pre_order_count for r in pre_rows
    }
    plans = _student_plans(db, place.id, None, target)

    def pre_orders(item_id: uuid.UUID, meal: MealTime, day: date) -> int | None:
        return plans.pre_orders(recorded_pre.get((item_id, meal, day)), item_id, meal, day)

    pre = {k: pre_orders(*k) for k in {*recorded_pre, *plans.counts}}

    def flags(day: date) -> dict[str, bool]:
        row = calendar.get(day)
        return {
            "is_exam": bool(row and row.is_exam),
            "is_holiday": bool(row and row.is_holiday),
            "is_event": bool(row and row.is_event),
        }

    columns = list(forecasting.INPUT_COLUMNS)
    history = _frame(
        [
            {
                "service_date": r.service_date,
                "item_id": str(r.menu_item_id),
                "meal_time": r.meal_time.value,
                "price_bdt": r.price_bdt,
                "pre_orders": pre_orders(r.menu_item_id, r.meal_time, r.service_date),
                "prepared": r.prepared_qty,
                "sold": r.sold_qty,
                "leftover": r.leftover_qty,
                "sold_out": r.sold_out,
                **flags(r.service_date),
            }
            for r in sales_rows
            if r.service_date < target
        ],
        columns,
    )
    # Series to forecast: sold in the last four weeks, or pre-ordered for the day; only
    # current, available menu items.
    window_start = target - timedelta(days=SERIES_LOOKBACK_DAYS)
    series = {
        (r.menu_item_id, r.meal_time) for r in sales_rows if window_start <= r.service_date < target
    } | {(i, m) for (i, m, d) in pre if d == target}
    series = {k for k in series if k[0] in items and items[k[0]][0].is_available}
    last_price = {
        (r.menu_item_id, r.meal_time): r.price_bdt
        for r in sorted(sales_rows, key=lambda r: r.service_date)
        if r.price_bdt is not None and r.service_date < target
    }
    target_frame = _frame(
        [
            {
                "service_date": target,
                "item_id": str(item_id),
                "meal_time": meal.value,
                "price_bdt": items[item_id][0].current_price_bdt or last_price.get((item_id, meal)),
                "pre_orders": pre_orders(item_id, meal, target),
                "prepared": None,
                "sold": None,
                "leftover": None,
                "sold_out": False,
                **flags(target),
            }
            for item_id, meal in sorted(series, key=lambda k: (MEAL_ORDER[k[1]], str(k[0])))
        ],
        columns,
    )

    notes: list[str] = []
    if target_frame.empty:
        result_items = pd.DataFrame(
            columns=[*forecasting.SERIES, "predicted", "q10", "q90", "recommended"]
        )
        method: forecasting.Method = "insufficient_history"
        fc = None
        notes.append(
            "No menu items have sales in the four weeks before this date and no pre-orders "
            "for it. Record a few days of sales to get a forecast."
        )
    else:
        fingerprint = _fingerprint(db, place)
        key = (place.id, target, fingerprint)
        with _CACHE_LOCK:
            cached = _CACHE.get(key)
            if cached is not None:
                _CACHE.move_to_end(key)
        fc = forecasting.forecast(
            history,
            target_frame,
            shortage_cost=shortage_cost,
            waste_cost=waste_cost,
            model=cached.model if cached else None,
            evaluation=cached.evaluation if cached else None,
        )
        if cached is None and fc.model is not None and fc.evaluation is not None:
            with _CACHE_LOCK:
                _CACHE[key] = _Cached(fc.model, fc.evaluation)
                while len(_CACHE) > _CACHE_MAX:
                    _CACHE.popitem(last=False)
        result_items = fc.items
        method = fc.method
        notes += fc.notes

    sold_on = {(r.menu_item_id, r.meal_time, r.service_date): r.sold_qty for r in sales_rows}
    out_items: list[s.ForecastItem] = []
    for row in result_items.to_dict(orient="records"):
        item_id, meal = uuid.UUID(str(row["item_id"])), MealTime(row["meal_time"])
        item = items[item_id][0]
        is_model = method == "model"
        out_items.append(
            s.ForecastItem(
                menu_item_id=item_id,
                item_name=item.name,
                meal_time=meal,
                price_bdt=item.current_price_bdt or last_price.get((item_id, meal)),
                pre_orders=pre_orders(item_id, meal, target),
                student_plans=plans.count(item_id, meal, target),
                predicted=_float_or_none(row["predicted"]),
                range_low=math.floor(row["q10"]) if is_model and _ok(row["q10"]) else None,
                range_high=math.ceil(row["q90"]) if is_model and _ok(row["q90"]) else None,
                recommended_prep=_int_or_none(row["recommended"]),
                sold_same_day_last_week=sold_on.get((item_id, meal, target - timedelta(days=7))),
                actual_sold=sold_on.get((item_id, meal, target)),
            )
        )

    out_items.sort(key=lambda i: (MEAL_ORDER[i.meal_time], i.item_name.lower()))
    known = [i for i in out_items if i.predicted is not None]
    actual = [i.actual_sold for i in out_items if i.actual_sold is not None]
    totals = s.ForecastTotals(
        predicted=round(sum(i.predicted or 0.0 for i in known), 1),
        range_low=sum(i.range_low or 0 for i in known) if method == "model" and known else None,
        range_high=sum(i.range_high or 0 for i in known) if method == "model" and known else None,
        recommended_prep=sum(i.recommended_prep or 0 for i in known),
        pre_orders=sum(i.pre_orders or 0 for i in out_items),
        student_plans=sum(i.student_plans or 0 for i in out_items),
        actual_sold=sum(actual) if actual else None,
    )
    meals = []
    for meal in MealTime:
        group = [i for i in known if i.meal_time == meal]
        if group:
            meals.append(
                s.MealTotal(
                    meal_time=meal,
                    predicted=round(sum(i.predicted or 0.0 for i in group), 1),
                    recommended_prep=sum(i.recommended_prep or 0 for i in group),
                )
            )

    evaluation = None
    if fc is not None and fc.evaluation is not None:
        ev = fc.evaluation
        daily = ev.daily.tail(28)
        evaluation = s.ForecastEvaluation(
            train_through=ev.train_through,
            test_days=ev.test_days,
            model=_metric(ev.metrics["model"]),
            baseline_same_weekday=_metric(ev.metrics["baseline_same_weekday"]),
            baseline_last_7_days=_metric(ev.metrics["baseline_last_7_days"]),
            daily=[
                s.DailyPoint(
                    day=pd.Timestamp(d["service_date"]).date(),
                    actual=int(d["actual"]),
                    predicted=round(float(d["predicted"]), 1),
                    baseline=_float_or_none(d["baseline"]),
                )
                for d in daily.to_dict(orient="records")
            ],
        )

    if target_date is None and stale and latest:
        notes.append(
            f"The latest recorded sales are from {latest.isoformat()}, so this shows the next "
            "day after them. Record recent days to forecast tomorrow."
        )
    elif latest and (target - latest).days > 2:
        notes.append(
            f"No sales are recorded after {latest.isoformat()}; the most recent days are missing "
            "from this forecast."
        )
    if target not in calendar:
        notes.append("No calendar entry for this date: it is treated as a regular class day.")
    recent_sell_outs = sum(
        1 for r in sales_rows if r.sold_out and window_start <= r.service_date < target
    )
    if recent_sell_outs:
        notes.append(
            f"{recent_sell_outs} item sell-outs in the last four weeks: on those days demand was "
            "higher than the recorded sales, so forecasts may be slightly low."
        )

    ratio = forecasting.critical_ratio(shortage_cost, waste_cost)
    trained_through = fc.trained_through if fc is not None else None
    model_version = None
    if method == "model":
        model_version = f"{forecasting.MODEL_FAMILY}-{forecasting.CODE_VERSION}"
    return s.ForecastOut(
        place=_place_out(place, category, stats),
        target_date=target,
        latest_sales_date=latest,
        method=method,
        model_version=model_version,
        trained_through=trained_through,
        history_days=fc.history_days if fc is not None else 0,
        training_rows=fc.training_rows if fc is not None else 0,
        shortage_cost=shortage_cost,
        waste_cost=waste_cost,
        critical_ratio=round(ratio, 4),
        calendar=_calendar_out(calendar.get(target)),
        totals=totals,
        meals=meals,
        items=out_items,
        evaluation=evaluation,
        synthetic=place.is_synthetic,
        notes=notes,
    )


def _ok(value: Any) -> bool:
    return value is not None and not (isinstance(value, float) and np.isnan(value))
