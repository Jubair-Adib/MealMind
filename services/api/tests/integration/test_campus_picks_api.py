"""Hall and department picks (Feature 08) against real PostgreSQL."""

from __future__ import annotations

import uuid
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any

import pytest
from sqlalchemy.orm import Session

from mealmind_api.db.enums import AcademicUnitKind, DataSource, DuVerificationStatus, UserRole
from mealmind_api.modules.engagement.models import Review
from mealmind_api.modules.engagement.service import recalculate_summary
from mealmind_api.modules.organization.models import AcademicUnit, StudentProfile
from mealmind_api.modules.recommendations import service as rec_service

from .conftest import Api, Reference, UserFactory
from .test_recommendations import TSC, make_place

pytestmark = pytest.mark.db


def review(db: Session, place: dict[str, Any], user_id: uuid.UUID, overall: int) -> None:
    db.add(
        Review(
            place_id=uuid.UUID(place["id"]),
            author_id=user_id,
            rating_overall=overall,
            rating_food_quality=overall,
            visited_on=datetime.now(UTC).date(),
            author_du_status=DuVerificationStatus.UNVERIFIED,
        )
    )
    db.flush()
    recalculate_summary(db, uuid.UUID(place["id"]))
    db.commit()


def section(body: dict[str, Any], key: str) -> dict[str, Any]:
    return next(s for s in body["sections"] if s["key"] == key)


def names(sec: dict[str, Any]) -> list[str]:
    return [p["item"]["place"]["name"] for p in sec["picks"]]


def test_popular_with_my_department_and_hall_respects_budget_and_distance(
    new_api: Callable[[], Api], make_user: UserFactory, reference: Reference, db: Session
) -> None:
    t = uuid.uuid4().hex[:6]
    admin = new_api()
    admin.login(make_user(UserRole.ADMIN).email)
    near = make_place(admin, f"Near {t}", [50], offset_m=100)
    few = make_place(admin, f"Few {t}", [60], offset_m=150)
    far = make_place(admin, f"Far {t}", [50], offset_m=3000)
    pricey = make_place(admin, f"Pricey {t}", [500], offset_m=120)

    # Students of the viewer's department and hall (complete_profile uses `reference`).
    peers = [make_user(complete_profile=True) for _ in range(5)]
    other_unit = AcademicUnit(
        name=f"Other Unit {t}",
        short_name=f"OU{t}",
        kind=AcademicUnitKind.DEPARTMENT,
        data_source=DataSource.SYNTHETIC_SEED,
        is_synthetic=True,
        synthetic_dataset="dev_fixture",
    )
    db.add(other_unit)
    db.flush()
    outsiders = [make_user() for _ in range(3)]
    for o in outsiders:
        profile = db.get(StudentProfile, o.id)
        assert profile is not None
        profile.academic_unit_id = other_unit.id
    db.commit()

    for p in peers[:3]:
        review(db, near, p.id, 5)
    for p in peers[:2]:
        review(db, few, p.id, 5)  # only two students: not "popular"
    review(db, few, peers[2].id, 3)  # not a like
    for p in peers[:4]:
        review(db, far, p.id, 5)  # popular, but too far from TSC
    for p in peers:
        review(db, pricey, p.id, 5)  # popular, but over budget
    for o in outsiders:
        review(db, few, o.id, 5)  # other department: not counted for ours
    rec_service.clear_cache()

    viewer = make_user(complete_profile=True)
    review(db, few, viewer.id, 5)  # the viewer's own review never counts
    me = new_api()
    me.login(viewer.email)
    params = {"near_area": "tsc", "budget_bdt": 100, "max_walk_minutes": 10}
    response = me.get("/recommendations/campus", params=params)
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["popularity_weight"] == 0.3 and body["min_students"] == 3

    dept = section(body, "department_popular")
    assert dept["status"] == "ok"
    assert dept["title"] == f"Popular among {reference.unit.short_name} students"
    assert names(dept) == [f"Near {t}"]
    pick = dept["picks"][0]
    assert pick["students"] == 3 and pick["signal"].startswith("3 ")
    assert pick["final_score"] == pytest.approx(0.7 * pick["item"]["score"] + 0.3 * 3 / 8, abs=1e-3)
    assert pick["item"]["place"]["distance"]["estimated_walk_minutes"] is not None

    hall = section(body, "hall_popular")
    assert hall["title"] == f"Popular among {reference.hall.name} residents"
    assert names(hall) == [f"Near {t}"]

    trending = section(body, "trending_near_you")
    assert trending["title"].startswith("Trending near TSC")
    assert f"Near {t}" in names(trending) and f"Few {t}" in names(trending)
    assert f"Far {t}" not in names(trending) and f"Pricey {t}" not in names(trending)

    # No department area yet: honest status instead of guessed nearby places.
    assert section(body, "near_department")["status"] == "no_department_area"
    assert section(body, "hidden_gems")["status"] == "no_department_area"

    # Without a starting point, distance is not a filter, but the budget still is.
    loose = me.get("/recommendations/campus", params={"budget_bdt": 100, "use_saved_area": False})
    dept = section(loose.json(), "department_popular")
    assert names(dept) == [f"Far {t}", f"Near {t}"] or names(dept) == [f"Near {t}", f"Far {t}"]
    assert section(loose.json(), "trending_near_you")["status"] == "needs_location"

    # Staff add the department as a campus area: nearby sections appear.
    area = admin.post(
        "/admin/areas",
        json={
            "slug": f"dept-{t}",
            "name": f"Dept building {t}",
            "kind": "department",
            "academic_unit_id": reference.unit.id,
            "latitude": TSC[0],
            "longitude": TSC[1],
            "location_method": "gps_phone",
            "data_source": "field_survey",
        },
    )
    assert area.status_code == 201, area.text
    rec_service.clear_cache()
    body = me.get("/recommendations/campus", params=params).json()
    near_dept = section(body, "near_department")
    assert near_dept["title"] == f"Popular near Dept building {t}"
    assert near_dept["anchor"]["slug"] == f"dept-{t}"
    assert f"Near {t}" in names(near_dept) and f"Few {t}" in names(near_dept)
    assert f"Far {t}" not in names(near_dept) and f"Pricey {t}" not in names(near_dept)
    gems = section(body, "hidden_gems")
    assert gems["status"] in ("ok", "empty")
    for g in gems["picks"]:
        rating = g["item"]["place"]["rating"]
        assert rating["review_count"] >= 3 and rating["overall_mean"] >= 4.2


def test_profile_gaps_and_sign_in(new_api: Callable[[], Api], make_user: UserFactory) -> None:
    anon = new_api()
    assert anon.get("/recommendations/campus").status_code == 401
    me = new_api()
    me.login(make_user().email)
    body = me.get("/recommendations/campus").json()
    statuses = {s["key"]: s["status"] for s in body["sections"]}
    assert statuses["department_popular"] == "needs_department"
    assert statuses["hall_popular"] == "needs_hall"
    assert statuses["near_department"] == "needs_department"
    assert body["department"] is None and body["hall"] is None
