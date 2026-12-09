"""Canteen demand prediction through the API against real PostgreSQL."""

from __future__ import annotations

import uuid
from collections.abc import Iterator
from datetime import date, timedelta
from typing import Any

import numpy as np
import pytest
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from mealmind_api.core.config import Settings
from mealmind_api.db.enums import DataSource, MealTime, SyntheticDataset, UserRole
from mealmind_api.modules.audit.models import AuditLog
from mealmind_api.modules.canteen_demand import service
from mealmind_api.modules.canteen_demand.models import (
    AcademicCalendarDay,
    CanteenPreOrder,
    CanteenSalesRecord,
)
from mealmind_api.modules.catalog.models import FoodPlace
from mealmind_api.modules.demo import seeding

from .conftest import Api, UserFactory
from .test_recommendations import make_place

pytestmark = pytest.mark.db
TODAY = service.today_dhaka()


@pytest.fixture(autouse=True)
def fresh_cache() -> Iterator[None]:
    service.clear_cache()
    yield
    service.clear_cache()


@pytest.fixture
def admin(api: Api, make_user: UserFactory) -> Api:
    user = make_user(UserRole.ADMIN)
    api.login(user.email)
    return api


def canteen(admin: Api, items: int = 4) -> dict[str, Any]:
    place = make_place(
        admin, f"Test Canteen {uuid.uuid4().hex[:6]}", [40 + 10 * i for i in range(items)]
    )
    sheet = admin.get(f"/admin/canteen-demand/places/{place['id']}/days/{TODAY.isoformat()}")
    assert sheet.status_code == 200, sheet.text
    place["items"] = sorted({r["menu_item_id"] for r in sheet.json()["rows"]})
    return place


def add_history(db: Session, place: dict[str, Any], days: int, seed: int = 0) -> None:
    """Insert ``days`` of plausible sales ending yesterday (lunch only)."""
    rng = np.random.default_rng(seed)
    pid = uuid.UUID(place["id"])
    for d in range(days, 0, -1):
        day = TODAY - timedelta(days=d)
        for i, item in enumerate(place["items"]):
            mu = (20 + 8 * i) * (0.5 if day.weekday() in (4, 5) else 1.0)
            demand = int(rng.poisson(mu))
            prepared = int(mu * 1.3) + 2
            sold = min(demand, prepared)
            db.add(
                CanteenSalesRecord(
                    place_id=pid,
                    menu_item_id=uuid.UUID(item),
                    service_date=day,
                    meal_time=MealTime.LUNCH,
                    price_bdt=40 + 10 * i,
                    prepared_qty=prepared,
                    sold_qty=sold,
                    leftover_qty=prepared - sold,
                    sold_out=demand >= prepared,
                    data_source=DataSource.FIELD_SURVEY,
                )
            )
            db.add(
                CanteenPreOrder(
                    place_id=pid,
                    menu_item_id=uuid.UUID(item),
                    service_date=day,
                    meal_time=MealTime.LUNCH,
                    pre_order_count=int(rng.binomial(demand, 0.4)),
                    data_source=DataSource.FIELD_SURVEY,
                )
            )
    db.commit()


def entry(item: str, **values: Any) -> dict[str, Any]:
    return {"menu_item_id": item, "meal_time": "lunch", **values}


# ---- Access -----------------------------------------------------------------------------------


def test_admin_only(api: Api, make_user: UserFactory) -> None:
    assert api.get("/admin/canteen-demand/places").status_code == 401
    student = make_user(UserRole.STUDENT)
    api.login(student.email)
    assert api.get("/admin/canteen-demand/places").status_code == 403
    moderator = make_user(UserRole.MODERATOR)
    api.login(moderator.email)
    assert api.get("/admin/canteen-demand/places").status_code == 403


def test_places_list_includes_canteens(admin: Api) -> None:
    place = canteen(admin)
    listed = admin.get("/admin/canteen-demand/places")
    assert listed.status_code == 200
    assert listed.headers["cache-control"] == "private, no-store"
    row = next(p for p in listed.json() if p["id"] == place["id"])
    assert row["recorded_days"] == 0 and row["latest_sales_date"] is None
    assert admin.get(f"/admin/canteen-demand/places/{uuid.uuid4()}/forecast").status_code == 404


# ---- Recording ----------------------------------------------------------------------------------


def test_record_update_and_clear_a_day(admin: Api, db: Session) -> None:
    place = canteen(admin, items=2)
    a, b = place["items"]
    url = f"/admin/canteen-demand/places/{place['id']}/days/{TODAY.isoformat()}"
    body = {
        "calendar": {"is_exam": True, "note": "Midterms"},
        "entries": [
            entry(a, prepared_qty=50, sold_qty=42, leftover_qty=8, pre_order_count=20),
            entry(b, prepared_qty=30, sold_qty=30, sold_out=True),
        ],
    }
    saved = admin.put(url, json=body)
    assert saved.status_code == 200, saved.text
    rows = {r["menu_item_id"]: r for r in saved.json()["rows"]}
    assert rows[a]["sold_qty"] == 42 and rows[a]["pre_order_count"] == 20
    assert rows[a]["price_bdt"] == rows[a]["current_price_bdt"]  # defaults to current price
    assert rows[b]["sold_out"] is True
    assert saved.json()["calendar"] == {
        "is_exam": True,
        "is_holiday": False,
        "is_event": False,
        "note": "Midterms",
        "recorded": True,
    }
    record = db.execute(
        select(CanteenSalesRecord).where(CanteenSalesRecord.menu_item_id == uuid.UUID(a))
    ).scalar_one()
    assert record.is_synthetic is False and record.synthetic_dataset is None
    assert record.data_source == DataSource.ADMIN_ENTERED
    assert (
        db.execute(
            select(func.count()).where(
                AuditLog.action == "canteen_demand.day_saved", AuditLog.target_id == place["id"]
            )
        ).scalar_one()
        == 1
    )

    # Update one, clear the other, mark the day regular again (calendar row removed).
    again = admin.put(
        url,
        json={
            "calendar": {},
            "entries": [entry(a, prepared_qty=50, sold_qty=45), entry(b)],
        },
    )
    assert again.status_code == 200, again.text
    rows = {r["menu_item_id"]: r for r in again.json()["rows"]}
    assert rows[a]["sold_qty"] == 45 and rows[a]["pre_order_count"] is None
    assert rows[b]["prepared_qty"] is None
    assert again.json()["calendar"]["recorded"] is False


@pytest.mark.parametrize(
    "values",
    [
        {"prepared_qty": 10, "sold_qty": 11},
        {"prepared_qty": 10},
        {"prepared_qty": 10, "sold_qty": 5, "leftover_qty": 6},
        {"prepared_qty": 10, "sold_qty": 5, "sold_out": True},
        {"leftover_qty": 3},
        {"prepared_qty": -1, "sold_qty": 0},
    ],
)
def test_inconsistent_quantities_are_rejected(admin: Api, values: dict[str, Any]) -> None:
    place = canteen(admin, items=1)
    url = f"/admin/canteen-demand/places/{place['id']}/days/{TODAY.isoformat()}"
    response = admin.put(url, json={"entries": [entry(place["items"][0], **values)]})
    assert response.status_code == 422, response.text


def test_future_days_take_pre_orders_only(admin: Api) -> None:
    place = canteen(admin, items=1)
    item = place["items"][0]
    tomorrow = (TODAY + timedelta(days=1)).isoformat()
    url = f"/admin/canteen-demand/places/{place['id']}/days/{tomorrow}"
    sheet = admin.get(url).json()
    assert sheet["can_record_sales"] is False
    bad = admin.put(url, json={"entries": [entry(item, prepared_qty=5, sold_qty=5)]})
    assert bad.status_code == 422
    ok = admin.put(url, json={"entries": [entry(item, pre_order_count=12)]})
    assert ok.status_code == 200, ok.text
    far = (TODAY + timedelta(days=service.PRE_ORDER_DAYS_AHEAD + 1)).isoformat()
    assert admin.get(f"/admin/canteen-demand/places/{place['id']}/days/{far}").status_code == 422


def test_items_of_other_places_and_csrf(admin: Api) -> None:
    one, other = canteen(admin, items=1), canteen(admin, items=1)
    url = f"/admin/canteen-demand/places/{one['id']}/days/{TODAY.isoformat()}"
    foreign = admin.put(url, json={"entries": [entry(other["items"][0], pre_order_count=1)]})
    assert foreign.status_code == 422
    no_csrf = admin.put(url, json={"entries": []}, csrf=False)
    assert no_csrf.status_code == 403


def test_database_keeps_item_in_place(admin: Api, db: Session) -> None:
    one, other = canteen(admin, items=1), canteen(admin, items=1)
    db.add(
        CanteenSalesRecord(
            place_id=uuid.UUID(one["id"]),
            menu_item_id=uuid.UUID(other["items"][0]),
            service_date=TODAY,
            meal_time=MealTime.LUNCH,
            prepared_qty=5,
            sold_qty=5,
            data_source=DataSource.ADMIN_ENTERED,
        )
    )
    with pytest.raises(IntegrityError):
        db.flush()
    db.rollback()


def test_records_inherit_synthetic_provenance(admin: Api, db: Session) -> None:
    place = canteen(admin, items=1)
    row = db.get(FoodPlace, uuid.UUID(place["id"]))
    assert row is not None
    row.is_synthetic, row.synthetic_dataset = True, SyntheticDataset.DEV_FIXTURE
    row.data_source = DataSource.SYNTHETIC_SEED
    db.commit()
    url = f"/admin/canteen-demand/places/{place['id']}/days/{TODAY.isoformat()}"
    response = admin.put(
        url,
        json={
            "calendar": {"is_holiday": True},
            "entries": [entry(place["items"][0], prepared_qty=5, sold_qty=4)],
        },
    )
    assert response.status_code == 200, response.text
    record = db.execute(
        select(CanteenSalesRecord).where(CanteenSalesRecord.place_id == row.id)
    ).scalar_one()
    assert record.synthetic_dataset == SyntheticDataset.DEV_FIXTURE
    assert record.data_source == DataSource.SYNTHETIC_SEED
    cal = (
        db.execute(select(AcademicCalendarDay).where(AcademicCalendarDay.day == TODAY))
        .scalars()
        .all()
    )
    assert [c.synthetic_dataset for c in cal] == [SyntheticDataset.DEV_FIXTURE]


# ---- Forecast -----------------------------------------------------------------------------------


def test_forecast_methods_follow_history_length(admin: Api, db: Session) -> None:
    place = canteen(admin, items=6)
    url = f"/admin/canteen-demand/places/{place['id']}/forecast"
    empty = admin.get(url).json()
    assert empty["method"] == "insufficient_history" and empty["items"] == []
    assert empty["target_date"] == (TODAY + timedelta(days=1)).isoformat()

    add_history(db, place, days=10)
    service.clear_cache()
    baseline = admin.get(url).json()
    assert baseline["method"] == "baseline" and baseline["evaluation"] is None
    assert all(i["range_low"] is None for i in baseline["items"])
    assert all(i["predicted"] is not None for i in baseline["items"])


def test_model_forecast_end_to_end(admin: Api, db: Session) -> None:
    place = canteen(admin, items=6)
    add_history(db, place, days=90, seed=1)
    tomorrow = TODAY + timedelta(days=1)
    admin.put(
        f"/admin/canteen-demand/places/{place['id']}/days/{tomorrow.isoformat()}",
        json={
            "calendar": {"is_event": True, "note": "Cultural week"},
            "entries": [entry(i, pre_order_count=15) for i in place["items"]],
        },
    )
    url = f"/admin/canteen-demand/places/{place['id']}/forecast"
    body = admin.get(url).json()
    assert body["method"] == "model", body["notes"]
    assert body["target_date"] == tomorrow.isoformat()
    assert body["model_version"].startswith("canteen-demand-hgb-")
    assert body["trained_through"] == (TODAY - timedelta(days=1)).isoformat()
    assert body["calendar"]["is_event"] is True
    assert body["critical_ratio"] == pytest.approx(0.6)
    assert len(body["items"]) == 6
    for item in body["items"]:
        assert item["pre_orders"] == 15
        assert item["range_low"] <= item["recommended_prep"] <= item["range_high"]
    totals = body["totals"]
    assert totals["recommended_prep"] == sum(i["recommended_prep"] for i in body["items"])
    assert totals["range_low"] <= totals["predicted"] <= totals["range_high"]
    ev = body["evaluation"]
    assert ev["model"]["rows"] > 0 and ev["daily"]
    assert ev["model"]["mae"] < ev["baseline_last_7_days"]["mae"]
    assert date.fromisoformat(ev["train_through"]) < TODAY

    cautious = admin.get(url, params={"shortage_cost": 4, "waste_cost": 1}).json()
    pairs = zip(cautious["items"], body["items"], strict=True)
    assert all(c["recommended_prep"] >= b["recommended_prep"] for c, b in pairs)
    assert admin.get(url, params={"waste_cost": 0}).status_code == 422

    # A past date is a backtest: history stops the day before and actual sales are shown.
    past = admin.get(url, params={"target_date": (TODAY - timedelta(days=3)).isoformat()}).json()
    assert past["trained_through"] == (TODAY - timedelta(days=4)).isoformat()
    assert past["totals"]["actual_sold"] is not None
    far = (TODAY + timedelta(days=service.FORECAST_DAYS_AHEAD + 1)).isoformat()
    assert admin.get(url, params={"target_date": far}).status_code == 422


def test_demo_seed_adds_and_resets_canteen_history(db: Session, auth_settings: Settings) -> None:
    seeded = seeding.seed_demo(db, auth_settings)
    demo = SyntheticDataset.DEMO
    sales = db.execute(
        select(func.count()).where(CanteenSalesRecord.synthetic_dataset == demo)
    ).scalar_one()
    assert sales == seeded.counts["canteen_sales_records"] > 10_000
    assert (
        db.execute(
            select(func.count()).where(
                CanteenSalesRecord.place_id.in_(
                    select(FoodPlace.id).where(FoodPlace.synthetic_dataset.is_distinct_from(demo))
                ),
                CanteenSalesRecord.synthetic_dataset == demo,
            )
        ).scalar_one()
        == 0
    )
    assert seeding.seed_demo(db, auth_settings).action == "unchanged"
    removed = seeding.reset_and_commit(db, auth_settings)
    assert removed["canteen_sales_records"] == sales
    for model in (CanteenSalesRecord, CanteenPreOrder, AcademicCalendarDay):
        assert (
            db.execute(select(func.count()).where(model.synthetic_dataset == demo)).scalar_one()
            == 0
        )
