"""AI Food Assistant (Feature 10) against real PostgreSQL: answers come only from the DB."""

from __future__ import annotations

import uuid
from collections.abc import Callable
from typing import Any

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from mealmind_api.modules.catalog.models import CampusArea, MenuItem
from mealmind_api.modules.recommendations import service as rec

from .conftest import Api, Reference, UserFactory
from .test_nutrition_api import add_item, facts
from .test_recommendations import NOW, TSC, admin, make_place  # noqa: F401 - fixture

pytestmark = pytest.mark.db


@pytest.fixture(autouse=True)
def fresh_cache() -> None:
    rec.clear_cache()


def ask(api: Api, query: str, **extra: Any) -> dict[str, Any]:
    response = api.post("/assistant/search", json={"query": query, **extra})
    assert response.status_code == 200, response.text
    body: dict[str, Any] = response.json()
    return body


def dish_names(body: dict[str, Any], t: str) -> list[str]:
    return [f"{d['place']['name']}: {d['name']}" for d in body["dishes"] if t in d["place"]["name"]]


def test_dish_question_lists_database_items_with_filters(
    admin: Api,  # noqa: F811
    api: Api,
    db: Session,
) -> None:
    t = uuid.uuid4().hex[:6]
    near = make_place(admin, f"Near {t}", [], offset_m=100)
    far = make_place(admin, f"Far {t}", [], offset_m=2000)
    add_item(admin, near["id"], "Bhuna khichuri", 70)
    add_item(admin, near["id"], "Khichuri with egg", 120)
    add_item(admin, far["id"], "Vegetable khichuri", 60)
    add_item(admin, near["id"], "Biryani plate", 90)

    body = ask(api, "Ajke খিচুড়ি কোথায় পাওয়া যাবে? TSC theke 5 minuter moddhe, 100 takar moddhe")
    assert body["intent"] == "dish" and body["parser"] == {
        "kind": "rules",
        "model": None,
        "fallback_reason": None,
    }
    info = body["interpretation"]
    assert info["dish"] == "khichuri" and info["budget_bdt"] == 100
    assert info["max_walk_minutes"] == 5 and info["origin"]["area"]["slug"] == "tsc"
    assert info["origin_reason"] == "question"
    assert dish_names(body, t) == [f"Near {t}: Bhuna khichuri"]  # 120 Tk and the far one out
    assert any("live daily menu" in n for n in body["notes"])
    first = next(d for d in body["dishes"] if t in d["place"]["name"])
    stored = db.get(MenuItem, uuid.UUID(first["id"]))
    assert stored is not None and stored.current_price_bdt == first["price_bdt"] == 70
    assert first["distance"]["estimated_walk_minutes"] <= 5

    wider = ask(api, "khichuri", near_area="tsc")  # UI-chosen start, no limits: nearest first
    assert wider["interpretation"]["origin_reason"] == "chosen"
    assert dish_names(wider, t) == [
        f"Near {t}: Bhuna khichuri",
        f"Near {t}: Khichuri with egg",
        f"Far {t}: Vegetable khichuri",
    ]
    none = ask(api, f"zzqx{t} kothay pabo")
    assert none["intent"] == "places" and any("No budget" in n for n in none["notes"])


def test_place_question_uses_the_recommendation_engine(
    admin: Api,  # noqa: F811
    api: Api,
) -> None:
    t = uuid.uuid4().hex[:6]
    make_place(admin, f"Cheap {t}", [60], offset_m=150)
    make_place(admin, f"Dear {t}", [150], offset_m=150)
    body = ask(api, "TSC er ashepashe ৮০ takar moddhe bhalo khabar dekhao")
    assert body["intent"] == "places"
    assert body["interpretation"]["budget_bdt"] == 80
    recs = body["recommendations"]
    assert recs["context"]["budget_bdt"] == 80
    assert recs["context"]["origin"]["area"]["slug"] == "tsc"
    names = [i["place"]["name"] for i in recs["items"]]
    assert f"Dear {t}" not in names
    chips = {c["field"]: c for c in body["interpretation"]["chips"]}
    assert chips["budget_bdt"]["matched_text"] == "80 takar"


def test_department_location_and_protein_question(
    admin: Api,  # noqa: F811
    new_api: Callable[[], Api],
    make_user: UserFactory,
    reference: Reference,
    db: Session,
) -> None:
    t = uuid.uuid4().hex[:6]
    code = reference.unit.short_name
    assert code is not None
    student = new_api()
    student.login(make_user(complete_profile=True).email)

    unknown = ask(student, f"Ami {code} department-e achhi, ৫ minuter moddhe kothay khete pari?")
    assert unknown["interpretation"]["department"] == code
    assert unknown["interpretation"]["origin"]["source"] == "none"
    assert any("no surveyed location" in n for n in unknown["notes"])

    slug = f"dept-{t}"
    created = admin.post(
        "/admin/areas",
        json={
            "slug": slug,
            "name": f"Dept building {t}",
            "kind": "department",
            "data_source": "field_survey",
            "latitude": TSC[0],
            "longitude": TSC[1],
            "location_method": "gps_phone",
        },
    )
    assert created.status_code == 201, created.text
    area = db.execute(select(CampusArea).where(CampusArea.slug == slug)).scalar_one()
    area.academic_unit_id = reference.unit.id
    db.commit()

    place = make_place(admin, f"Protein {t}", [], offset_m=120)
    egg = add_item(admin, place["id"], "Egg curry meal", 80)
    rice = add_item(admin, place["id"], "Plain rice", 30)
    assert admin.put(f"/admin/menu-items/{egg}/nutrition", json=facts(600, 24, 70, 18)).is_success
    assert admin.put(f"/admin/menu-items/{rice}/nutrition", json=facts(300, 6, 66, 1)).is_success

    body = ask(student, "amar department er kache ১০০ takar moddhe beshi protein kothay pabo?")
    assert body["intent"] == "healthy"
    info = body["interpretation"]
    assert info["origin_reason"] == "department" and info["origin"]["area"]["slug"] == slug
    assert info["health_tags"] == ["high_protein"] and info["budget_bdt"] == 100
    mine = [h for h in body["healthy"] if t in h["item"]["place"]["name"]]
    assert [h["item"]["name"] for h in mine] == ["Egg curry meal"]
    assert mine[0]["distance"]["estimated_walk_minutes"] >= 1


def test_validation_and_csrf(api: Api) -> None:
    assert api.post("/assistant/search", json={"query": "x"}).status_code == 422
    assert api.post("/assistant/search", json={"query": "cha", "extra": 1}).status_code == 422
    too_long = api.post("/assistant/search", json={"query": "a" * 301})
    assert too_long.status_code == 422
    assert api.post("/assistant/search", json={"query": "cha"}, csrf=False).status_code == 403
