"""Synthetic canteen sales history for the demonstration dataset (``make seed-demo``).

Generated deterministically from the demo world (``modules/demo/generator.py``) for its
fictional canteens and hall dining rooms only. Nothing here describes a real canteen: demand,
pre-orders, preparation, sell-outs and the academic calendar (exam periods, holidays, campus
events) are all simulated, and every row is stored with ``is_synthetic = true`` and
``synthetic_dataset = 'demo'``.

Simulated process per (place, menu item, meal time, day):

* demand ~ Poisson-Gamma around a base that depends on the place's popularity, meal time,
  item price, weekday (Friday/Saturday quiet in canteens), exam periods (+12 %), holidays
  (x0.3; some canteens close), campus events (+30 % at lunch/snacks) and a mild season;
* pre-orders (student meal intentions) ~ 40 % of demand plus a few no-shows, not collected on
  about 8 % of days;
* the canteen prepares its same-weekday average of the last four weeks plus 30 % and two
  portions (more after a recent sell-out); sales are capped there (sell-out, about a fifth of
  item-days) and the rest is leftover;
* a quarter of the items had a Tk 5 price rise during the period.
"""

from __future__ import annotations

import hashlib
import json
import math
from dataclasses import asdict, dataclass, field
from datetime import date, timedelta
from typing import Any

import numpy as np
from sqlalchemy import insert, select
from sqlalchemy.orm import Session

from mealmind_api.db.enums import DataSource, MealTime, SyntheticDataset
from mealmind_api.modules.canteen_demand.models import (
    AcademicCalendarDay,
    CanteenPreOrder,
    CanteenSalesRecord,
)
from mealmind_api.modules.canteen_demand.service import DEFAULT_MEALS, DEMAND_CATEGORIES
from mealmind_api.modules.catalog.models import FoodPlace, MenuItem
from mealmind_api.modules.demo import generator as g

VERSION = "1.0.0"
HISTORY_DAYS = 300
CALENDAR_DAYS_AHEAD = 14
DEMO = SyntheticDataset.DEMO
BATCH = 5_000

MEAL_FACTOR = {
    MealTime.BREAKFAST: 0.7,
    MealTime.LUNCH: 1.0,
    MealTime.SNACKS: 0.6,
    MealTime.DINNER: 0.8,
}
# Monday ... Sunday (Friday/Saturday are the Bangladeshi weekend).
DOW_FACTOR = {
    "canteen": (1.05, 1.05, 1.0, 1.0, 0.45, 0.6, 1.1),
    "hall-dining": (1.0, 1.0, 1.0, 0.95, 0.8, 0.85, 1.0),
}


@dataclass(frozen=True)
class GCalendarDay:
    day: date
    is_exam: bool
    is_holiday: bool
    is_event: bool
    note: str


@dataclass(frozen=True)
class GSale:
    place_ref: str
    item_ref: str
    day: date
    meal_time: str
    price_bdt: int
    prepared: int
    sold: int
    leftover: int
    sold_out: bool


@dataclass(frozen=True)
class GPreOrder:
    place_ref: str
    item_ref: str
    day: date
    meal_time: str
    count: int


@dataclass
class DemandWorld:
    seed: int
    first_day: date
    last_day: date
    version: str = VERSION
    calendar: list[GCalendarDay] = field(default_factory=list)
    sales: list[GSale] = field(default_factory=list)
    pre_orders: list[GPreOrder] = field(default_factory=list)

    def counts(self) -> dict[str, int]:
        return {
            "canteen_calendar_days": len(self.calendar),
            "canteen_sales_records": len(self.sales),
            "canteen_pre_orders": len(self.pre_orders),
        }

    def content_hash(self) -> str:
        payload = json.dumps(asdict(self), sort_keys=True, default=str).encode()
        return hashlib.sha256(payload).hexdigest()


def _calendar(first: date, last: date, rng: np.random.Generator) -> dict[date, GCalendarDay]:
    days = [first + timedelta(days=i) for i in range((last - first).days + 1)]
    exam: set[date] = set()
    holiday: set[date] = set()
    for anchor in range(40, len(days), 150):  # ~3-week exam period twice a year
        start = anchor + int(rng.integers(0, 15))
        exam |= set(days[start : start + 18])
    for anchor in range(95, len(days), 130):  # ~9-day breaks
        start = anchor + int(rng.integers(0, 12))
        holiday |= set(days[start : start + 9])
    exam -= holiday
    events = {days[int(i)] for i in rng.choice(len(days), size=len(days) // 21, replace=False)}
    events -= holiday
    out: dict[date, GCalendarDay] = {}
    for d in days:
        if d in exam or d in holiday or d in events:
            label = (
                "Synthetic holiday"
                if d in holiday
                else "Synthetic exam period"
                if d in exam
                else "Synthetic campus event"
            )
            out[d] = GCalendarDay(d, d in exam, d in holiday, d in events, label)
    return out


def generate(world: g.DemoWorld, seed: int) -> DemandWorld:
    last = world.as_of
    first = last - timedelta(days=HISTORY_DAYS - 1)
    target = last + timedelta(days=1)
    rng = np.random.default_rng([seed, 4040])
    calendar = _calendar(first, last + timedelta(days=CALENDAR_DAYS_AHEAD), rng)
    demand_world = DemandWorld(seed=seed, first_day=first, last_day=last)
    demand_world.calendar = [calendar[d] for d in sorted(calendar)]

    items_by_place: dict[str, list[g.GMenuItem]] = {}
    for item in world.menu_items:
        if item.is_available and item.current_price_bdt is not None:
            items_by_place.setdefault(item.place_ref, []).append(item)

    places = sorted(
        (p for p in world.places if p.category in DEMAND_CATEGORIES and p.status == "active"),
        key=lambda p: p.ref,
    )
    for p_index, place in enumerate(places):
        prng = np.random.default_rng([seed, 4041, p_index])
        scale = 25 + 60 * place.popularity
        dow = DOW_FACTOR[place.category]
        closes_on_holidays = place.category == "canteen" and prng.random() < 0.5
        for item in sorted(items_by_place.get(place.ref, []), key=lambda i: i.ref):
            price_now = int(item.current_price_bdt or 0)
            rise_day = (
                first + timedelta(days=int(prng.integers(60, HISTORY_DAYS - 30)))
                if prng.random() < 0.25 and price_now > 10
                else None
            )
            share = float(prng.uniform(0.35, 1.0))
            for meal in DEFAULT_MEALS.get(item.meal_category, (MealTime.LUNCH,)):
                base = scale * MEAL_FACTOR[meal] * share * (price_now / 60) ** -0.35
                if place.category == "hall-dining" and meal == MealTime.DINNER:
                    base *= 1.25
                sold_history: dict[date, int] = {}
                sold_out_days: set[date] = set()
                for offset in range(HISTORY_DAYS + 1):
                    day = first + timedelta(days=offset)
                    cal = calendar.get(day)
                    price = price_now - 5 if rise_day and day < rise_day else price_now
                    mu = base * dow[day.weekday()] * (price / price_now) ** -0.6
                    mu *= 1 + 0.05 * math.sin(2 * math.pi * day.timetuple().tm_yday / 365)
                    mu *= 1 + 0.03 * offset / HISTORY_DAYS
                    if cal and cal.is_exam:
                        mu *= 1.12
                    if cal and cal.is_holiday:
                        mu *= 0.3 if place.category == "canteen" else 0.45
                    if cal and cal.is_event and meal in (MealTime.LUNCH, MealTime.SNACKS):
                        mu *= 1.3
                    demand = int(prng.poisson(max(mu, 0.3) * prng.gamma(20.0, 1 / 20.0)))
                    pre = int(prng.binomial(demand, 0.4) + prng.poisson(1.5))
                    collected = prng.random() >= 0.08
                    if day == target:
                        demand_world.pre_orders.append(
                            GPreOrder(place.ref, item.ref, day, meal.value, pre)
                        )
                        continue
                    if cal and cal.is_holiday and closes_on_holidays:
                        continue  # closed: nothing recorded
                    same_day = [
                        sold_history[d]
                        for k in (7, 14, 21, 28)
                        if (d := day - timedelta(days=k)) in sold_history
                    ]
                    expected = float(np.mean(same_day)) if same_day else mu
                    buffer = 1.3
                    if day - timedelta(days=7) in sold_out_days:
                        buffer += 0.15
                    prepared = max(3, round(expected * buffer + 2 + prng.normal(0, 1.5)))
                    sold = min(demand, prepared)
                    sold_history[day] = sold
                    if demand >= prepared:
                        sold_out_days.add(day)
                    demand_world.sales.append(
                        GSale(
                            place.ref,
                            item.ref,
                            day,
                            meal.value,
                            price,
                            prepared,
                            sold,
                            prepared - sold,
                            demand >= prepared,
                        )
                    )
                    if collected:
                        demand_world.pre_orders.append(
                            GPreOrder(place.ref, item.ref, day, meal.value, pre)
                        )
    return demand_world


def insert_world(db: Session, demand: DemandWorld, institution_id: int) -> None:
    """Insert the generated rows for the already-inserted demo places and menu items."""
    places = dict(
        db.execute(
            select(FoodPlace.external_ref, FoodPlace.id).where(
                FoodPlace.synthetic_dataset == DEMO, FoodPlace.institution_id == institution_id
            )
        ).all()
    )
    items = {
        (place_ref, item_ref): item_id
        for place_ref, item_ref, item_id in db.execute(
            select(FoodPlace.external_ref, MenuItem.external_ref, MenuItem.id)
            .join(FoodPlace, FoodPlace.id == MenuItem.place_id)
            .where(FoodPlace.synthetic_dataset == DEMO)
        ).all()
    }
    prov: dict[str, Any] = {
        "institution_id": institution_id,
        "data_source": DataSource.SYNTHETIC_SEED,
        "is_synthetic": True,
        "synthetic_dataset": DEMO,
    }
    if demand.calendar:
        db.execute(
            insert(AcademicCalendarDay),
            [
                {
                    **prov,
                    "day": c.day,
                    "is_exam": c.is_exam,
                    "is_holiday": c.is_holiday,
                    "is_event": c.is_event,
                    "note": c.note,
                }
                for c in demand.calendar
            ],
        )
    sales = [
        {
            **prov,
            "place_id": places[r.place_ref],
            "menu_item_id": items[(r.place_ref, r.item_ref)],
            "service_date": r.day,
            "meal_time": MealTime(r.meal_time),
            "price_bdt": r.price_bdt,
            "prepared_qty": r.prepared,
            "sold_qty": r.sold,
            "leftover_qty": r.leftover,
            "sold_out": r.sold_out,
        }
        for r in demand.sales
    ]
    for i in range(0, len(sales), BATCH):
        db.execute(insert(CanteenSalesRecord), sales[i : i + BATCH])
    pre = [
        {
            **prov,
            "place_id": places[r.place_ref],
            "menu_item_id": items[(r.place_ref, r.item_ref)],
            "service_date": r.day,
            "meal_time": MealTime(r.meal_time),
            "pre_order_count": r.count,
        }
        for r in demand.pre_orders
    ]
    for i in range(0, len(pre), BATCH):
        db.execute(insert(CanteenPreOrder), pre[i : i + BATCH])
    db.flush()
