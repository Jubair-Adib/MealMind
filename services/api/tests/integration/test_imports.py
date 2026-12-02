"""Dataset import pipeline: preview, validation, duplicates, transactions, idempotency."""

from __future__ import annotations

import uuid
from collections.abc import Callable
from typing import Any

import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from mealmind_api.db.enums import ImportKind, UserRole
from mealmind_api.modules.catalog.models import FieldObservation, FoodPlace, MenuItem
from mealmind_api.modules.data_import import service as import_service
from mealmind_api.modules.data_import.models import ImportBatch
from mealmind_api.modules.data_import.parsing import parse_file
from mealmind_api.modules.data_import.spec import SPECS

from .conftest import Api, UserFactory

pytestmark = pytest.mark.db


@pytest.fixture
def admin(new_api: Callable[[], Api], make_user: UserFactory) -> Api:
    client = new_api()
    client.login(make_user(UserRole.ADMIN).email)
    return client


@pytest.fixture
def t() -> str:
    return "T" + uuid.uuid4().hex[:8]


def csv_text(kind: ImportKind, rows: list[dict[str, str]]) -> str:
    columns = SPECS[kind].column_names
    lines = [",".join(columns)] + [",".join(r.get(c, "") for c in columns) for r in rows]
    return "\n".join(lines) + "\n"


def place(t: str, n: int = 1, **extra: str) -> dict[str, str]:
    return {
        "place_ref": f"{t}-P{n}",
        "name": f"Import place {n} {t}",
        "category": "canteen",
        "area": "tsc",
        "latitude": "23.7320",
        "coordinate_method": "gps_phone",
        "longitude": "90.3950",
        "operational_status": "active",
        "data_source": "field_survey",
        "collected_at": "2026-11-20",
        "collector_code": "C01",
        "verified": "yes",
        "publish": "yes",
        **extra,
    }


def item(t: str, ref: str, name: str, price: str = "", **extra: str) -> dict[str, str]:
    return {
        "place_ref": f"{t}-P1",
        "item_ref": ref,
        "item_name": name,
        "price_bdt": price,
        "price_observed_at": "2026-11-20T12:00" if price else "",
        "available": "yes",
        "data_source": "field_survey",
        "collected_at": "2026-11-20",
        **extra,
    }


def submit(
    admin: Api, kind: ImportKind, content: str, action: str = "preview", filename: str = "data.csv"
) -> Any:
    return admin.post(
        f"/admin/imports/{action}",
        json={"kind": kind.value, "filename": filename, "content": content},
    )


def places_with_ref(db: Session, t: str) -> list[FoodPlace]:
    return list(
        db.execute(select(FoodPlace).where(FoodPlace.external_ref.like(f"{t}-%"))).scalars()
    )


def test_preview_writes_nothing_and_commit_imports(
    admin: Api, api: Api, db: Session, t: str
) -> None:
    content = csv_text(ImportKind.FOOD_PLACES, [place(t, 1), place(t, 2, area="nilkhet")])
    preview = submit(admin, ImportKind.FOOD_PLACES, content).json()
    assert preview["valid"] and not preview["committed"]
    assert preview["counts"] == {"create": 2, "update": 0, "unchanged": 0, "error": 0}
    assert places_with_ref(db, t) == []

    committed = submit(admin, ImportKind.FOOD_PLACES, content, "commit").json()
    assert committed["committed"] and committed["batch_id"]
    rows = {p.external_ref: p for p in places_with_ref(db, t)}
    assert set(rows) == {f"{t}-P1", f"{t}-P2"}
    imported = rows[f"{t}-P1"]
    assert imported.import_batch_id == uuid.UUID(committed["batch_id"])
    assert imported.verification_status.value == "verified"
    assert imported.last_verified_at is not None and imported.published_at is not None
    assert imported.data_source.value == "field_survey" and imported.is_synthetic is False
    assert api.get(f"/places/{imported.slug}").json()["latitude"] == pytest.approx(23.732)

    batch = db.get(ImportBatch, uuid.UUID(committed["batch_id"]))
    assert batch is not None and batch.raw_content == content  # original kept verbatim
    raw = admin.get(f"/admin/imports/{batch.id}/raw")
    assert raw.text == content and "attachment" in raw.headers["content-disposition"]
    assert raw.headers["x-content-type-options"] == "nosniff"


def test_identical_file_is_idempotent_and_edits_apply_as_updates(
    admin: Api, db: Session, t: str
) -> None:
    content = csv_text(ImportKind.FOOD_PLACES, [place(t, 1), place(t, 2)])
    first = submit(admin, ImportKind.FOOD_PLACES, content, "commit").json()
    again = submit(admin, ImportKind.FOOD_PLACES, content, "commit").json()
    assert again["already_imported"] and not again["committed"]
    assert again["batch_id"] == first["batch_id"]
    assert submit(admin, ImportKind.FOOD_PLACES, content).json()["already_imported"]

    edited = csv_text(
        ImportKind.FOOD_PLACES, [place(t, 1), place(t, 2, opening_hours="Sat-Thu 9-21")]
    )
    result = submit(admin, ImportKind.FOOD_PLACES, edited, "commit").json()
    assert result["counts"] == {"create": 0, "update": 1, "unchanged": 1, "error": 0}
    assert len(places_with_ref(db, t)) == 2
    batches = db.execute(
        select(func.count())
        .select_from(ImportBatch)
        .where(ImportBatch.id.in_([uuid.UUID(first["batch_id"]), uuid.UUID(result["batch_id"])]))
    ).scalar()
    assert batches == 2


def test_row_errors_reject_the_whole_file(admin: Api, db: Session, t: str) -> None:
    content = csv_text(
        ImportKind.FOOD_PLACES,
        [
            place(t, 1),
            place(t, 2, category="pizzeria"),
            place(t, 3, latitude="90.39", longitude="23.73"),
            place(t, 4, area="mars"),
        ],
    )
    preview = submit(admin, ImportKind.FOOD_PLACES, content).json()
    assert not preview["valid"]
    by_row = {(i["row"], i["column"]) for i in preview["issues"]}
    assert {(3, "category"), (5, "area")} <= by_row
    assert any(i["row"] == 4 for i in preview["issues"])
    commit = submit(admin, ImportKind.FOOD_PLACES, content, "commit")
    assert commit.status_code == 422 and commit.json()["error"]["code"] == "import_invalid"
    assert commit.json()["error"]["details"]["counts"]["error"] == 3
    assert places_with_ref(db, t) == []  # the valid row 2 was not imported either


def test_duplicate_detection_against_existing_places(admin: Api, db: Session, t: str) -> None:
    manual = admin.post(
        "/admin/places",
        json={
            "name": f"Import place 1 {t}",
            "category_slug": "canteen",
            "area_slug": "tsc",
            "data_source": "admin_entered",
        },
    ).json()
    preview = submit(
        admin, ImportKind.FOOD_PLACES, csv_text(ImportKind.FOOD_PLACES, [place(t, 1)])
    ).json()
    assert not preview["valid"]
    assert "Possible duplicate" in preview["issues"][0]["message"]
    # Linking the existing record to the dataset ref turns it into an update.
    admin.patch(f"/admin/places/{manual['id']}", json={"external_ref": f"{t}-P1"})
    linked = submit(
        admin, ImportKind.FOOD_PLACES, csv_text(ImportKind.FOOD_PLACES, [place(t, 1)])
    ).json()
    assert linked["valid"] and linked["counts"]["update"] == 1


def test_transaction_rolls_back_on_unexpected_failure(
    admin: Api, db: Session, t: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    original = import_service._plan_places
    calls = {"n": 0}

    def exploding(*args: Any, **kwargs: Any) -> Any:
        plans, issues = original(*args, **kwargs)

        def boom(_batch: uuid.UUID) -> None:
            raise RuntimeError("simulated failure mid-import")

        calls["n"] += 1
        plans[-1].apply = boom  # first rows apply, last one fails
        return plans, issues

    monkeypatch.setattr(import_service, "_plan_places", exploding)
    monkeypatch.setitem(import_service.PLANNERS, ImportKind.FOOD_PLACES, exploding)
    content = csv_text(ImportKind.FOOD_PLACES, [place(t, 1), place(t, 2), place(t, 3)])
    with pytest.raises(RuntimeError):
        submit(admin, ImportKind.FOOD_PLACES, content, "commit")
    assert calls["n"] == 1
    assert places_with_ref(db, t) == []
    assert (
        db.execute(
            select(ImportBatch).where(
                ImportBatch.content_sha256
                == parse_file(ImportKind.FOOD_PLACES, content, max_bytes=10**6, max_rows=100).sha256
            )
        ).scalar_one_or_none()
        is None
    )


def test_menu_import_prices_unknowns_and_history(admin: Api, api: Api, db: Session, t: str) -> None:
    submit(admin, ImportKind.FOOD_PLACES, csv_text(ImportKind.FOOD_PLACES, [place(t, 1)]), "commit")
    menu = csv_text(
        ImportKind.MENU_ITEMS,
        [
            item(t, "M1", "Khichuri", "60"),
            item(t, "M2", "Mystery curry"),  # unknown price
            item(t, "M3", "Dal", "30", is_vegetarian="yes", dietary_source="owner_submitted"),
            item(t, "M4", "Cola", "25", data_source="student_submitted"),
        ],
    )
    result = submit(admin, ImportKind.MENU_ITEMS, menu, "commit").json()
    assert result["counts"]["create"] == 4
    slug = places_with_ref(db, t)[0].slug
    public = {i["name"]: i for i in api.get(f"/places/{slug}/menu").json()["items"]}
    assert public["Mystery curry"]["price_bdt"] is None
    assert public["Mystery curry"]["price_status"] == "unknown"
    assert public["Khichuri"]["price_status"] == "verified"  # seen first-hand (field_survey)
    assert public["Cola"]["price_status"] == "unverified"
    assert (
        public["Dal"]["is_vegetarian"] is True
        and public["Dal"]["dietary_info_source"] == "owner_submitted"
    )

    # A later file: new price observation; blank price does NOT erase the known price.
    later = csv_text(
        ImportKind.MENU_ITEMS,
        [
            item(t, "M1", "Khichuri", "65", price_observed_at="2026-11-25T12:00"),
            item(t, "M3", "Dal", "", is_vegetarian="yes", dietary_source="owner_submitted"),
        ],
    )
    update = submit(admin, ImportKind.MENU_ITEMS, later, "commit").json()
    assert update["counts"] == {"create": 0, "update": 1, "unchanged": 1, "error": 0}
    public = {i["name"]: i for i in api.get(f"/places/{slug}/menu").json()["items"]}
    assert public["Khichuri"]["price_bdt"] == 65 and public["Dal"]["price_bdt"] == 30
    khichuri = (
        db.execute(
            select(MenuItem).where(MenuItem.external_ref == "M1", MenuItem.name == "Khichuri")
        )
        .scalars()
        .first()
    )
    assert khichuri is not None
    history = admin.get(f"/admin/menu-items/{khichuri.id}/prices").json()
    assert [h["price_bdt"] for h in history] == [65, 60]


def test_menu_import_reference_errors(admin: Api, t: str) -> None:
    submit(admin, ImportKind.FOOD_PLACES, csv_text(ImportKind.FOOD_PLACES, [place(t, 1)]), "commit")
    content = csv_text(
        ImportKind.MENU_ITEMS,
        [
            item(t, "M1", "Tea", "10", place_ref=f"{t}-NOPE"),
            item(t, "M2", "Tea", "10"),
            item(t, "M3", "tea", "12"),
            item(t, "M4", "Biryani", "120", meal_category="pizza"),
        ],
    )
    report = submit(admin, ImportKind.MENU_ITEMS, content).json()
    columns = {(i["row"], i["column"]) for i in report["issues"]}
    assert {(2, "place_ref"), (4, "item_name"), (5, "meal_category")} <= columns


def test_observations_import_is_immutable(admin: Api, api: Api, db: Session, t: str) -> None:
    submit(admin, ImportKind.FOOD_PLACES, csv_text(ImportKind.FOOD_PLACES, [place(t, 1)]), "commit")
    row = {
        "observation_ref": f"{t}-O1",
        "place_ref": f"{t}-P1",
        "observed_at": "2026-11-20",
        "collector_code": "C01",
        "hygiene_rating": "4",
        "data_source": "field_survey",
    }
    content = csv_text(ImportKind.FIELD_OBSERVATIONS, [row])
    assert submit(admin, ImportKind.FIELD_OBSERVATIONS, content, "commit").json()["committed"]
    changed = csv_text(ImportKind.FIELD_OBSERVATIONS, [{**row, "hygiene_rating": "5"}])
    report = submit(admin, ImportKind.FIELD_OBSERVATIONS, changed).json()
    assert not report["valid"] and "immutable" in report["issues"][0]["message"]
    count = db.execute(
        select(func.count())
        .select_from(FieldObservation)
        .where(FieldObservation.external_ref == f"{t}-O1")
    ).scalar()
    assert count == 1
    slug = places_with_ref(db, t)[0].slug
    assert api.get(f"/places/{slug}").json()["observations"]["hygiene_rating_mean"] == 4.0


def test_area_import_and_validation(admin: Api, api: Api, t: str) -> None:
    slug = f"area-{t.lower()}"
    rows = [
        {
            "area_slug": slug,
            "name": f"Area {t}",
            "kind": "landmark",
            "latitude": "23.7330",
            "coordinate_method": "gps_device",
            "longitude": "90.3950",
            "data_source": "field_survey",
            "collected_at": "2026-11-20",
        }
    ]
    assert submit(
        admin, ImportKind.CAMPUS_AREAS, csv_text(ImportKind.CAMPUS_AREAS, rows), "commit"
    ).json()["committed"]
    area = next(a for a in api.get("/areas").json() if a["slug"] == slug)
    assert area["latitude"] == pytest.approx(23.733)
    bad = [{**rows[0], "area_slug": f"x-{slug}", "name": f"Other {t}", "academic_unit": "NOPE"}]
    report = submit(admin, ImportKind.CAMPUS_AREAS, csv_text(ImportKind.CAMPUS_AREAS, bad)).json()
    assert any(i["column"] == "academic_unit" for i in report["issues"])


def test_import_request_limits(admin: Api) -> None:
    bad_name = submit(admin, ImportKind.FOOD_PLACES, "x", filename="../../etc/passwd")
    assert bad_name.status_code == 422
    header = ",".join(SPECS[ImportKind.FOOD_PLACES].column_names)
    huge = header + "\n" + ("x" * 1_100_000)
    report = submit(admin, ImportKind.FOOD_PLACES, huge).json()
    assert not report["valid"] and "bytes" in report["issues"][0]["message"]
    template = admin.get("/admin/imports/templates/menu_items")
    assert template.text.startswith("place_ref,item_ref,item_name")
    listed = admin.get("/admin/imports").json()
    assert listed["limit"] == 20 and isinstance(listed["items"], list)
