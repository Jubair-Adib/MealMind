"""Meal budget planner (Feature 09) against real PostgreSQL."""

from __future__ import annotations

import uuid
from collections.abc import Callable
from typing import Any

import pytest
from sqlalchemy.orm import Session

from mealmind_api.db.enums import UserRole
from mealmind_api.modules.budget_planner.models import MealBudgetPlan

from .conftest import Api, UserFactory
from .test_recommendations import NOW, make_place

pytestmark = pytest.mark.db
SHARES = {"breakfast": 25, "lunch": 40, "snacks": 10, "dinner": 25}


def item(admin: Api, place_id: str, name: str, price: int, category: str | None) -> None:
    body: dict[str, Any] = {
        "name": name,
        "data_source": "field_survey",
        "price": {"price_bdt": price, "observed_at": NOW.isoformat(), "verified": True},
    }
    if category:
        body["meal_category_slug"] = category
    r = admin.post(f"/admin/places/{place_id}/menu-items", json=body)
    assert r.status_code == 201, r.text


def test_plan_is_saved_per_student_and_validated(
    new_api: Callable[[], Api], make_user: UserFactory, db: Session
) -> None:
    anon = new_api()
    assert anon.get("/me/budget-plan").status_code == 401
    me = new_api()
    user = make_user()
    me.login(user.email)

    example = me.get("/me/budget-plan").json()
    assert example["saved"] is False and example["per_day_bdt"] == 200
    assert [m["amount_bdt"] for m in example["meals"]] == [50, 80, 20, 50]

    saved = me.put(
        "/me/budget-plan",
        json={"total_bdt": 1000, "days": 5, "shares": {**SHARES, "snacks": 0, "lunch": 50}},
    )
    assert saved.status_code == 200, saved.text
    body = saved.json()
    assert body["saved"] is True and body["per_day_bdt"] == 200
    assert {m["meal"]: m["amount_bdt"] for m in body["meals"]} == {
        "breakfast": 50,
        "lunch": 100,
        "snacks": 0,
        "dinner": 50,
    }
    assert me.get("/me/budget-plan").json()["days"] == 5
    row = db.get(MealBudgetPlan, user.id)
    assert row is not None and row.is_synthetic is False

    for bad in (
        {"total_bdt": 1000, "days": 5, "shares": {**SHARES, "lunch": 50}},  # 110 %
        {"total_bdt": 50, "days": 7, "shares": SHARES},  # Tk 7 a day
        {"total_bdt": 1000, "days": 5, "shares": SHARES, "extra": 1},
    ):
        assert me.put("/me/budget-plan", json=bad).status_code == 422

    assert me.delete("/me/budget-plan").json()["saved"] is False
    assert me.get("/me/budget-plan").json()["saved"] is False


def test_options_show_what_each_meal_budget_buys(
    new_api: Callable[[], Api], make_user: UserFactory, api: Api
) -> None:
    t = uuid.uuid4().hex[:6]
    admin = new_api()
    admin.login(make_user(UserRole.ADMIN).email)
    cheap = make_place(admin, f"Cheap {t}", [])
    good = make_place(admin, f"Good {t}", [])
    item(admin, cheap["id"], f"Paratha {t}", 15, "breakfast")
    item(admin, cheap["id"], f"Bhat dal {t}", 45, "rice-meals")
    item(admin, cheap["id"], f"Bhuna khichuri {t}", 75, "rice-meals")
    item(admin, good["id"], f"Kacchi {t}", 180, "rice-meals")
    item(admin, good["id"], f"Cha {t}", 10, "beverages")
    item(admin, good["id"], f"Plain item {t}", 60, None)  # no category: counted for lunch

    # Tk 145 a day: breakfast 20, lunch 80, snacks 4, dinner 41 (largest remainder).
    q = {
        "total_bdt": 1015,
        "days": 7,
        "breakfast_pct": 14,
        "lunch_pct": 55,
        "snacks_pct": 3,
        "dinner_pct": 28,
    }
    r = api.get("/budget-plan/options", params=q)
    assert r.status_code == 200, r.text
    plan = r.json()["plan"]
    assert plan["per_day_bdt"] == 145 and plan["saved"] is False
    assert [m["amount_bdt"] for m in plan["meals"]] == [20, 80, 4, 41]
    meals = {m["meal"]: m for m in r.json()["meals"]}

    def mine(meal: str) -> list[tuple[str, int]]:
        return [
            (o["item_name"], o["price_bdt"])
            for o in meals[meal]["options"]
            if o["place"]["name"].endswith(t)
        ]

    # Lunch Tk 80: the dearest item within budget per place (khichuri, not dal; plain item).
    lunch = {o["place"]["name"]: o["item_name"] for o in meals["lunch"]["options"]}
    assert meals["lunch"]["items_within"] >= 3
    # (other test places may outrank ours; only check ours when listed)
    if f"Cheap {t}" in lunch:
        assert lunch[f"Cheap {t}"] == f"Bhuna khichuri {t}"
    assert all(o["price_bdt"] <= 80 for o in meals["lunch"]["options"])
    assert all(o["price_bdt"] <= 20 for o in meals["breakfast"]["options"])
    # Dinner Tk 41 does not reach Bhat dal (45): never suggested.
    assert (f"Bhat dal {t}", 45) not in mine("dinner")
    # Snacks Tk 4: nothing fits; the shortfall to the cheapest snack is reported.
    snacks = meals["snacks"]
    if snacks["items_within"] == 0:
        assert snacks["shortfall_bdt"] == snacks["cheapest_bdt"] - 4 > 0
        assert snacks["options"] == []
    assert "rice-meals" in r.json()["categories"]["lunch"]

    assert api.get("/budget-plan/options", params={**q, "lunch_pct": 60}).status_code == 422
    assert api.get("/budget-plan/options", params={**q, "total_bdt": 70}).status_code == 422
    assert api.get("/budget-plan/options", params={"total_bdt": 800}).status_code == 422
