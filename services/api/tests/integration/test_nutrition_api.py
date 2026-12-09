"""Healthy food mode (Feature 06) against real PostgreSQL."""

from __future__ import annotations

import uuid
from collections.abc import Callable
from typing import Any

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from mealmind_api.db.enums import UserRole
from mealmind_api.modules.audit.models import AuditLog
from mealmind_api.modules.nutrition.models import MenuItemNutrition

from .conftest import Api, UserFactory
from .test_recommendations import NOW, make_place

pytestmark = pytest.mark.db


@pytest.fixture
def admin(new_api: Callable[[], Api], make_user: UserFactory) -> Api:
    client = new_api()
    client.login(make_user(UserRole.ADMIN).email)
    return client


def add_item(
    admin: Api, place_id: str, name: str, price: int | None, veg: bool | None = None
) -> str:
    body: dict[str, Any] = {"name": name, "data_source": "field_survey"}
    if price is not None:
        body["price"] = {"price_bdt": price, "observed_at": NOW.isoformat(), "verified": True}
    if veg is not None:
        body |= {"is_vegetarian": veg, "dietary_info_source": "field_survey"}
    created = admin.post(f"/admin/places/{place_id}/menu-items", json=body)
    assert created.status_code == 201, created.text
    return str(created.json()["id"])


def facts(kcal: int, p: float, c: float, f: float, **extra: Any) -> dict[str, Any]:
    return {
        "serving_description": "1 plate",
        "serving_grams": 400,
        "calories_kcal": kcal,
        "protein_g": p,
        "carbs_g": c,
        "fat_g": f,
        "basis": "estimate",
        "source": "Bangladesh Food Composition Table 2013: rice boiled 250 g, dal 150 g",
        **extra,
    }


def healthy(api: Api, t: str, **params: Any) -> list[dict[str, Any]]:
    response = api.get("/healthy-items", params={"limit": 50, **params})
    assert response.status_code == 200, response.text
    return [i for i in response.json()["items"] if t in i["place"]["name"]]


def test_admin_records_nutrition_and_filters_use_it(admin: Api, api: Api, db: Session) -> None:
    t = uuid.uuid4().hex[:6]
    place = make_place(admin, f"Canteen {t}", [], publish=False)
    dal = add_item(admin, place["id"], "Rice, dal & bhaji", 60, veg=True)
    chicken = add_item(admin, place["id"], "Chicken curry with rice", 120, veg=False)
    egg = add_item(admin, place["id"], "Egg curry", 40)
    add_item(admin, place["id"], "Fuchka", 40, veg=True)  # no nutrition: never "healthy"
    assert admin.post(f"/admin/places/{place['id']}/publish").status_code == 200

    # Calories that do not match the macros are refused.
    bad = admin.put(f"/admin/menu-items/{dal}/nutrition", json=facts(520, 200, 92, 8))
    assert bad.status_code == 422 and "Calories" in bad.json()["error"]["message"]
    # A source is required.
    assert (
        admin.put(
            f"/admin/menu-items/{dal}/nutrition", json=facts(520, 18, 92, 8, source="")
        ).status_code
        == 422
    )
    # Students cannot write.
    assert api.put(
        f"/admin/menu-items/{dal}/nutrition", json=facts(520, 18, 92, 8)
    ).status_code in (
        401,
        403,
    )

    ok = admin.put(f"/admin/menu-items/{dal}/nutrition", json=facts(520, 18, 92, 8))
    assert ok.status_code == 200, ok.text
    assert ok.json()["nutrition"]["calories_kcal"] == 520
    assert ok.json()["nutrition"]["synthetic_dataset"] is None  # real place: real row
    admin.put(
        f"/admin/menu-items/{chicken}/nutrition",
        json=facts(600, 30, 75, 18, basis="verified", source="Standard recipe weighed on site"),
    )
    admin.put(f"/admin/menu-items/{egg}/nutrition", json=facts(230, 13, 6, 17))
    row = db.execute(
        select(MenuItemNutrition).where(MenuItemNutrition.menu_item_id == uuid.UUID(dal))
    ).scalar_one()
    assert row.is_synthetic is False and row.recorded_by_id is not None
    assert (
        db.execute(select(AuditLog).where(AuditLog.action == "nutrition.recorded")).first()
        is not None
    )

    # Public menu shows the values with basis and source.
    menu = api.get(f"/places/{place['slug']}/menu").json()["items"]
    by_name = {i["name"]: i for i in menu}
    assert by_name["Chicken curry with rice"]["nutrition"]["basis"] == "verified"
    assert by_name["Fuchka"]["nutrition"] is None

    everything = healthy(api, t)
    assert [i["name"] for i in everything] == [
        "Egg curry",
        "Rice, dal & bhaji",
        "Chicken curry with rice",
    ]
    tags = {i["name"]: i["tags"] for i in everything}
    assert tags["Rice, dal & bhaji"] == ["vegetarian", "less_oily", "budget_protein"]
    assert tags["Chicken curry with rice"] == ["high_protein", "balanced", "budget_protein"]
    assert tags["Egg curry"] == ["low_calorie", "budget_protein"]

    assert [i["name"] for i in healthy(api, t, filters=["high_protein"])] == [
        "Chicken curry with rice"
    ]
    assert [i["name"] for i in healthy(api, t, filters=["vegetarian", "less_oily"])] == [
        "Rice, dal & bhaji"
    ]
    assert healthy(api, t, filters=["vegetarian", "high_protein"]) == []
    assert [i["name"] for i in healthy(api, t, budget_bdt=60)] == ["Egg curry", "Rice, dal & bhaji"]
    assert [i["name"] for i in healthy(api, t, verified_only=True)] == ["Chicken curry with rice"]
    by_value = healthy(api, t, filters=["budget_protein"], sort="protein_per_taka")
    assert by_value[0]["name"] == "Egg curry"  # 13 g for Tk 40
    body = api.get("/healthy-items").json()
    assert set(body["rules"]) == {
        "high_protein",
        "low_calorie",
        "vegetarian",
        "less_oily",
        "balanced",
        "budget_protein",
    }

    # Combos add up protein only when every item has recorded nutrition.
    combos = api.get("/meal-combos", params={"budget_bdt": 100, "limit": 20}).json()["combos"]
    mine = next(c for c in combos if c["place"]["name"] == f"Canteen {t}")
    assert mine["protein_g"] == pytest.approx(
        sum(
            {"Rice, dal & bhaji": 18, "Egg curry": 13, "Chicken curry with rice": 30}[i["name"]]
            for i in mine["items"]
        )
    )
    assert mine["protein_basis"] == "estimate"

    # Removing the values takes the item out of the healthy list.
    gone = admin.delete(f"/admin/menu-items/{egg}/nutrition")
    assert gone.status_code == 200 and gone.json()["nutrition"] is None
    assert "Egg curry" not in [i["name"] for i in healthy(api, t)]


def test_validation(api: Api) -> None:
    assert api.get("/healthy-items", params={"filters": "gluten_free"}).status_code == 422
    assert api.get("/healthy-items", params={"sort": "taste"}).status_code == 422
    assert api.get("/healthy-items", params={"budget_bdt": 5}).status_code == 422


def test_rows_stay_with_their_item_and_label_provenance(admin: Api, db: Session) -> None:
    from decimal import Decimal

    from sqlalchemy.exc import IntegrityError

    t = uuid.uuid4().hex[:6]
    one = make_place(admin, f"One {t}", [])
    other = make_place(admin, f"Other {t}", [])
    item = uuid.UUID(add_item(admin, one["id"], "Dal", 15))

    def row(place_id: str, **extra: Any) -> MenuItemNutrition:
        return MenuItemNutrition(
            menu_item_id=item,
            place_id=uuid.UUID(place_id),
            serving_description="1 bowl",
            calories_kcal=150,
            protein_g=Decimal(9),
            carbs_g=Decimal(22),
            fat_g=Decimal(3),
            basis="estimate",
            source="Bangladesh Food Composition Table 2013",
            **extra,
        )

    for bad in (row(other["id"]), row(one["id"], is_synthetic=True)):
        db.add(bad)
        with pytest.raises(IntegrityError):
            db.flush()
        db.rollback()
