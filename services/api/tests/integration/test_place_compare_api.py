"""Side-by-side place comparison (Feature 05) against real PostgreSQL."""

from __future__ import annotations

import uuid
from collections.abc import Callable, Iterator
from typing import Any

import pytest
from sqlalchemy.orm import Session

from mealmind_api.db.enums import UserRole
from mealmind_api.modules.recommendations import service as rec

from .conftest import Api, UserFactory
from .test_recommendations import add_reviews, make_place

pytestmark = pytest.mark.db


@pytest.fixture(autouse=True)
def fresh_cache() -> Iterator[None]:
    rec.clear_cache()
    yield
    rec.clear_cache()


@pytest.fixture
def admin(new_api: Callable[[], Api], make_user: UserFactory) -> Api:
    client = new_api()
    client.login(make_user(UserRole.ADMIN).email)
    return client


def compare(api: Api, *slugs: str, **params: Any) -> Any:
    query = {"places": list(slugs), "near_area": "tsc", "budget_bdt": 100, **params}
    return api.get(
        "/recommendations/compare", params={k: v for k, v in query.items() if v is not None}
    )


def test_compare_two_or_three_places(
    admin: Api, api: Api, db: Session, make_user: UserFactory
) -> None:
    t = uuid.uuid4().hex[:6]
    near = make_place(admin, f"Near {t}", [65], offset_m=150)
    far = make_place(admin, f"Far {t}", [85], offset_m=600)
    pricey = make_place(admin, f"Pricey {t}", [150], offset_m=300)
    add_reviews(db, make_user, near["id"], [3, 4, 4], hygiene=3)
    add_reviews(db, make_user, far["id"], [5, 5, 5, 5, 4, 5], hygiene=5)

    response = compare(api, near["slug"], far["slug"], pricey["slug"])
    assert response.status_code == 200, response.text
    assert response.headers["cache-control"] == "private, no-store"
    body = response.json()
    assert [p["item"]["place"]["slug"] for p in body["places"]] == [
        near["slug"],
        far["slug"],
        pricey["slug"],
    ]
    n, f, p = body["places"]
    assert n["eligible"] and f["eligible"] and n["rank"] and f["rank"]
    assert (p["eligible"], p["excluded_reason"], p["rank"]) == (False, "over_budget", None)
    assert (
        n["item"]["place"]["distance"]["estimated_walk_minutes"]
        < (f["item"]["place"]["distance"]["estimated_walk_minutes"])
    )
    best = body["best"]
    assert best["price"] == [near["slug"]]
    assert best["walk"] == [near["slug"]]
    assert best["quality"] == [far["slug"]] and best["hygiene"] == [far["slug"]]
    assert best["reviews"] == [far["slug"]]
    assert "environment" not in best  # nobody has environment ratings: no winner
    assert best["match"] in ([near["slug"]], [far["slug"]])  # the over-budget place never wins
    assert body["context"]["budget_bdt"] == 100
    assert body["context"]["distance_method"] == "straight_line_estimate"

    # Without a starting point there is no walking row.
    no_origin = compare(api, near["slug"], far["slug"], near_area=None, use_saved_area=False)
    assert no_origin.status_code == 200, no_origin.text
    assert "walk" not in no_origin.json()["best"]
    assert no_origin.json()["places"][0]["item"]["place"]["distance"] is None


def test_compare_validation(admin: Api, api: Api) -> None:
    t = uuid.uuid4().hex[:6]
    one = make_place(admin, f"One {t}", [50])
    two = make_place(admin, f"Two {t}", [50])
    hidden = make_place(admin, f"Hidden {t}", [50], publish=False)
    assert compare(api, one["slug"]).status_code == 422
    assert compare(api, one["slug"], one["slug"]).status_code == 422
    four = [one["slug"], two["slug"], hidden["slug"], "x"]
    assert compare(api, *four).status_code == 422
    assert compare(api, one["slug"], hidden["slug"]).status_code == 404
    assert compare(api, one["slug"], "no-such-place").status_code == 404
