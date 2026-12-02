"""Structural CSV validation (no database)."""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from mealmind_api.db.enums import ImportKind
from mealmind_api.modules.data_import.parsing import parse_cell, parse_datetime, parse_file
from mealmind_api.modules.data_import.spec import SPECS, Column, template_csv

REPO = Path(__file__).resolve().parents[3]
PLACE_HEADER = ",".join(SPECS[ImportKind.FOOD_PLACES].column_names)
MENU_HEADER = ",".join(SPECS[ImportKind.MENU_ITEMS].column_names)


def place_row(**overrides: str) -> str:
    values = {
        "place_ref": "FP-1",
        "name": "Test Canteen",
        "category": "canteen",
        "area": "tsc",
        "address": "",
        "latitude": "23.7320",
        "coordinate_method": "gps_phone",
        "coordinate_accuracy_m": "8",
        "longitude": "90.3950",
        "opening_hours": "",
        "contact_phone": "",
        "operational_status": "active",
        "description": "",
        "data_source": "field_survey",
        "source_note": "",
        "collected_at": "2026-11-20",
        "collector_code": "C01",
        "verified": "yes",
        "publish": "no",
    }
    values.update(overrides)
    return ",".join(values[c] for c in SPECS[ImportKind.FOOD_PLACES].column_names)


def parse(kind: ImportKind, text: str, max_bytes: int = 1_000_000, max_rows: int = 100):  # type: ignore[no-untyped-def]
    return parse_file(kind, text, max_bytes=max_bytes, max_rows=max_rows)


def messages(parsed) -> list[str]:  # type: ignore[no-untyped-def]
    return [f"{i.row}:{i.column}:{i.message}" for i in parsed.errors]


@pytest.mark.parametrize("kind", list(ImportKind))
def test_template_files_match_the_spec(kind: ImportKind) -> None:
    template = REPO / "data" / "templates" / SPECS[kind].template
    assert template.read_text(encoding="utf-8") == template_csv(kind)


@pytest.mark.parametrize("kind", list(ImportKind))
def test_data_dictionary_documents_every_column(kind: ImportKind) -> None:
    guide = (REPO / "docs" / "DATA_COLLECTION.md").read_text(encoding="utf-8")
    for column in SPECS[kind].column_names:
        assert f"`{column}`" in guide, f"{kind.value}.{column} missing from DATA_COLLECTION.md"


def test_synthetic_fixtures_are_valid_and_marked_synthetic() -> None:
    for kind, name in (
        (ImportKind.FOOD_PLACES, "synthetic_food_places.csv"),
        (ImportKind.MENU_ITEMS, "synthetic_menu_items.csv"),
    ):
        parsed = parse(kind, (REPO / "data" / "synthetic" / name).read_text(encoding="utf-8"))
        assert parsed.valid, messages(parsed)
        assert parsed.is_synthetic
    places = (REPO / "data" / "synthetic" / "synthetic_food_places.csv").read_text()
    assert all("[DEV]" in line for line in places.splitlines()[1:])


def test_valid_place_row_is_typed() -> None:
    parsed = parse(ImportKind.FOOD_PLACES, f"﻿{PLACE_HEADER}\n{place_row()}\n")
    assert parsed.valid, messages(parsed)
    values = parsed.rows[0].values
    assert values["latitude"] == pytest.approx(23.732)
    assert values["verified"] is True and values["publish"] is False
    # Date-only means start of day in Asia/Dhaka (UTC+6).
    assert values["collected_at"] == datetime(2026, 11, 19, 18, 0, tzinfo=UTC)


@pytest.mark.parametrize(
    ("overrides", "column"),
    [
        ({"latitude": "abc"}, "latitude"),
        ({"latitude": "123"}, "latitude"),
        ({"latitude": ""}, "latitude"),  # longitude without latitude
        ({"category": "Fast Food!"}, "category"),
        ({"place_ref": "bad ref"}, "place_ref"),
        ({"operational_status": "open"}, "operational_status"),
        ({"verified": "maybe"}, "verified"),
        ({"collected_at": "2099-01-01"}, "collected_at"),
        ({"collected_at": "yesterday"}, "collected_at"),
        ({"contact_phone": "call me"}, "contact_phone"),
        ({"collector_code": "Rahim Uddin"}, "collector_code"),
        ({"name": ""}, "name"),
        ({"verified": "yes", "data_source": "student_submitted"}, "verified"),
    ],
)
def test_row_errors_are_reported_per_column(overrides: dict[str, str], column: str) -> None:
    parsed = parse(ImportKind.FOOD_PLACES, f"{PLACE_HEADER}\n{place_row(**overrides)}\n")
    assert not parsed.valid
    assert any(i.row == 2 and i.column == column for i in parsed.errors), messages(parsed)


def test_header_problems() -> None:
    missing = parse(ImportKind.FOOD_PLACES, "place_ref,name\nFP-1,X\n")
    assert any(i.column == "category" and "missing" in i.message for i in missing.errors)
    unknown = parse(ImportKind.FOOD_PLACES, PLACE_HEADER + ",rating\n" + place_row() + ",5\n")
    assert any(i.column == "rating" for i in unknown.errors)
    dup = parse(ImportKind.FOOD_PLACES, PLACE_HEADER + ",name\n" + place_row() + ",X\n")
    assert any("Duplicate column" in i.message for i in dup.errors)
    assert not parse(ImportKind.FOOD_PLACES, "").valid
    assert not parse(ImportKind.FOOD_PLACES, PLACE_HEADER + "\n").valid


def test_wrong_field_count_and_nul_bytes() -> None:
    short = parse(ImportKind.FOOD_PLACES, f"{PLACE_HEADER}\nFP-1,only,three\n")
    assert any("Expected" in i.message for i in short.errors)
    assert not parse(ImportKind.FOOD_PLACES, f"{PLACE_HEADER}\n{place_row()}\x00\n").valid


def test_duplicates_inside_the_file() -> None:
    text = f"{PLACE_HEADER}\n{place_row()}\n{place_row(name='Other')}\n"
    parsed = parse(ImportKind.FOOD_PLACES, text)
    assert {i.row for i in parsed.errors if "Duplicate place_ref" in i.message} == {2, 3}
    same_name = parse(
        ImportKind.FOOD_PLACES, f"{PLACE_HEADER}\n{place_row()}\n{place_row(place_ref='FP-2')}\n"
    )
    assert any("Possible duplicate" in i.message for i in same_name.errors)


def test_size_and_row_limits() -> None:
    body = f"{PLACE_HEADER}\n" + "\n".join(
        place_row(place_ref=f"FP-{i}", name=f"Place {i}") for i in range(5)
    )
    assert any(
        "limit is 3" in i.message for i in parse(ImportKind.FOOD_PLACES, body, max_rows=3).errors
    )
    assert any(
        "bytes" in i.message for i in parse(ImportKind.FOOD_PLACES, body, max_bytes=100).errors
    )


def test_synthetic_and_real_rows_cannot_mix() -> None:
    text = (
        f"{PLACE_HEADER}\n{place_row(verified='no')}\n"
        f"{
            place_row(
                place_ref='FP-2',
                name='B',
                data_source='synthetic_seed',
                verified='no',
                coordinate_method='synthetic',
            )
        }\n"
    )
    assert any("must not be mixed" in i.message for i in parse(ImportKind.FOOD_PLACES, text).errors)


def menu_row(**overrides: str) -> str:
    values = {
        "place_ref": "FP-1",
        "item_ref": "M-1",
        "item_name": "Khichuri",
        "meal_category": "",
        "description": "",
        "price_bdt": "60",
        "price_observed_at": "2026-11-20T13:00",
        "available": "yes",
        "is_vegetarian": "",
        "dietary_notes": "",
        "dietary_source": "",
        "data_source": "field_survey",
        "collected_at": "2026-11-20",
        "collector_code": "",
    }
    values.update(overrides)
    return ",".join(values[c] for c in SPECS[ImportKind.MENU_ITEMS].column_names)


@pytest.mark.parametrize(
    ("overrides", "column"),
    [
        ({"price_bdt": "-5"}, "price_bdt"),
        ({"price_bdt": "0"}, "price_bdt"),
        ({"price_bdt": "60.5"}, "price_bdt"),
        ({"price_bdt": "Tk 60"}, "price_bdt"),
        ({"price_bdt": "100001"}, "price_bdt"),
        ({"price_observed_at": ""}, "price_observed_at"),
        ({"price_bdt": "", "price_observed_at": "2026-11-20"}, "price_bdt"),
        ({"is_vegetarian": "yes"}, "dietary_source"),
        ({"dietary_notes": "contains egg"}, "dietary_source"),
        ({"available": ""}, "available"),
    ],
)
def test_menu_price_and_dietary_rules(overrides: dict[str, str], column: str) -> None:
    parsed = parse(ImportKind.MENU_ITEMS, f"{MENU_HEADER}\n{menu_row(**overrides)}\n")
    assert any(i.column == column for i in parsed.errors), messages(parsed)


def test_unknown_price_is_allowed() -> None:
    parsed = parse(
        ImportKind.MENU_ITEMS, f"{MENU_HEADER}\n{menu_row(price_bdt='', price_observed_at='')}\n"
    )
    assert parsed.valid and parsed.rows[0].values["price_bdt"] is None


def test_observation_needs_a_value() -> None:
    header = ",".join(SPECS[ImportKind.FIELD_OBSERVATIONS].column_names)
    empty = "OBS-1,FP-1,2026-11-20,C01,,,,,,,,field_survey"
    assert not parse(ImportKind.FIELD_OBSERVATIONS, f"{header}\n{empty}\n").valid
    rated = "OBS-1,FP-1,2026-11-20,C01,4,,,,,,,field_survey"
    assert parse(ImportKind.FIELD_OBSERVATIONS, f"{header}\n{rated}\n").valid


def test_datetime_parsing_rules() -> None:
    assert parse_datetime("2026-11-20T12:00:00+06:00") == datetime(2026, 11, 20, 6, tzinfo=UTC)
    assert parse_datetime("2026-11-20T12:00") == datetime(2026, 11, 20, 6, tzinfo=UTC)
    assert parse_datetime("2026-11-20T06:00:00Z") == datetime(2026, 11, 20, 6, tzinfo=UTC)
    with pytest.raises(ValueError, match="implausibly"):
        parse_datetime("2019-01-01")


def test_text_cells_reject_control_characters() -> None:
    with pytest.raises(ValueError, match="control"):
        parse_cell(Column("name", "line", True, ""), "Bad\x07name")


def test_oversized_request_bodies_are_rejected(client: TestClient) -> None:
    big = b"x" * 2_600_000
    response = client.post(
        "/api/v1/auth/login", content=big, headers={"Content-Type": "application/json"}
    )
    assert response.status_code == 413
    assert response.json()["error"]["code"] == "payload_too_large"
