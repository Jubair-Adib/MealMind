"""Synthetic canteen sales for the demo dataset: determinism, invariants, built-in structure."""

from __future__ import annotations

import statistics
from collections import defaultdict
from datetime import timedelta

import pandas as pd
import pytest

from mealmind_api.modules.canteen_demand import demo
from mealmind_api.modules.canteen_demand.service import DEMAND_CATEGORIES
from mealmind_api.modules.demo import generator as g
from mealmind_ml.demand import forecasting

from .test_demo_generator import REFERENCE


@pytest.fixture(scope="module")
def world() -> g.DemoWorld:
    return g.generate(REFERENCE)


@pytest.fixture(scope="module")
def demand(world: g.DemoWorld) -> demo.DemandWorld:
    return demo.generate(world, g.DEFAULT_SEED)


def test_deterministic(world: g.DemoWorld, demand: demo.DemandWorld) -> None:
    assert demo.generate(world, g.DEFAULT_SEED).content_hash() == demand.content_hash()
    assert demo.generate(world, g.DEFAULT_SEED + 1).content_hash() != demand.content_hash()


def test_only_demo_canteens_and_valid_quantities(
    world: g.DemoWorld, demand: demo.DemandWorld
) -> None:
    categories = {p.ref: p.category for p in world.places}
    assert {categories[r.place_ref] for r in demand.sales} <= set(DEMAND_CATEGORIES)
    for r in demand.sales:
        assert 0 <= r.sold <= r.prepared
        assert r.leftover == r.prepared - r.sold
        assert not r.sold_out or r.sold == r.prepared
        assert demand.first_day <= r.day <= demand.last_day
    keys = [(r.item_ref, r.day, r.meal_time) for r in demand.sales]
    assert len(keys) == len(set(keys))
    target = demand.last_day + timedelta(days=1)
    assert any(p.day == target for p in demand.pre_orders)
    assert not any(r.day == target for r in demand.sales)
    assert all(c.note.startswith("Synthetic") for c in demand.calendar)


def test_built_in_patterns(demand: demo.DemandWorld, world: g.DemoWorld) -> None:
    categories = {p.ref: p.category for p in world.places}
    calendar = {c.day: c for c in demand.calendar}
    by_kind: dict[str, list[int]] = defaultdict(list)
    for r in demand.sales:
        if categories[r.place_ref] != "canteen":
            continue
        cal = calendar.get(r.day)
        if cal and cal.is_holiday:
            by_kind["holiday"].append(r.sold)
        elif r.day.weekday() == 4:
            by_kind["friday"].append(r.sold)
        elif cal is None and r.day.weekday() in (0, 1, 2, 3, 6):
            by_kind["regular"].append(r.sold)
    regular = statistics.mean(by_kind["regular"])
    assert statistics.mean(by_kind["friday"]) < 0.7 * regular
    assert statistics.mean(by_kind["holiday"]) < 0.6 * regular
    assert 0.02 < statistics.mean(r.sold_out for r in demand.sales) < 0.4


def test_forecasting_pipeline_runs_on_a_demo_canteen(demand: demo.DemandWorld) -> None:
    """Pipeline check on synthetic data (not evidence of real-world accuracy)."""
    place = max({r.place_ref for r in demand.sales})
    calendar = {c.day: c for c in demand.calendar}
    pre = {(p.item_ref, p.meal_time, p.day): p.count for p in demand.pre_orders}
    rows = [
        {
            "service_date": r.day,
            "item_id": r.item_ref,
            "meal_time": r.meal_time,
            "price_bdt": r.price_bdt,
            "pre_orders": pre.get((r.item_ref, r.meal_time, r.day)),
            "prepared": r.prepared,
            "sold": r.sold,
            "leftover": r.leftover,
            "sold_out": r.sold_out,
            "is_exam": bool(calendar.get(r.day) and calendar[r.day].is_exam),
            "is_holiday": bool(calendar.get(r.day) and calendar[r.day].is_holiday),
            "is_event": bool(calendar.get(r.day) and calendar[r.day].is_event),
        }
        for r in demand.sales
        if r.place_ref == place
    ]
    history = pd.DataFrame(rows)
    last = history["service_date"].max()
    target = history[history["service_date"] == last].copy()
    target["service_date"] = last + timedelta(days=1)
    target[["prepared", "sold", "leftover"]] = None
    fc = forecasting.forecast(history, target)
    assert fc.method == "model" and fc.evaluation is not None
    metrics = fc.evaluation.metrics
    assert metrics["model"]["mae"] < metrics["baseline_last_7_days"]["mae"]
