"""Smart meal combo endpoint (Feature 04) against real PostgreSQL."""

from __future__ import annotations

import uuid
from collections.abc import Callable
from typing import Any

import pytest

from mealmind_api.db.enums import UserRole

from .conftest import Api, UserFactory
from .test_recommendations import NOW, make_place

pytestmark = pytest.mark.db


@pytest.fixture
def admin(new_api: Callable[[], Api], make_user: UserFactory) -> Api:
    client = new_api()
    client.login(make_user(UserRole.ADMIN).email)
    return client


@pytest.fixture
def t() -> str:
    return uuid.uuid4().hex[:6]


def place_with_menu(admin: Api, name: str, menu: dict[str, int | None]) -> dict[str, Any]:
    place = make_place(admin, name, [], publish=False)
    for item_name, price in menu.items():
        body: dict[str, Any] = {"name": item_name, "data_source": "field_survey"}
        if price is not None:
            body["price"] = {"price_bdt": price, "observed_at": NOW.isoformat(), "verified": True}
        created = admin.post(f"/admin/places/{place['id']}/menu-items", json=body)
        assert created.status_code == 201, created.text
    assert admin.post(f"/admin/places/{place['id']}/publish").status_code == 200
    return place


def combos(api: Api, t: str, **params: Any) -> list[dict[str, Any]]:
    response = api.get("/meal-combos", params={"limit": 20, **params})
    assert response.status_code == 200, response.text
    assert response.headers["cache-control"] == "public, max-age=60"
    return [c for c in response.json()["combos"] if t in c["place"]["name"]]


def test_best_combo_per_place_ranked_by_coverage_then_price(
    admin: Api,
    api: Api,
    t: str,
) -> None:
    place_with_menu(
        admin,
        f"Full {t}",
        {"Plain rice": 20, "Chicken curry": 50, "Dal": 10, "Sobji bhaji": 15, "Cha": 8},
    )
    place_with_menu(admin, f"Cheap {t}", {"Rice, dal & bhaji": 40, "Egg fry": 20})
    place_with_menu(admin, f"Partial {t}", {"Plain rice": 15, "Dal": 5})
    # Beef has no known price: never treated as affordable.
    place_with_menu(admin, f"Unpriced {t}", {"Beef curry": None, "Khichuri": 30})
    unpublished = make_place(admin, f"Hidden {t}", [], publish=False)
    admin.post(
        f"/admin/places/{unpublished['id']}/menu-items",
        json={"name": "Dal", "data_source": "field_survey"},
    )

    found = combos(api, t, budget_bdt=100)
    assert [c["place"]["name"] for c in found] == [
        f"Cheap {t}",
        f"Full {t}",
        f"Partial {t}",
        f"Unpriced {t}",
    ]
    cheap, full, partial, unpriced = found
    assert [i["name"] for i in cheap["items"]] == ["Rice, dal & bhaji", "Egg fry"]
    assert (cheap["total_bdt"], cheap["saved_bdt"], cheap["missing"]) == (60, 40, [])
    assert cheap["items"][0]["groups"] == ["rice", "vegetable", "dal"]
    assert cheap["items"][0]["price_checked_at"] is not None
    assert full["total_bdt"] == 95 and "Cha" not in [i["name"] for i in full["items"]]
    assert unpriced["covered"] == ["rice", "dal"] and unpriced["missing"] == [
        "protein",
        "vegetable",
    ]
    assert partial["total_bdt"] == 20

    # The budget is a hard limit: at Tk 60 the full place can no longer cover everything.
    tight = {c["place"]["name"]: c for c in combos(api, t, budget_bdt=60)}
    assert tight[f"Cheap {t}"]["total_bdt"] == 60
    assert tight[f"Full {t}"]["total_bdt"] <= 60
    assert tight[f"Full {t}"]["missing"] != []

    # Only the wanted groups count.
    only = combos(api, t, budget_bdt=100, groups=["rice", "dal"])
    assert only[0]["place"]["name"] == f"Partial {t}"
    assert only[0]["covered"] == ["rice", "dal"] and only[0]["total_bdt"] == 20


def test_validation(api: Api) -> None:
    assert api.get("/meal-combos", params={"budget_bdt": 5}).status_code == 422
    assert api.get("/meal-combos", params={"budget_bdt": 2000}).status_code == 422
    assert api.get("/meal-combos").status_code == 422
    assert api.get("/meal-combos", params={"budget_bdt": 100, "groups": "dessert"}).status_code == (
        422
    )
    body = api.get("/meal-combos", params={"budget_bdt": 100, "groups": ["dal", "rice"]}).json()
    assert body["wanted"] == ["rice", "dal"]
