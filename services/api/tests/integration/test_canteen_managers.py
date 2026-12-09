"""Canteen managers and their dashboard (Feature 02) against real PostgreSQL."""

from __future__ import annotations

import uuid
from datetime import timedelta
from typing import Any

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from mealmind_api.db.enums import DataSource, MealTime, UserRole
from mealmind_api.modules.audit.models import AuditLog
from mealmind_api.modules.canteen_demand import service
from mealmind_api.modules.canteen_demand.models import CanteenSalesRecord
from mealmind_api.modules.catalog.models import PlaceRatingSummary
from mealmind_api.modules.identity.models import User

from .conftest import Api, UserFactory
from .test_canteen_demand import canteen

pytestmark = pytest.mark.db
TODAY = service.today_dhaka()
BASE = "/admin/canteen-demand/places"


def login(api: Api, user: User) -> None:
    api.client.cookies.clear()
    api.login(user.email)


def setup(api: Api, make_user: UserFactory) -> tuple[User, User, dict[str, Any], dict[str, Any]]:
    """An admin, a manager of canteen ``mine`` and another canteen ``other``."""
    admin = make_user(UserRole.ADMIN)
    manager = make_user(UserRole.STUDENT)
    login(api, admin)
    mine, other = canteen(api, items=2), canteen(api, items=1)
    response = api.post(f"{BASE}/{mine['id']}/managers", json={"email": manager.email})
    assert response.status_code == 200, response.text
    assert [m["email"] for m in response.json()] == [manager.email]
    return admin, manager, mine, other


def test_admin_assigns_and_removes_a_manager(api: Api, make_user: UserFactory, db: Session) -> None:
    admin, manager, mine, _ = setup(api, make_user)
    db.refresh(manager)
    assert manager.role == UserRole.CANTEEN_MANAGER
    # Assigning again is idempotent.
    again = api.post(f"{BASE}/{mine['id']}/managers", json={"email": manager.email.upper()})
    assert again.status_code == 200 and len(again.json()) == 1
    actions = db.execute(
        select(AuditLog.action).where(AuditLog.actor_user_id == admin.id)
    ).scalars()
    assert "canteen_demand.manager_assigned" in list(actions)

    assert api.delete(f"{BASE}/{mine['id']}/managers/{manager.id}").status_code == 204
    db.expire_all()
    role = db.execute(select(User.role).where(User.id == manager.id)).scalar_one()
    assert role == UserRole.STUDENT
    assert api.get(f"{BASE}/{mine['id']}/managers").json() == []
    assert api.delete(f"{BASE}/{mine['id']}/managers/{manager.id}").status_code == 404


def test_assignment_rules(api: Api, make_user: UserFactory) -> None:
    admin = make_user(UserRole.ADMIN)
    moderator = make_user(UserRole.MODERATOR)
    synthetic = make_user(UserRole.STUDENT, synthetic=True)
    login(api, admin)
    place = canteen(api, items=1)
    url = f"{BASE}/{place['id']}/managers"
    assert api.post(url, json={"email": "nobody@example.com"}).status_code == 404
    assert api.post(url, json={"email": moderator.email}).status_code == 409
    assert api.post(url, json={"email": synthetic.email}).status_code == 403
    assert api.post(url, json={"email": moderator.email}, csrf=False).status_code == 403
    assert api.post(f"{BASE}/{uuid.uuid4()}/managers", json={"email": "x@y.z"}).status_code == 404


def test_manager_sees_only_their_canteen(api: Api, make_user: UserFactory) -> None:
    _, manager, mine, other = setup(api, make_user)
    login(api, manager)  # the role change ended old sessions; sign in again
    ids = [p["id"] for p in api.get(BASE).json()]
    assert ids == [mine["id"]]

    day = TODAY.isoformat()
    assert api.get(f"{BASE}/{mine['id']}/days/{day}").status_code == 200
    assert api.get(f"{BASE}/{mine['id']}/dashboard").status_code == 200
    for path in (f"days/{day}", "forecast", "dashboard"):
        assert api.get(f"{BASE}/{other['id']}/{path}").status_code == 404
    entry = {
        "menu_item_id": other["items"][0],
        "meal_time": "lunch",
        "prepared_qty": 5,
        "sold_qty": 4,
    }
    response = api.put(f"{BASE}/{other['id']}/days/{day}", json={"entries": [entry]})
    assert response.status_code == 404

    # A manager can record their own canteen's day ...
    own = {"menu_item_id": mine["items"][0], "meal_time": "lunch", "prepared_qty": 9, "sold_qty": 7}
    saved = api.put(f"{BASE}/{mine['id']}/days/{day}", json={"entries": [own]})
    assert saved.status_code == 200, saved.text
    # ... but not assign managers or open other staff areas.
    assert api.get(f"{BASE}/{mine['id']}/managers").status_code == 403
    assert api.get("/admin/places").status_code == 403
    assert api.get("/admin/users").status_code == 403


def add_day(
    db: Session, place: dict[str, Any], day: Any, rows: list[tuple[int, int, int, int | None]]
) -> None:
    for item, (price, prepared, sold, leftover) in zip(place["items"], rows, strict=True):
        db.add(
            CanteenSalesRecord(
                place_id=uuid.UUID(place["id"]),
                menu_item_id=uuid.UUID(item),
                service_date=day,
                meal_time=MealTime.LUNCH,
                price_bdt=price,
                prepared_qty=prepared,
                sold_qty=sold,
                leftover_qty=leftover,
                sold_out=sold == prepared,
                data_source=DataSource.FIELD_SURVEY,
            )
        )
    db.commit()


def test_dashboard_numbers(api: Api, make_user: UserFactory, db: Session) -> None:
    _, manager, mine, _ = setup(api, make_user)
    yesterday = TODAY - timedelta(days=1)
    add_day(db, mine, yesterday, [(80, 60, 50, 10), (60, 30, 30, None)])
    add_day(db, mine, yesterday - timedelta(days=7), [(80, 40, 35, 5), (60, 20, 10, 10)])
    db.add(
        PlaceRatingSummary(
            place_id=uuid.UUID(mine["id"]), review_count=4, overall_sum=17, food_quality_sum=16
        )
    )
    db.commit()
    login(api, manager)

    data = api.get(f"{BASE}/{mine['id']}/dashboard").json()
    # No sales today: the latest recorded day is shown.
    assert data["day"] == yesterday.isoformat() and data["is_today"] is False
    assert data["meals_sold"] == 80 and data["meals_prepared"] == 90
    assert data["revenue_bdt"] == 50 * 80 + 30 * 60
    assert data["leftover"] == 10 and data["leftover_unrecorded"] == 1
    assert data["sold_same_day_last_week"] == 45
    assert data["rating_average"] == 4.2 and data["rating_count"] == 4
    assert [i["sold"] for i in data["items"]] == [50, 30]
    assert data["items"][1]["sold_out"] is True and data["items"][1]["leftover"] is None

    empty = api.get(f"{BASE}/{mine['id']}/dashboard", params={"day": TODAY.isoformat()}).json()
    assert empty["has_records"] is False and empty["meals_sold"] == 0
    future = (TODAY + timedelta(days=1)).isoformat()
    assert api.get(f"{BASE}/{mine['id']}/dashboard", params={"day": future}).status_code == 404


def test_leaving_the_manager_role_ends_all_assignments(
    api: Api, make_user: UserFactory, db: Session
) -> None:
    _, manager, mine, _ = setup(api, make_user)
    demote = api.patch(f"/admin/users/{manager.id}", json={"role": "student", "reason": "left job"})
    assert demote.status_code == 200, demote.text
    assert api.get(f"{BASE}/{mine['id']}/managers").json() == []
    # Promoting again through the generic endpoint restores no old canteen.
    promote = api.patch(
        f"/admin/users/{manager.id}", json={"role": "canteen_manager", "reason": "back again"}
    )
    assert promote.status_code == 200
    login(api, manager)
    assert api.get(BASE).json() == []
