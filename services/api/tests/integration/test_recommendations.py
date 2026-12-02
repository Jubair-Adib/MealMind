"""Recommendation API against real PostgreSQL."""

from __future__ import annotations

import uuid
from collections.abc import Callable, Iterator
from datetime import UTC, datetime
from typing import Any

import pytest
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from mealmind_api.db.enums import DuVerificationStatus, UserRole
from mealmind_api.modules.engagement.models import Review
from mealmind_api.modules.engagement.service import recalculate_summary
from mealmind_api.modules.recommendations import service as rec
from mealmind_api.modules.recommendations.models import (
    RecommendationInteraction,
    RecommendationRun,
)

from .conftest import Api, UserFactory

pytestmark = pytest.mark.db
NOW = datetime.now(UTC).replace(microsecond=0)
TSC = (23.731810, 90.396173)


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


@pytest.fixture
def t() -> str:
    return uuid.uuid4().hex[:6]


def make_place(
    admin: Api,
    name: str,
    prices: list[int],
    *,
    offset_m: float | None = 100.0,
    publish: bool = True,
) -> dict[str, Any]:
    body: dict[str, Any] = {"name": name, "category_slug": "canteen", "data_source": "field_survey"}
    if offset_m is not None:
        body |= {
            "latitude": round(TSC[0] + offset_m / 111_320, 6),
            "longitude": TSC[1],
            "location_method": "gps_phone",
        }
    place = admin.post("/admin/places", json=body)
    assert place.status_code == 201, place.text
    data: dict[str, Any] = place.json()
    for i, price in enumerate(prices):
        item = admin.post(
            f"/admin/places/{data['id']}/menu-items",
            json={
                "name": f"Item {i}",
                "data_source": "field_survey",
                "price": {"price_bdt": price, "observed_at": NOW.isoformat(), "verified": True},
            },
        )
        assert item.status_code == 201, item.text
    if publish:
        assert admin.post(f"/admin/places/{data['id']}/publish").status_code == 200
    return data


def add_reviews(
    db: Session,
    make_user: UserFactory,
    place_id: str,
    ratings: list[int],
    hygiene: int | None = None,
) -> list[Review]:
    reviews = []
    for r in ratings:
        user = make_user()
        review = Review(
            place_id=uuid.UUID(place_id),
            author_id=user.id,
            rating_overall=r,
            rating_food_quality=r,
            rating_hygiene=hygiene,
            author_du_status=DuVerificationStatus.UNVERIFIED,
        )
        db.add(review)
        reviews.append(review)
    db.flush()
    recalculate_summary(db, uuid.UUID(place_id))
    db.commit()
    return reviews


def names(body: dict[str, Any]) -> list[str]:
    return [i["place"]["name"] for i in body["items"]]


def ranked(api: Api, t: str, **params: Any) -> dict[str, Any]:
    response = api.get("/recommendations", params={"near_area": "tsc", "limit": 20, **params})
    assert response.status_code == 200, response.text
    body: dict[str, Any] = response.json()
    body["items"] = [i for i in body["items"] if t in i["place"]["name"]]
    return body


def test_anonymous_ranking_breakdown_and_hard_filters(
    admin: Api, api: Api, db: Session, make_user: UserFactory, t: str
) -> None:
    good = make_place(admin, f"Good {t}", [40, 60])
    make_place(admin, f"Pricey {t}", [150, 200])  # no item within Tk 80
    make_place(admin, f"Draft {t}", [30], publish=False)
    make_place(admin, f"Unpriced {t}", [])
    add_reviews(db, make_user, good["id"], [5, 4, 5, 4, 5])
    body = ranked(api, t)
    assert names(body) == [f"Good {t}"]
    assert body["excluded"]["over_budget"] >= 1 and body["excluded"]["no_known_price"] >= 1
    item = body["items"][0]
    assert body["run_id"] is None  # anonymous: nothing stored
    assert sum(c["contribution"] for c in item["components"]) == pytest.approx(
        item["score"], abs=1e-3
    )
    assert {c["key"] for c in item["components"]} == {
        "price",
        "distance",
        "quality",
        "hygiene",
        "environment",
        "rating",
    }
    assert item["explanation"]["distance_basis"] == "straight_line_estimate"
    assert "environment" in item["explanation"]["missing"]
    assert body["context"]["weights_source"] == "cohort_default"
    assert body["context"]["origin"]["source"] == "area"
    # Including unknown prices is explicit and labelled.
    with_unknown = ranked(api, t, include_unknown_prices=True)
    unpriced = next(i for i in with_unknown["items"] if i["place"]["name"] == f"Unpriced {t}")
    price = next(c for c in unpriced["components"] if c["key"] == "price")
    assert price["status"] == "estimated" and "prices" in unpriced["explanation"]["missing"]


def test_budget_boundary_and_strict_walk_limit(admin: Api, api: Api, t: str) -> None:
    make_place(admin, f"Edge {t}", [80])
    make_place(admin, f"Far {t}", [30], offset_m=2500)
    assert f"Edge {t}" in names(ranked(api, t, budget_bdt=80))
    assert f"Edge {t}" not in names(ranked(api, t, budget_bdt=79))
    assert f"Far {t}" in names(ranked(api, t))  # soft: far places rank lower, not removed
    limited = ranked(api, t, max_walk_minutes=10)
    assert f"Far {t}" not in names(limited) and limited["excluded"]["too_far"] >= 1


def test_modes_and_location_requirement(
    admin: Api, api: Api, db: Session, make_user: UserFactory, t: str
) -> None:
    near = make_place(admin, f"Near {t}", [70, 80], offset_m=50)
    cheap = make_place(admin, f"Cheap {t}", [15, 20], offset_m=900)
    for p in (near, cheap):
        add_reviews(db, make_user, p["id"], [4, 4, 4])
    assert names(ranked(api, t, mode="closest_acceptable"))[0] == f"Near {t}"
    assert names(ranked(api, t, mode="cheapest_acceptable"))[0] == f"Cheap {t}"
    response = api.get("/recommendations", params={"mode": "closest_acceptable"})
    assert response.status_code == 422 and response.json()["error"]["code"] == "location_required"
    modes = api.get("/recommendation-modes")
    assert len(modes.json()) == 6 and "max-age" in modes.headers["Cache-Control"]
    assert api.get("/recommendations", params={"mode": "astrology"}).status_code == 422


def test_cold_start_and_low_evidence(
    admin: Api, api: Api, db: Session, make_user: UserFactory, t: str
) -> None:
    established = make_place(admin, f"Established {t}", [40])
    add_reviews(db, make_user, established["id"], [3] * 10)  # sets a realistic typical value
    make_place(admin, f"Brand new {t}", [40])
    one_review = make_place(admin, f"One review {t}", [40])
    add_reviews(db, make_user, one_review["id"], [5])
    body = ranked(api, t)
    new = next(i for i in body["items"] if i["place"]["name"] == f"Brand new {t}")
    quality = next(c for c in new["components"] if c["key"] == "quality")
    assert quality["status"] == "estimated" and quality["value"] > 0.3  # typical, not zero
    assert new["confidence_label"] == "low"
    one = next(i for i in body["items"] if i["place"]["name"] == f"One review {t}")
    rating = next(c for c in one["components"] if c["key"] == "rating")
    assert rating["details"]["shrunk_mean"] < 4.5  # a single 5-star review is pulled toward typical


def test_moderation_changes_scores_immediately(
    admin: Api, api: Api, db: Session, make_user: UserFactory, new_api: Callable[[], Api], t: str
) -> None:
    place = make_place(admin, f"Moderated {t}", [40])
    reviews = add_reviews(db, make_user, place["id"], [1, 1, 1, 1])

    def rating_value() -> float:
        item = ranked(api, t)["items"][0]
        return float(
            next(c["details"]["shrunk_mean"] for c in item["components"] if c["key"] == "rating")
        )

    before = rating_value()
    moderator = new_api()
    moderator.login(make_user(UserRole.MODERATOR).email)
    for review in reviews:
        hidden = moderator.post(
            f"/moderation/reviews/{review.id}/hide", json={"reason": "Spam wave."}
        )
        assert hidden.status_code == 200
    assert rating_value() > before  # cache invalidated by the aggregate change


def test_preferences_defaults_update_and_validation(
    api: Api, make_user: UserFactory, admin: Api, t: str
) -> None:
    api.login(make_user().email)
    defaults = api.get("/me/preferences").json()
    assert defaults["weights_source"] == "cohort_default" and defaults["saved"] is False
    assert defaults["max_budget_bdt"] == 80
    bad = api.put(
        "/me/preferences",
        json={
            "importance": dict.fromkeys(
                ("price", "distance", "quality", "hygiene", "environment", "rating"), 0
            )
        },
    )
    assert bad.status_code == 422
    assert api.put("/me/preferences", json={"importance": {"price": 9}}).status_code == 422
    saved = api.put(
        "/me/preferences",
        json={
            "importance": {
                "price": 5,
                "distance": 0,
                "quality": 1,
                "hygiene": 1,
                "environment": 0,
                "rating": 0,
            },
            "max_budget_bdt": 60,
            "budget_flexibility_pct": 10,
            "default_area_slug": "tsc",
        },
    ).json()
    assert saved["weights_source"] == "custom" and sum(saved["weights"].values()) == pytest.approx(
        1
    )
    assert saved["weights"]["price"] == pytest.approx(5 / 7, abs=0.002)
    assert saved["default_area_slug"] == "tsc"
    make_place(admin, f"Pref {t}", [50])
    body = api.get("/recommendations", params={"limit": 20}).json()
    assert body["context"]["budget_bdt"] == 60 and body["context"]["origin"]["source"] == "area"
    assert body["context"]["weights_source"] == "custom"
    reset = api.put("/me/preferences", json={"reset_weights": True}).json()
    assert reset["weights_source"] == "cohort_default"
    assert api.put("/me/preferences", json={"default_area_slug": "no-such-area"}).status_code == 422
    assert api.client.put("/api/v1/me/preferences", json={"reset_weights": True}).status_code == 403


def test_runs_and_feedback_need_consent(
    api: Api, make_user: UserFactory, admin: Api, db: Session, t: str, new_api: Callable[[], Api]
) -> None:
    make_place(admin, f"Logged {t}", [40])
    api.login(make_user().email)
    body = api.get("/recommendations", params={"near_area": "tsc"}).json()
    assert body["run_id"] is None
    consent = api.put("/me/recommendation-consent", json={"granted": True}).json()
    assert consent["granted"] is True
    body = api.get("/recommendations", params={"near_area": "tsc", "limit": 20}).json()
    run_id = body["run_id"]
    assert run_id is not None
    run = db.get(RecommendationRun, uuid.UUID(run_id))
    assert run is not None and run.origin_kind == "area" and run.campus_area_id is not None
    assert "latitude" not in str(run.filters)  # precise coordinates are never stored
    slug = next(i["place"]["slug"] for i in body["items"] if t in i["place"]["name"])
    stored = api.get(f"/recommendations/runs/{run_id}/places/{slug}/explanation").json()
    assert stored["explanation"]["summary"] and stored["components"]
    fb = api.post(
        f"/recommendations/runs/{run_id}/feedback",
        json={"place_slug": slug, "interaction": "too_expensive"},
    )
    assert fb.status_code == 201
    assert db.execute(select(func.count()).select_from(RecommendationInteraction)).scalar_one() >= 1
    # Someone else's run is invisible.
    other = new_api()
    other.login(make_user().email)
    assert other.get(f"/recommendations/runs/{run_id}").status_code == 404
    # Revoking consent stops storage and feedback.
    api.put("/me/recommendation-consent", json={"granted": False})
    assert api.get("/recommendations", params={"near_area": "tsc"}).json()["run_id"] is None
    blocked = api.post(
        f"/recommendations/runs/{run_id}/feedback",
        json={"place_slug": slug, "interaction": "helpful"},
    )
    assert blocked.status_code == 409 and blocked.json()["error"]["code"] == "consent_required"


def test_place_score_explains_ineligibility(admin: Api, api: Api, t: str) -> None:
    pricey = make_place(admin, f"Dear {t}", [300])
    response = api.get(f"/recommendations/places/{pricey['slug']}", params={"near_area": "tsc"})
    body = response.json()
    assert response.status_code == 200 and body["eligible"] is False
    assert body["excluded_reason"] == "over_budget" and body["rank"] is None
    assert body["item"]["components"]
    ok = api.get(f"/recommendations/places/{pricey['slug']}", params={"budget_bdt": 400}).json()
    assert ok["eligible"] is True and ok["rank"] >= 1
    assert api.get("/recommendations/places/no-such-place").status_code == 404


def test_institution_isolation(admin: Api, api: Api, db: Session, t: str) -> None:
    place = make_place(admin, f"Elsewhere {t}", [40])
    db.execute(
        text(
            "INSERT INTO institutions (slug, name, short_name, country_code, timezone, "
            "verification_policy) VALUES ('other-u', 'Other University', 'OU', 'BD', "
            "'Asia/Dhaka', 'admin_document_review')"
        )
    )
    other = db.execute(text("SELECT id FROM institutions WHERE slug = 'other-u'")).scalar_one()
    db.execute(
        text("UPDATE food_places SET campus_area_id = NULL, institution_id = :i WHERE id = :p"),
        {"i": other, "p": place["id"]},
    )
    db.commit()
    assert f"Elsewhere {t}" not in names(ranked(api, t))
    assert api.get(f"/recommendations/places/{place['slug']}").status_code == 404


def test_vegetarian_preference_is_a_hard_filter(admin: Api, api: Api, t: str) -> None:
    place = make_place(admin, f"Veg {t}", [])
    item = admin.post(
        f"/admin/places/{place['id']}/menu-items",
        json={
            "name": "Sobji",
            "data_source": "field_survey",
            "is_vegetarian": True,
            "dietary_info_source": "field_survey",
            "price": {"price_bdt": 40, "observed_at": NOW.isoformat(), "verified": True},
        },
    )
    assert item.status_code == 201, item.text
    make_place(admin, f"Meat {t}", [40])
    veg = names(ranked(api, t, vegetarian_only=True))
    assert f"Veg {t}" in veg and f"Meat {t}" not in veg
