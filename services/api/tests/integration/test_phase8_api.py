"""Phase 8 API additions: public price history and saved places (favourites)."""

from __future__ import annotations

import uuid
from collections.abc import Callable
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from mealmind_api.db.enums import UserRole
from mealmind_api.modules.engagement.models import UserFavorite

from .conftest import Api, UserFactory
from .test_recommendations import make_place

pytestmark = pytest.mark.db


@pytest.fixture
def admin(new_api: Callable[[], Api], make_user: UserFactory) -> Api:
    client = new_api()
    client.login(make_user(UserRole.ADMIN).email)
    return client


def test_public_price_history_is_dated_and_scoped(admin: Api, api: Api) -> None:
    t = uuid.uuid4().hex[:6]
    place = make_place(admin, f"History {t}", [40])
    menu = api.get(f"/places/{place['slug']}/menu").json()["items"]
    item_id = menu[0]["id"]
    earlier = (datetime.now(UTC) - timedelta(days=30)).replace(microsecond=0)
    r = admin.post(
        f"/admin/menu-items/{item_id}/prices",
        json={
            "price_bdt": 35,
            "observed_at": earlier.isoformat(),
            "verified": True,
            "data_source": "field_survey",
            "note": "internal note",
        },
    )
    assert r.status_code in (200, 201), r.text
    history = api.get(f"/places/{place['slug']}/menu/{item_id}/prices")
    assert history.status_code == 200
    body = history.json()
    assert [p["price_bdt"] for p in body["prices"]] == [40, 35]  # newest first
    assert body["prices"][0]["is_current"] is True
    assert "note" not in body["prices"][0] and "recorded_by" not in history.text
    assert "internal note" not in history.text
    # Unknown item, wrong place and unpublished places are 404.
    assert api.get(f"/places/{place['slug']}/menu/{uuid.uuid4()}/prices").status_code == 404
    draft = make_place(admin, f"Draft {t}", [30], publish=False)
    other = make_place(admin, f"Other {t}", [20])
    draft_item = admin.get(f"/admin/places/{draft['id']}/menu-items").json()
    draft_id = (draft_item["items"] if isinstance(draft_item, dict) else draft_item)[0]["id"]
    assert api.get(f"/places/{draft['slug']}/menu/{draft_id}/prices").status_code == 404
    assert api.get(f"/places/{other['slug']}/menu/{item_id}/prices").status_code == 404


def test_saved_places_flow(
    admin: Api, new_api: Callable[[], Api], make_user: UserFactory, db: Session, api: Api
) -> None:
    t = uuid.uuid4().hex[:6]
    place = make_place(admin, f"Saved {t}", [50])
    assert api.get("/me/favorites").status_code == 401
    student = new_api()
    user = make_user()
    student.login(user.email)
    assert student.put(f"/me/favorites/{place['slug']}", csrf=False).status_code == 403
    for _ in range(2):  # idempotent
        assert student.put(f"/me/favorites/{place['slug']}").status_code == 204
    listed = student.get("/me/favorites")
    assert listed.status_code == 200
    assert listed.headers["cache-control"] == "private, no-store"
    assert [p["slug"] for p in listed.json()] == [place["slug"]]
    row = db.execute(select(UserFavorite).where(UserFavorite.user_id == user.id)).scalar_one()
    assert row.is_synthetic is False and row.synthetic_dataset is None
    assert student.put("/me/favorites/no-such-place").status_code == 404
    # Archived places drop out of the list but the saved row is not shown to anyone else.
    assert admin.post(f"/admin/places/{place['id']}/archive").status_code == 200
    assert student.get("/me/favorites").json() == []
    assert student.delete(f"/me/favorites/{place['slug']}").status_code == 204
    assert student.delete(f"/me/favorites/{place['slug']}").status_code == 404


def test_favourites_are_private_to_their_owner(
    admin: Api, new_api: Callable[[], Api], make_user: UserFactory
) -> None:
    place = make_place(admin, f"Private {uuid.uuid4().hex[:6]}", [25])
    a, b = new_api(), new_api()
    a.login(make_user().email)
    b.login(make_user().email)
    assert a.put(f"/me/favorites/{place['slug']}").status_code == 204
    assert b.get("/me/favorites").json() == []
    assert b.delete(f"/me/favorites/{place['slug']}").status_code == 404
