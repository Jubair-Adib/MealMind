"""Nearby discovery (PostGIS) and walking routes against real PostgreSQL."""

from __future__ import annotations

import logging
import math
import uuid
from collections.abc import Callable, Iterator
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.orm import Session

from mealmind_api.core.config import Settings
from mealmind_api.db.enums import DataSource, UserRole
from mealmind_api.db.session import get_db
from mealmind_api.main import create_app
from mealmind_api.modules.catalog.models import CampusArea
from mealmind_api.modules.routing.providers import LatLon, RoutedPath, RoutingError

from .conftest import Api, UserFactory

pytestmark = pytest.mark.db

ORIGIN = (23.7300, 90.3950)
OFFSETS = {  # name -> latitude (same longitude as the origin)
    "Near": 23.7310,  # ~111 m north
    "Mid": 23.7345,  # ~498 m
    "Far": 23.7390,  # ~996 m
    "Tie B": 23.7320,  # same point as Tie A (tie broken by name)
    "Tie A": 23.7320,
}


@pytest.fixture
def admin(new_api: Callable[[], Api], make_user: UserFactory) -> Api:
    client = new_api()
    client.login(make_user(UserRole.ADMIN).email)
    return client


@pytest.fixture
def t() -> str:
    return "n" + uuid.uuid4().hex[:8]


def make_place(
    admin: Api, name: str, lat: float | None, *, publish: bool = True, **extra: Any
) -> dict[str, Any]:
    body: dict[str, Any] = {
        "name": name,
        "category_slug": "canteen",
        "data_source": "field_survey",
        **extra,
    }
    if lat is not None:
        body |= {
            "latitude": lat,
            "longitude": ORIGIN[1],
            "location_method": "gps_phone",
            "location_accuracy_m": 5,
        }
    created = admin.post("/admin/places", json=body)
    assert created.status_code == 201, created.text
    place: dict[str, Any] = created.json()
    if publish:
        assert admin.post(f"/admin/places/{place['id']}/publish").status_code == 200
    return place


@pytest.fixture
def places(admin: Api, t: str) -> dict[str, dict[str, Any]]:
    made = {name: make_place(admin, f"{name} {t}", lat) for name, lat in OFFSETS.items()}
    made["NoCoords"] = make_place(admin, f"NoCoords {t}", None)
    made["Draft"] = make_place(admin, f"Draft {t}", 23.7301, publish=False)
    archived = make_place(admin, f"Archived {t}", 23.7302)
    admin.post(f"/admin/places/{archived['id']}/archive")
    # Prices for filter combination tests.
    for name, price in (("Near", 120), ("Mid", 60), ("Far", 40)):
        admin.post(
            f"/admin/places/{made[name]['id']}/menu-items",
            json={
                "name": "Meal",
                "data_source": "field_survey",
                "price": {"price_bdt": price, "observed_at": "2026-11-20T12:00:00+06:00"},
            },
        )
    return made


def nearby(api: Api, t: str, **params: Any) -> Any:
    response = api.get(
        "/places", params={"q": t, "near_lat": ORIGIN[0], "near_lon": ORIGIN[1], **params}
    )
    assert response.status_code == 200, response.text
    return response.json()


def names(body: Any) -> list[str]:
    return [i["name"].rsplit(" ", 1)[0] for i in body["items"]]


def postgis_distance(db: Session, place_id: str) -> float:
    return float(
        db.execute(
            text(
                "SELECT ST_Distance(location, "
                "ST_SetSRID(ST_MakePoint(:lon, :lat), 4326)::geography) "
                "FROM food_places WHERE id = :id"
            ),
            {"lat": ORIGIN[0], "lon": ORIGIN[1], "id": place_id},
        ).scalar_one()
    )


# ---- nearby discovery --------------------------------------------------------------------


def test_nearest_first_with_deterministic_ties_and_distances(
    api: Api, places: Any, t: str, db: Session
) -> None:
    body = nearby(api, t, sort="nearest", radius_m=2000)
    assert names(body) == ["Near", "Tie A", "Tie B", "Mid", "Far"]
    near = body["items"][0]
    exact = postgis_distance(db, places["Near"]["id"])
    assert near["distance"]["straight_line_m"] == round(exact)
    assert 105 < exact < 115  # 0.001 deg latitude ~= 111 m
    assert near["distance"]["estimated_walk_m"] == round(exact * 1.3)
    assert near["distance"]["estimated_walk_minutes"] == math.ceil(exact * 1.3 / 1.25 / 60)
    assert near["latitude"] == pytest.approx(23.731)
    location = body["location"]
    assert location["origin_source"] == "coordinates"
    assert location["places_without_location"] == 1  # NoCoords (drafts/archived not counted)
    assert location["estimation"]["method"] == "straight_line_estimate"
    assert location["estimation"]["walking_speed_mps"] == 1.25


def test_radius_boundary_is_inclusive_on_postgis_distance(
    api: Api, places: Any, t: str, db: Session
) -> None:
    exact = postgis_distance(db, places["Mid"]["id"])
    inside = nearby(api, t, radius_m=math.ceil(exact))
    outside = nearby(api, t, radius_m=math.floor(exact))
    assert "Mid" in names(inside) and "Mid" not in names(outside)
    assert "Far" not in names(inside)


def test_walk_minutes_filter_uses_documented_estimate(api: Api, places: Any, t: str) -> None:
    five = nearby(api, t, max_walk_minutes=5, sort="nearest")
    # 5 min * 60 * 1.25 m/s / 1.3 = 288 m straight line.
    assert five["location"]["effective_radius_m"] == 288
    assert names(five) == ["Near", "Tie A", "Tie B"]
    ten = nearby(api, t, max_walk_minutes=10, sort="nearest")
    assert names(ten) == ["Near", "Tie A", "Tie B", "Mid"]
    assert all(i["distance"]["estimated_walk_minutes"] <= 10 for i in ten["items"])


def test_existing_filters_combine_with_location(api: Api, places: Any, t: str) -> None:
    assert names(nearby(api, t, budget_bdt=60, sort="nearest", radius_m=2000)) == ["Mid", "Far"]
    assert names(nearby(api, t, budget_bdt=60, radius_m=600)) == ["Mid"]
    assert names(nearby(api, t, category="cafe")) == []
    price_sorted = nearby(api, t, sort="price_low", radius_m=2000)
    assert names(price_sorted)[:3] == ["Far", "Mid", "Near"]


def test_drafts_and_archived_never_appear_nearby(api: Api, places: Any, t: str) -> None:
    body = nearby(api, t, radius_m=5000)
    assert "Draft" not in names(body) and "Archived" not in names(body)


@pytest.mark.parametrize(
    ("params", "status", "code"),
    [
        ({"near_lat": 23.0, "near_lon": 90.39}, 422, "location_out_of_area"),
        ({"near_lat": 90.39, "near_lon": 23.73}, 422, None),  # swapped / impossible
        ({"near_lat": 23.73}, 422, "validation_error"),
        ({"sort": "nearest"}, 422, "validation_error"),
        ({"max_walk_minutes": 10}, 422, "validation_error"),
        ({"near_lat": 23.73, "near_lon": 90.395, "radius_m": 6000}, 422, "validation_error"),
        ({"near_lat": 23.73, "near_lon": 90.395, "radius_m": 10}, 422, "validation_error"),
        ({"near_area": "unsurveyed-test-area"}, 422, "area_without_coordinates"),
        ({"near_area": "no-such-area"}, 422, "validation_error"),
        ({"near_area": "tsc", "near_lat": 23.73, "near_lon": 90.395}, 422, "validation_error"),
    ],
)
def test_invalid_locations(
    api: Api, db: Session, params: dict[str, Any], status: int, code: str | None
) -> None:
    # Every DU reference area now has a cited point, so create one without coordinates.
    db.add(
        CampusArea(
            slug="unsurveyed-test-area",
            name="Unsurveyed test area",
            data_source=DataSource.ADMIN_ENTERED,
        )
    )
    db.commit()
    response = api.get("/places", params=params)
    assert response.status_code == status, response.text
    if code:
        assert response.json()["error"]["code"] == code


def test_area_origin(admin: Api, api: Api, places: Any, t: str) -> None:
    slug = f"area-{t}"
    created = admin.post(
        "/admin/areas",
        json={
            "slug": slug,
            "name": f"Area {t}",
            "kind": "landmark",
            "data_source": "field_survey",
            "latitude": ORIGIN[0],
            "longitude": ORIGIN[1],
            "location_method": "gps_phone",
        },
    )
    assert created.status_code == 201
    area = next(a for a in api.get("/areas").json() if a["slug"] == slug)
    assert area["has_coordinates"] and area["location_method"] == "gps_phone"
    body = api.get("/places", params={"q": t, "near_area": slug, "sort": "nearest"}).json()
    assert body["location"]["origin_source"] == "area"
    assert body["location"]["area"]["slug"] == slug
    assert names(body)[0] == "Near"


# ---- walking routes ----------------------------------------------------------------------


class CountingProvider:
    name = "fake-routes"
    attribution = "Fake provider for tests"

    def __init__(self) -> None:
        self.calls: list[tuple[LatLon, LatLon]] = []

    def walking_route(self, origin: LatLon, destination: LatLon) -> RoutedPath:
        self.calls.append((origin, destination))
        return RoutedPath(
            321.0, 260.0, ((origin.lon, origin.lat), (destination.lon, destination.lat))
        )


class FailingProvider:
    name = "failing"
    attribution = "x"

    def __init__(self, reason: str) -> None:
        self.reason = reason

    def walking_route(self, origin: LatLon, destination: LatLon) -> RoutedPath:
        raise RoutingError(self.reason)  # type: ignore[arg-type]


@pytest.fixture
def route_client(
    db: Session, auth_settings: Settings
) -> Iterator[Callable[..., tuple[TestClient, FastAPI]]]:
    clients: list[TestClient] = []

    def factory(provider: Any = None, **overrides: Any) -> tuple[TestClient, FastAPI]:
        app = create_app(auth_settings.model_copy(update=overrides))
        app.state.routing_provider = provider

        def _db() -> Iterator[Session]:
            yield db

        app.dependency_overrides[get_db] = _db
        client = TestClient(app)
        clients.append(client)
        return client, app

    yield factory
    for c in clients:
        c.close()


def route(client: TestClient, slug: str, **params: Any) -> Any:
    query = {"from_lat": ORIGIN[0], "from_lon": ORIGIN[1], **params}
    return client.get(f"/api/v1/places/{slug}/walking-route", params=query)


def test_routed_result_and_cache(route_client: Any, places: Any) -> None:
    provider = CountingProvider()
    client, _app = route_client(provider)
    slug = places["Mid"]["slug"]
    first = route(client, slug).json()
    assert first["method"] == "routed" and first["provider"] == "fake-routes"
    assert first["distance_m"] == 321 and first["duration_minutes"] == 5
    assert first["geometry"]["type"] == "LineString" and first["cached"] is False
    assert first["fallback_reason"] is None and first["attribution"]
    second = route(client, f"{slug}", from_lat=ORIGIN[0] + 0.00001).json()  # same after rounding
    assert second["cached"] is True and len(provider.calls) == 1
    origin, destination = provider.calls[0]
    assert (origin.lat, origin.lon) == ORIGIN  # only rounded coordinates leave the server
    assert destination.lat == pytest.approx(23.7345)


@pytest.mark.parametrize("reason", ["timeout", "provider_error", "no_route", "quota_exceeded"])
def test_provider_failures_fall_back_to_labelled_estimates(
    route_client: Any, places: Any, reason: str
) -> None:
    client, _ = route_client(FailingProvider(reason))
    body = route(client, places["Mid"]["slug"]).json()
    assert body["method"] == "straight_line_estimate" and body["fallback_reason"] == reason
    assert body["geometry"] is None and body["provider"] is None
    assert body["distance_m"] == round(body["straight_line_m"] * 1.3)
    assert "not a walking route" in body["note"].lower()
    assert body["assumptions"]["detour_factor"] == 1.3


def test_not_configured_and_status(route_client: Any, places: Any) -> None:
    client, _ = route_client(None)
    body = route(client, places["Near"]["slug"]).json()
    assert body["fallback_reason"] == "not_configured" and body["geometry"] is None
    status = client.get("/api/v1/routing/status").json()
    assert status["routing_available"] is False and status["provider"] == "none"
    assert "key" not in str(status).lower()


def test_too_far_skips_the_provider(route_client: Any, places: Any) -> None:
    provider = CountingProvider()
    client, _ = route_client(provider, routing_max_straight_line_m=200)
    body = route(client, places["Mid"]["slug"]).json()
    assert body["fallback_reason"] == "too_far" and provider.calls == []


def test_provider_budget_protects_quota(route_client: Any, places: Any) -> None:
    provider = CountingProvider()
    client, _ = route_client(provider, routing_calls_per_minute=1)
    assert route(client, places["Near"]["slug"]).json()["method"] == "routed"
    over = route(client, places["Mid"]["slug"]).json()
    assert over["fallback_reason"] == "quota_protection" and len(provider.calls) == 1


def test_per_ip_rate_limit(route_client: Any, places: Any) -> None:
    client, _ = route_client(CountingProvider(), route_requests_per_ip=2)
    statuses = [route(client, places["Near"]["slug"]).status_code for _ in range(3)]
    assert statuses == [200, 200, 429]


def test_route_destination_rules(route_client: Any, places: Any) -> None:
    client, _ = route_client(CountingProvider())
    assert route(client, places["Draft"]["slug"]).status_code == 404
    no_coords = route(client, places["NoCoords"]["slug"])
    assert no_coords.status_code == 422
    assert no_coords.json()["error"]["code"] == "destination_without_location"
    assert route(client, places["Near"]["slug"], from_lat=24.5).status_code == 422
    missing = client.get(f"/api/v1/places/{places['Near']['slug']}/walking-route")
    assert missing.status_code == 422


def test_coordinates_are_not_logged(
    route_client: Any, places: Any, api: Api, t: str, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.DEBUG)
    client, _ = route_client(FailingProvider("timeout"))
    route(client, places["Mid"]["slug"])
    nearby(api, t, sort="nearest")
    logs = "\n".join(r.getMessage() for r in caplog.records if not r.name.startswith("httpx"))
    assert "23.73" not in logs and "90.395" not in logs


# ---- map points (every matching place, no paging) ---------------------------------------


def test_map_returns_every_located_match_without_paging(api: Api, places: Any, t: str) -> None:
    response = api.get("/map/places", params={"q": t})
    assert response.status_code == 200, response.text
    body = response.json()
    # Published places with coordinates, by name; drafts, archived and NoCoords stay off.
    assert names(body) == ["Far", "Mid", "Near", "Tie A", "Tie B"]
    assert body["total"] == 5
    assert body["truncated"] is False
    assert body["places_without_location"] == 1
    assert all(i["latitude"] is not None for i in body["items"])
    # The list endpoint pages the same filters; the map does not.
    paged = api.get("/places", params={"q": t, "limit": 2}).json()
    assert len(paged["items"]) == 2 and paged["total"] == 6  # includes NoCoords


def test_map_applies_the_same_filters_as_the_list(api: Api, places: Any, t: str) -> None:
    body = api.get(
        "/map/places",
        params={"q": t, "near_lat": ORIGIN[0], "near_lon": ORIGIN[1], "radius_m": 600},
    ).json()
    assert names(body) == ["Mid", "Near", "Tie A", "Tie B"]
    assert body["location"]["origin_source"] == "coordinates"
    assert body["items"][0]["distance"] is not None
    budget = api.get("/map/places", params={"q": t, "budget_bdt": 60}).json()
    assert names(budget) == ["Far", "Mid"]
    bad = api.get("/map/places", params={"radius_m": 500})
    assert bad.status_code == 422  # radius needs a location, as on /places


def test_map_truncates_at_the_documented_cap(
    api: Api, places: Any, t: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    from mealmind_api.modules.catalog import service

    monkeypatch.setattr(service, "MAP_PLACES_MAX", 2)
    body = api.get("/map/places", params={"q": t}).json()
    assert names(body) == ["Far", "Mid"]
    assert body["total"] == 5
    assert body["truncated"] is True
