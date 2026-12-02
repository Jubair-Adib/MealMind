"""Catalogue management + public discovery against real PostgreSQL."""

from __future__ import annotations

import uuid
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from sqlalchemy import select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from mealmind_api.db.enums import UserRole
from mealmind_api.modules.audit.models import AuditLog
from mealmind_api.modules.catalog.models import MenuItemPriceHistory

from .conftest import Api, UserFactory

pytestmark = pytest.mark.db

NOW = datetime.now(UTC).replace(microsecond=0)


@pytest.fixture
def admin(new_api: Callable[[], Api], make_user: UserFactory) -> Api:
    client = new_api()
    client.login(make_user(UserRole.ADMIN).email)
    return client


@pytest.fixture
def token() -> str:
    """Unique token so tests only see their own rows in a shared test database."""
    return "t" + uuid.uuid4().hex[:8]


def create_place(admin: Api, name: str, **extra: Any) -> dict[str, Any]:
    body = {"name": name, "category_slug": "canteen", "data_source": "field_survey", **extra}
    response = admin.post("/admin/places", json=body)
    assert response.status_code == 201, response.text
    data: dict[str, Any] = response.json()
    return data


def add_item(
    admin: Api, place_id: str, name: str, price: int | None = None, **extra: Any
) -> dict[str, Any]:
    body: dict[str, Any] = {"name": name, "data_source": "field_survey", **extra}
    if price is not None:
        body["price"] = {"price_bdt": price, "observed_at": NOW.isoformat(), "verified": True}
    response = admin.post(f"/admin/places/{place_id}/menu-items", json=body)
    assert response.status_code == 201, response.text
    data: dict[str, Any] = response.json()
    return data


def publish(admin: Api, place_id: str) -> None:
    assert admin.post(f"/admin/places/{place_id}/publish").status_code == 200


# ---- Authorization -----------------------------------------------------------------------


@pytest.mark.parametrize("role", [None, UserRole.STUDENT, UserRole.MODERATOR])
def test_non_admins_cannot_manage_catalogue(
    role: UserRole | None,
    new_api: Callable[[], Api],
    make_user: UserFactory,
    admin: Api,
    token: str,
) -> None:
    place = create_place(admin, f"Guarded {token}")
    client = new_api()
    if role is not None:
        client.login(make_user(role).email)
    expected = 401 if role is None else 403
    attempts = [
        client.post(
            "/admin/places",
            json={"name": "X", "category_slug": "canteen", "data_source": "field_survey"},
        ),
        client.patch(f"/admin/places/{place['id']}", json={"name": "Hacked"}),
        client.post(f"/admin/places/{place['id']}/publish"),
        client.post(
            f"/admin/places/{place['id']}/menu-items",
            json={"name": "X", "data_source": "field_survey"},
        ),
        client.get("/admin/places"),
        client.post(
            "/admin/imports/preview",
            json={"kind": "food_places", "filename": "a.csv", "content": "x"},
        ),
    ]
    assert [r.status_code for r in attempts] == [expected] * len(attempts)


def test_admin_writes_require_csrf(admin: Api) -> None:
    response = admin.post(
        "/admin/places",
        csrf=False,
        json={"name": "No CSRF", "category_slug": "canteen", "data_source": "field_survey"},
    )
    assert response.status_code == 403 and response.json()["error"]["code"] == "csrf_failed"


# ---- Place lifecycle & visibility --------------------------------------------------------


def test_place_lifecycle_draft_publish_archive_restore(
    admin: Api, api: Api, token: str, db: Session
) -> None:
    place = create_place(
        admin,
        f"Lifecycle {token}",
        area_slug="nilkhet",
        latitude=23.7330,
        location_method="gps_phone",
        location_accuracy_m=6,
        longitude=90.3870,
        contact_phone="+880 1700-000000",
        opening_hours_note="8am-10pm",
        source_note="Visited on foot",
    )
    assert place["visibility"] == "draft" and place["is_synthetic"] is False
    assert place["latitude"] == pytest.approx(23.733) and place["area"]["slug"] == "nilkhet"
    slug = place["slug"]
    assert api.get(f"/places/{slug}").status_code == 404  # drafts are never public
    assert api.get("/places", params={"q": token}).json()["total"] == 0

    publish(admin, place["id"])
    detail = api.get(f"/places/{slug}").json()
    assert detail["contact_phone"] == "+880 1700-000000"
    assert detail["data_source"] == "field_survey" and detail["verification_status"] == "unverified"
    assert api.get("/places", params={"q": token}).json()["total"] == 1

    archived = admin.post(f"/admin/places/{place['id']}/archive").json()
    assert archived["visibility"] == "archived" and archived["archived_at"]
    assert api.get(f"/places/{slug}").status_code == 404
    assert api.get(f"/places/{slug}/menu").status_code == 404
    assert api.get("/places", params={"q": token}).json()["total"] == 0
    assert admin.post(f"/admin/places/{place['id']}/publish").status_code == 409
    # Archive is not deletion: the row still exists and can be restored.
    assert admin.get(f"/admin/places/{place['id']}").status_code == 200
    restored = admin.post(f"/admin/places/{place['id']}/restore").json()
    assert restored["visibility"] == "published"
    assert api.get(f"/places/{slug}").status_code == 200

    actions = set(
        db.execute(select(AuditLog.action).where(AuditLog.target_id == place["id"])).scalars()
    )
    assert {
        "catalog.place_created",
        "catalog.place_publish",
        "catalog.place_archive",
        "catalog.place_restore",
    } <= actions


def test_verification_and_provenance(admin: Api, api: Api, token: str) -> None:
    place = create_place(admin, f"Verify {token}", data_source="owner_submitted")
    publish(admin, place["id"])
    assert admin.post(f"/admin/places/{place['id']}/verify", json={"note": "x"}).status_code == 422
    verified = admin.post(
        f"/admin/places/{place['id']}/verify", json={"note": "Checked menu board on site"}
    ).json()
    assert verified["verification_status"] == "verified" and verified["last_verified_at"]
    # "verified" cannot be set by PATCH (only via the verify endpoint with a note).
    sneaky = admin.patch(f"/admin/places/{place['id']}", json={"verification_status": "verified"})
    assert sneaky.status_code == 422
    disputed = admin.patch(f"/admin/places/{place['id']}", json={"verification_status": "disputed"})
    assert disputed.json()["verification_status"] == "disputed"
    assert api.get(f"/places/{place['slug']}").json()["data_source"] == "owner_submitted"


@pytest.mark.parametrize(
    "coords",
    [
        {"latitude": 90.39, "longitude": 23.73},  # swapped
        {"latitude": 23.0, "longitude": 90.39},  # outside Dhaka box
        {"latitude": 123.0, "longitude": 90.39},  # impossible
        {"latitude": 23.73},  # half a coordinate
    ],
)
def test_invalid_coordinates_rejected(admin: Api, coords: dict[str, float], token: str) -> None:
    response = admin.post(
        "/admin/places",
        json={
            "name": f"Bad coords {token}",
            "category_slug": "canteen",
            "data_source": "field_survey",
            "location_method": "gps_phone",
            **coords,
        },
    )
    assert response.status_code == 422


def test_coordinates_require_a_collection_method(admin: Api, token: str) -> None:
    response = admin.post(
        "/admin/places",
        json={
            "name": f"No method {token}",
            "category_slug": "canteen",
            "data_source": "field_survey",
            "latitude": 23.733,
            "longitude": 90.387,
        },
    )
    assert response.status_code == 422
    assert "location_method" in response.text
    synthetic = admin.post(
        "/admin/places",
        json={
            "name": f"Fake method {token}",
            "category_slug": "canteen",
            "data_source": "field_survey",
            "latitude": 23.733,
            "longitude": 90.387,
            "location_method": "synthetic",
        },
    )
    assert synthetic.status_code == 422


def test_database_rejects_coordinates_outside_bangladesh(
    admin: Api, db: Session, token: str
) -> None:
    place = create_place(admin, f"Geo {token}")
    with pytest.raises(IntegrityError), db.begin_nested():
        db.execute(
            text(
                "UPDATE food_places SET location = ST_SetSRID(ST_MakePoint(23.73, 90.39), 4326)"
                "::geography WHERE id = :id"
            ),
            {"id": place["id"]},
        )


def test_text_is_stored_verbatim_and_control_characters_rejected(
    admin: Api, api: Api, token: str
) -> None:
    payload = f'<script>alert("x")</script> {token}'
    place = create_place(admin, f"XSS {token}", description=payload)
    publish(admin, place["id"])
    response = api.get(f"/places/{place['slug']}")
    assert response.headers["content-type"].startswith("application/json")
    assert response.json()["description"] == payload  # escaped by the UI, never executed
    bad = admin.post(
        "/admin/places",
        json={"name": "Bad\x00name", "category_slug": "canteen", "data_source": "field_survey"},
    )
    assert bad.status_code == 422
    unknown = admin.post(
        "/admin/places",
        json={"name": "Unknown cat", "category_slug": "pizza", "data_source": "field_survey"},
    )
    assert unknown.status_code == 422


def test_duplicate_external_ref_conflicts(admin: Api, token: str) -> None:
    create_place(admin, f"Ref A {token}", external_ref=f"REF-{token}")
    response = admin.post(
        "/admin/places",
        json={
            "name": f"Ref B {token}",
            "category_slug": "canteen",
            "data_source": "field_survey",
            "external_ref": f"REF-{token}",
        },
    )
    assert response.status_code == 409


# ---- Menus, prices & history -------------------------------------------------------------


def test_price_history_is_preserved(admin: Api, api: Api, token: str, db: Session) -> None:
    place = create_place(admin, f"Prices {token}")
    publish(admin, place["id"])
    item = add_item(admin, place["id"], "Khichuri", price=60)
    assert item["price_bdt"] == 60 and item["price_status"] == "verified"

    earlier = (NOW - timedelta(days=3)).isoformat()
    backdated = admin.post(
        f"/admin/menu-items/{item['id']}/prices",
        json={"price_bdt": 70, "observed_at": earlier, "data_source": "field_survey"},
    )
    # An older observation is added to history but does not replace the current price.
    assert backdated.json()["price_bdt"] == 60
    latest = admin.post(
        f"/admin/menu-items/{item['id']}/prices",
        json={
            "price_bdt": 75,
            "observed_at": datetime.now(UTC).isoformat(),
            "data_source": "student_submitted",
        },
    )
    assert latest.status_code == 201
    current = latest.json()
    assert current["price_bdt"] == 75 and current["price_status"] == "unverified"
    assert current["price_last_verified_at"] is None

    history = admin.get(f"/admin/menu-items/{item['id']}/prices").json()
    assert sorted(h["price_bdt"] for h in history) == [60, 70, 75]
    assert sum(h["is_current"] for h in history) == 1

    cleared = admin.post(
        f"/admin/menu-items/{item['id']}/price/clear", json={"reason": "Menu board removed"}
    ).json()
    assert cleared["price_bdt"] is None and cleared["price_status"] == "unknown"
    assert (
        db.execute(
            select(MenuItemPriceHistory).where(MenuItemPriceHistory.menu_item_id == item["id"])
        )
        .scalars()
        .all()
        .__len__()
        == 3
    )
    public = api.get(f"/places/{place['slug']}/menu").json()["items"][0]
    assert public["price_bdt"] is None and public["price_status"] == "unknown"

    future = admin.post(
        f"/admin/menu-items/{item['id']}/prices",
        json={
            "price_bdt": 80,
            "observed_at": (NOW + timedelta(days=2)).isoformat(),
            "data_source": "field_survey",
        },
    )
    assert future.status_code == 422
    for bad_price in (0, -10, 100_001):
        r = admin.post(
            f"/admin/menu-items/{item['id']}/prices",
            json={
                "price_bdt": bad_price,
                "observed_at": NOW.isoformat(),
                "data_source": "field_survey",
            },
        )
        assert r.status_code == 422


def test_dietary_info_requires_source_and_unknown_stays_unknown(admin: Api, token: str) -> None:
    place = create_place(admin, f"Diet {token}")
    no_source = admin.post(
        f"/admin/places/{place['id']}/menu-items",
        json={"name": "Dal", "data_source": "field_survey", "is_vegetarian": True},
    )
    assert no_source.status_code == 422
    item = add_item(
        admin, place["id"], "Dal", is_vegetarian=True, dietary_info_source="owner_submitted"
    )
    assert item["is_vegetarian"] is True and item["dietary_info_source"] == "owner_submitted"
    unknown = add_item(admin, place["id"], "Mystery dish")
    assert unknown["is_vegetarian"] is None and unknown["price_bdt"] is None


def test_menu_item_archive_and_availability(admin: Api, api: Api, token: str) -> None:
    place = create_place(admin, f"Menu {token}")
    publish(admin, place["id"])
    keep = add_item(admin, place["id"], "Tea", price=10)
    gone = add_item(admin, place["id"], "Old dish", price=50)
    assert admin.post(f"/admin/menu-items/{gone['id']}/archive").status_code == 200
    names = [i["name"] for i in api.get(f"/places/{place['slug']}/menu").json()["items"]]
    assert names == ["Tea"]
    admin_names = [i["name"] for i in admin.get(f"/admin/places/{place['id']}/menu-items").json()]
    assert set(admin_names) == {"Tea", "Old dish"}
    admin.patch(f"/admin/menu-items/{keep['id']}", json={"is_available": False})
    item = api.get(f"/places/{place['slug']}/menu").json()["items"][0]
    assert item["is_available"] is False
    dup = admin.post(
        f"/admin/places/{place['id']}/menu-items",
        json={"name": "Tea", "data_source": "field_survey"},
    )
    assert dup.status_code == 409


# ---- Discovery: search, filters, budget, sorting, pagination -----------------------------


@pytest.fixture
def catalogue(admin: Api, token: str) -> dict[str, dict[str, Any]]:
    """Places: A (Tk 40/80 + unknown), B (Tk 81, unavailable Tk 20), C (unknown only),
    D (temporarily closed, Tk 50), E (permanently closed, Tk 30)."""
    places: dict[str, dict[str, Any]] = {}
    specs = {
        "A": {"area_slug": "nilkhet", "category_slug": "street-food"},
        "B": {"area_slug": "tsc", "category_slug": "canteen"},
        "C": {"area_slug": "nilkhet", "category_slug": "canteen"},
        "D": {"area_slug": "palashi", "category_slug": "cafe", "status": "temporarily_closed"},
        "E": {"area_slug": "tsc", "category_slug": "restaurant", "status": "permanently_closed"},
    }
    for key, extra in specs.items():
        places[key] = create_place(admin, f"{key} place {token}", **extra)
        publish(admin, places[key]["id"])
    add_item(admin, places["A"]["id"], "Fuchka", price=40)
    add_item(admin, places["A"]["id"], f"Special {token}", price=80)
    add_item(admin, places["A"]["id"], "Secret dish")
    add_item(admin, places["B"]["id"], "Set meal", price=81)
    add_item(admin, places["B"]["id"], "Cheap but gone", price=20, is_available=False)
    add_item(admin, places["C"]["id"], "Unknown meal")
    add_item(admin, places["D"]["id"], "Coffee", price=50)
    add_item(admin, places["E"]["id"], "Closed meal", price=30)
    return places


def names(response: Any) -> list[str]:
    return [i["name"].split(" ")[0] for i in response.json()["items"]]


def test_budget_boundaries_and_unknown_prices(
    api: Api, catalogue: dict[str, Any], token: str
) -> None:
    at_80 = api.get("/places", params={"q": token, "budget_bdt": 80})
    assert names(at_80) == ["A", "D"]  # 80 inclusive; B's 81 excluded; C unknown excluded
    a = next(i for i in at_80.json()["items"] if i["name"].startswith("A"))
    assert a["within_budget_items"] == 2
    assert a["prices"] == {
        "min_bdt": 40,
        "max_bdt": 80,
        "known_price_items": 2,
        "unknown_price_items": 1,
    }
    assert names(api.get("/places", params={"q": token, "budget_bdt": 79})) == ["A", "D"]
    assert names(api.get("/places", params={"q": token, "budget_bdt": 39})) == []
    # Unavailable items never qualify, even if cheap.
    assert names(api.get("/places", params={"q": token, "budget_bdt": 25})) == []
    ranged = api.get("/places", params={"q": token, "price_min_bdt": 81, "price_max_bdt": 81})
    assert names(ranged) == ["B"]
    combined = api.get("/places", params={"q": token, "price_max_bdt": 100, "budget_bdt": 45})
    assert names(combined) == ["A"]
    no_filter = api.get("/places", params={"q": token}).json()["items"]
    assert all(i["within_budget_items"] is None for i in no_filter)


def test_status_area_category_filters(api: Api, catalogue: dict[str, Any], token: str) -> None:
    assert names(api.get("/places", params={"q": token})) == ["A", "B", "C", "D"]
    assert names(api.get("/places", params={"q": token, "status": "permanently_closed"})) == ["E"]
    assert names(api.get("/places", params={"q": token, "status": ["active"]})) == ["A", "B", "C"]
    assert names(api.get("/places", params={"q": token, "area": "nilkhet"})) == ["A", "C"]
    assert names(
        api.get(
            "/places", params={"q": token, "area": ["nilkhet", "palashi"], "category": "canteen"}
        )
    ) == ["C"]
    assert api.get("/places", params={"area": "Bad Slug"}).status_code == 422
    assert api.get("/places", params={"area": "not-a-real-area", "q": token}).json()["total"] == 0


def test_search_matches_place_and_menu_names(
    api: Api, catalogue: dict[str, Any], token: str
) -> None:
    by_menu = api.get("/places", params={"q": f"special {token}"})
    assert names(by_menu) == ["A"]
    assert names(api.get("/places", params={"q": f"B PLACE {token}"})) == ["B"]
    for wildcard in ("%", "_", "\\"):
        assert api.get("/places", params={"q": wildcard + token}).json()["total"] == 0
    injection = api.get("/places", params={"q": "'; DROP TABLE food_places; --"})
    assert injection.status_code == 200
    assert api.get("/places", params={"q": token}).json()["total"] == 4


def test_sorting_and_pagination_are_deterministic(
    api: Api, catalogue: dict[str, Any], token: str
) -> None:
    by_price = api.get("/places", params={"q": token, "sort": "price_low"})
    assert names(by_price) == ["A", "D", "B", "C"]  # unknown-only C last
    pages = [
        names(api.get("/places", params={"q": token, "limit": 2, "offset": o})) for o in (0, 2, 4)
    ]
    assert pages == [["A", "B"], ["C", "D"], []]
    first = api.get("/places", params={"q": token, "sort": "recently_verified"}).json()
    second = api.get("/places", params={"q": token, "sort": "recently_verified"}).json()
    assert first == second and first["total"] == 4
    assert api.get("/places", params={"limit": 51}).status_code == 422


def test_reference_endpoints(api: Api) -> None:
    categories = {c["slug"] for c in api.get("/place-categories").json()}
    assert {
        "canteen",
        "hall-dining",
        "restaurant",
        "cafe",
        "tong-shop",
        "street-food",
    } <= categories
    areas = {a["slug"]: a for a in api.get("/areas").json()}
    assert {"tsc", "nilkhet", "palashi", "shahbagh"} <= set(areas)
    # Real reference points come from a cited external source, never invented.
    assert areas["tsc"]["location_method"] == "external_reference"
    assert "OpenStreetMap" in areas["tsc"]["location_source"]
    assert areas["tsc"]["is_synthetic"] is False and areas["tsc"]["data_source"] == "public_record"
    meals = {m["slug"] for m in api.get("/meal-categories").json()}
    assert "rice-meals" in meals


def test_area_management(admin: Api, api: Api, token: str) -> None:
    slug = f"hall-{token}"
    created = admin.post(
        "/admin/areas",
        json={
            "slug": slug,
            "name": f"Hall area {token}",
            "kind": "residential_hall",
            "data_source": "field_survey",
            "latitude": 23.7300,
            "location_method": "gps_device",
            "longitude": 90.3940,
        },
    )
    assert created.status_code == 201 and created.json()["latitude"] == pytest.approx(23.73)
    updated = admin.patch(f"/admin/areas/{slug}", json={"latitude": None, "longitude": None})
    assert updated.json()["latitude"] is None
    bad = admin.patch(
        f"/admin/areas/{slug}",
        json={"latitude": 25.0, "longitude": 90.39, "location_method": "gps_phone"},
    )
    assert bad.status_code == 422


# ---- Field observations ------------------------------------------------------------------


def test_field_observations_are_separate_from_ratings(admin: Api, api: Api, token: str) -> None:
    place = create_place(admin, f"Observed {token}")
    publish(admin, place["id"])
    assert (
        admin.post(
            f"/admin/places/{place['id']}/observations", json={"observed_at": NOW.isoformat()}
        ).status_code
        == 422
    )
    for rating in (4, 2):
        r = admin.post(
            f"/admin/places/{place['id']}/observations",
            json={
                "observed_at": NOW.isoformat(),
                "collector_code": "C01",
                "hygiene_rating": rating,
                "handwashing_available": True,
            },
        )
        assert r.status_code == 201
    bad = admin.post(
        f"/admin/places/{place['id']}/observations",
        json={"observed_at": NOW.isoformat(), "hygiene_rating": 6},
    )
    assert bad.status_code == 422
    summary = api.get(f"/places/{place['slug']}").json()["observations"]
    assert summary["count"] == 2 and summary["hygiene_rating_count"] == 2
    assert summary["hygiene_rating_mean"] == 3.0 and summary["environment_rating_count"] == 0
    assert "collector_code" not in summary["recent"][0]  # collector codes stay internal
