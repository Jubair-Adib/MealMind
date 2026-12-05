"""Student meal intentions ("Plan your next meal", Feature 03) against real PostgreSQL."""

from __future__ import annotations

import uuid
from datetime import timedelta
from typing import Any

import pytest
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from mealmind_api.db.enums import MealTime, UserRole
from mealmind_api.modules.canteen_demand import service as demand
from mealmind_api.modules.canteen_demand.models import MealIntention
from mealmind_api.modules.identity.models import User

from .conftest import Api, UserFactory
from .test_canteen_demand import add_history, canteen
from .test_recommendations import make_place

pytestmark = pytest.mark.db
TODAY = demand.today_dhaka()
TOMORROW = TODAY + timedelta(days=1)


def plan_url(day: Any = TOMORROW, meal: str = "lunch") -> str:
    return f"/me/meal-intentions/{day.isoformat()}/{meal}"


def as_admin(api: Api, make_user: UserFactory) -> User:
    admin = make_user(UserRole.ADMIN)
    api.login(admin.email)
    return admin


def as_student(api: Api, make_user: UserFactory, *, synthetic: bool = False) -> User:
    student = make_user(UserRole.STUDENT, synthetic=synthetic)
    api.client.cookies.clear()
    api.login(student.email)
    return student


def test_sign_in_required(api: Api) -> None:
    assert api.get("/meal-plans/options").status_code == 401
    assert api.get("/me/meal-intentions").status_code == 401
    body = {"place_id": str(uuid.uuid4()), "menu_item_id": str(uuid.uuid4())}
    assert api.put(plan_url(), json=body).status_code == 401


def test_plan_change_and_withdraw(api: Api, make_user: UserFactory, db: Session) -> None:
    as_admin(api, make_user)
    place = canteen(api, items=2)
    other = canteen(api, items=1)
    as_student(api, make_user)

    options = api.get("/meal-plans/options")
    assert options.status_code == 200
    assert options.headers["cache-control"] == "private, no-store"
    data = options.json()
    assert data["first_day"] == TODAY.isoformat()
    assert data["last_day"] == (TODAY + timedelta(days=7)).isoformat()
    listed = next(p for p in data["places"] if p["id"] == place["id"])
    assert [i["meal_times"] for i in listed["items"]] == [["lunch"], ["lunch"]]
    assert {i["price_bdt"] for i in listed["items"]} == {40, 50}

    first, second = place["items"]
    saved = api.put(plan_url(), json={"place_id": place["id"], "menu_item_id": first})
    assert saved.status_code == 200, saved.text
    assert saved.json()["place_name"] == place["name"]

    # Saving again for the same meal replaces the plan (one per student, day and meal).
    changed = api.put(plan_url(), json={"place_id": place["id"], "menu_item_id": second})
    assert changed.status_code == 200
    moved = api.put(
        plan_url(meal="dinner"), json={"place_id": other["id"], "menu_item_id": other["items"][0]}
    )
    assert moved.status_code == 200
    mine = api.get("/me/meal-intentions").json()
    assert [(m["meal_time"], m["menu_item_id"]) for m in mine] == [
        ("lunch", second),
        ("dinner", other["items"][0]),
    ]

    assert api.delete(plan_url()).status_code == 204
    assert api.delete(plan_url()).status_code == 404
    assert [m["meal_time"] for m in api.get("/me/meal-intentions").json()] == ["dinner"]


def test_invalid_plans_are_rejected(api: Api, make_user: UserFactory) -> None:
    as_admin(api, make_user)
    place = canteen(api, items=1)
    other = canteen(api, items=1)
    draft = make_place(api, f"Draft Canteen {uuid.uuid4().hex[:6]}", [30], publish=False)
    as_student(api, make_user)
    body = {"place_id": place["id"], "menu_item_id": place["items"][0]}

    assert api.put(plan_url(TODAY - timedelta(days=1)), json=body).status_code == 422
    assert api.put(plan_url(TODAY + timedelta(days=8)), json=body).status_code == 422
    assert api.put(plan_url(meal="brunch"), json=body).status_code == 422
    assert api.put(plan_url(), json={**body, "extra": 1}).status_code == 422
    wrong_item = {"place_id": place["id"], "menu_item_id": other["items"][0]}
    assert api.put(plan_url(), json=wrong_item).status_code == 404
    hidden = {"place_id": draft["id"], "menu_item_id": str(uuid.uuid4())}
    assert api.put(plan_url(), json=hidden).status_code == 404
    assert api.put(plan_url(), json=body, csrf=False).status_code == 403
    assert api.put(plan_url(TODAY), json=body).status_code == 200


def test_synthetic_accounts_cannot_plan_at_real_canteens(api: Api, make_user: UserFactory) -> None:
    as_admin(api, make_user)
    place = canteen(api, items=1)
    as_student(api, make_user, synthetic=True)
    ids = [p["id"] for p in api.get("/meal-plans/options").json()["places"]]
    assert place["id"] not in ids
    body = {"place_id": place["id"], "menu_item_id": place["items"][0]}
    assert api.put(plan_url(), json=body).status_code == 403


def test_one_plan_per_student_and_meal_in_the_database(
    api: Api, make_user: UserFactory, db: Session
) -> None:
    as_admin(api, make_user)
    place = canteen(api, items=1)
    student = as_student(api, make_user)
    row = {
        "user_id": student.id,
        "place_id": uuid.UUID(place["id"]),
        "menu_item_id": uuid.UUID(place["items"][0]),
        "service_date": TOMORROW,
        "meal_time": MealTime.LUNCH,
    }
    db.add(MealIntention(**row))
    db.commit()
    db.add(MealIntention(**row))
    with pytest.raises(IntegrityError):
        db.commit()
    db.rollback()


def test_forecast_and_day_sheet_count_student_plans(
    api: Api, make_user: UserFactory, db: Session
) -> None:
    admin = as_admin(api, make_user)
    place = canteen(api, items=2)
    add_history(db, place, days=10)
    item = place["items"][0]
    for _ in range(2):
        as_student(api, make_user)
        body = {"place_id": place["id"], "menu_item_id": item}
        assert api.put(plan_url(), json=body).status_code == 200

    api.client.cookies.clear()
    api.login(admin.email)
    forecast = api.get(
        f"/admin/canteen-demand/places/{place['id']}/forecast",
        params={"target_date": TOMORROW.isoformat()},
    )
    assert forecast.status_code == 200, forecast.text
    data = forecast.json()
    rows = {(i["menu_item_id"], i["meal_time"]): i for i in data["items"]}
    planned, other = rows[(item, "lunch")], rows[(place["items"][1], "lunch")]
    assert planned["student_plans"] == 2 and planned["pre_orders"] == 2
    # Nobody planned the other item although students planned that meal: 0, not "unknown".
    assert other["student_plans"] == 0 and other["pre_orders"] == 0
    assert data["totals"]["student_plans"] == 2

    sheet = api.get(f"/admin/canteen-demand/places/{place['id']}/days/{TOMORROW.isoformat()}")
    counts = {(r["menu_item_id"], r["meal_time"]): r["student_plans"] for r in sheet.json()["rows"]}
    assert counts[(item, "lunch")] == 2

    # Removing a plan changes the data fingerprint, so the cached model is not reused stale.
    first = (
        db.execute(select(MealIntention).where(MealIntention.menu_item_id == uuid.UUID(item)))
        .scalars()
        .first()
    )
    assert first is not None
    db.delete(first)
    db.commit()
    again = api.get(
        f"/admin/canteen-demand/places/{place['id']}/forecast",
        params={"target_date": TOMORROW.isoformat()},
    ).json()
    assert again["totals"]["student_plans"] == 1
