"""OpenStreetMap -> food_places.csv draft (no network, no database)."""

from __future__ import annotations

from typing import Any

import pytest

from mealmind_api.db.enums import ImportKind
from mealmind_api.modules.data_import import osm
from mealmind_api.modules.data_import.parsing import parse_file

AREAS = [osm.Area("tsc", 23.73181, 90.396173), osm.Area("nilkhet", 23.732936, 90.386085)]


def _node(id_: int, lat: float, lon: float, **tags: str) -> dict[str, Any]:
    return {"type": "node", "id": id_, "lat": lat, "lon": lon, "tags": tags}


# Fictional names: the converter is tested on structure, not on real places.
RESPONSE: dict[str, Any] = {
    "osm3s": {"timestamp_osm_base": "2026-12-08T07:50:50Z"},
    "elements": [
        _node(1, 23.7319, 90.3962, amenity="restaurant", name="Test Biryani House",
              opening_hours="Sa-Th 10:00-22:00", **{"addr:street": "Test Road"}),
        _node(2, 23.7330, 90.3861, amenity="cafe", name="Test Coffee"),
        _node(3, 23.7320, 90.3931, amenity="fixme", name="Rokeya Hall, Test Canteen"),
        _node(4, 23.7321, 90.3932, amenity="fixme", name="Test Hall, Printing Shop"),
        _node(5, 23.7400, 90.4080, amenity="fast_food", name="Test Tong Stall"),
        _node(6, 23.7319, 90.3962, amenity="restaurant"),  # unnamed: skipped
        _node(7, 23.73191, 90.39621, amenity="restaurant", name="Test Biryani House"),  # duplicate
        _node(9, 23.7318, 90.3965, amenity="restaurant", name="Canteen"),  # generic name
        _node(10, 23.7340, 90.3960, amenity="fast_food", name="Test Biryani House"),  # 2nd branch
        _node(11, 23.7500, 90.4300, amenity="restaurant", name="Far Away Diner"),  # not near DU
        {"type": "way", "id": 8, "center": {"lat": 23.7335, "lon": 90.3866},
         "tags": {"amenity": "restaurant", "name": "পরীক্ষা", "name:en": "Test Way Diner"}},
    ],
}  # fmt: skip


def test_rows_copy_only_osm_facts_and_cite_the_licence() -> None:
    draft = osm.to_rows(RESPONSE, AREAS)
    rows = draft.rows
    by_ref = {r["place_ref"]: r for r in rows}
    assert set(by_ref) == {"OSM-n1", "OSM-n2", "OSM-n3", "OSM-w8"}
    assert sum(draft.skipped.values()) == 7
    assert by_ref["OSM-n1"]["category"] == "restaurant"
    assert by_ref["OSM-n2"]["category"] == "cafe"
    assert by_ref["OSM-n3"]["category"] == "hall-dining"
    assert by_ref["OSM-w8"]["name"] == "Test Way Diner"  # English name preferred
    assert by_ref["OSM-n1"]["area"] == "tsc"
    assert by_ref["OSM-n2"]["area"] == "nilkhet"
    assert by_ref["OSM-n1"]["opening_hours"] == "Sa-Th 10:00-22:00"
    assert by_ref["OSM-n1"]["address"] == "Test Road"
    assert "amenity=fixme" in by_ref["OSM-n3"]["source_note"]
    for row in rows:
        assert row["data_source"] == "public_record"
        assert row["coordinate_method"] == "external_reference"
        assert row["verified"] == "no"
        assert row["publish"] == "no"
        assert row["collected_at"] == "2026-12-08"
        assert "OpenStreetMap" in row["source_note"]
        assert "ODbL" in row["source_note"]
        assert row["description"] == ""  # never a rating or a judgement
        assert row["contact_phone"] == ""


def test_skipped_elements_are_counted_by_reason() -> None:
    skipped = osm.to_rows(RESPONSE, AREAS).skipped
    assert skipped == {
        "farther than 500 m from every DU area": 2,  # n5 and n11
        "generic name only (e.g. 'Canteen')": 1,
        "same name again in the same area (e.g. a second branch)": 1,
        "same name within 40 m (one place mapped twice)": 1,
        "unnamed, not a food place, or no point": 2,  # unnamed n6, printing shop n4
    }


def test_csv_passes_the_import_validator() -> None:
    content = osm.to_csv(osm.to_rows(RESPONSE, AREAS).rows)
    parsed = parse_file(ImportKind.FOOD_PLACES, content, max_bytes=1_000_000, max_rows=5000)
    assert parsed.errors == []
    assert len(parsed.rows) == 4
    assert not parsed.is_synthetic


def test_output_is_deterministic() -> None:
    shuffled = {**RESPONSE, "elements": list(reversed(RESPONSE["elements"]))}
    assert osm.to_csv(osm.to_rows(RESPONSE, AREAS).rows) == osm.to_csv(
        osm.to_rows(shuffled, AREAS).rows
    )


def test_a_response_without_a_data_timestamp_is_refused() -> None:
    with pytest.raises(ValueError, match="timestamp"):
        osm.to_rows({"elements": []}, AREAS)


def test_tong_names_become_tong_shops() -> None:
    assert osm.category_for({"amenity": "fast_food"}, "Test Tong Stall") == "tong-shop"


@pytest.mark.parametrize(
    ("tags", "expected"),
    [
        ({"amenity": "fixme"}, None),
        ({"amenity": "bank"}, None),
        ({"amenity": "restaurant"}, "restaurant"),
        ({"amenity": "food_court"}, "restaurant"),
    ],
)
def test_category_for(tags: dict[str, str], expected: str | None) -> None:
    assert osm.category_for(tags, "Some Place") == expected


def test_query_covers_the_du_box_and_food_amenities() -> None:
    query = osm.overpass_query()
    assert "23.715,90.375,23.745,90.410" in query
    assert "restaurant|cafe|fast_food|food_court" in query


def test_a_named_du_hall_sets_the_area_and_other_halls_are_left_out() -> None:
    areas = [*AREAS, osm.Area("hall-rokeya-hall", 23.732508, 90.394858)]
    response = {
        "osm3s": {"timestamp_osm_base": "2026-12-08T07:50:50Z"},
        "elements": [
            # Nearest area is tsc, but the name says Rokeya Hall (its English name Ruqayyah).
            _node(21, 23.7320, 90.3958, amenity="fixme", name="Ruqayyah Hall, Test Cabin ,"),
            _node(22, 23.7321, 90.3959, amenity="restaurant", name="Test Hall Canteen"),
            _node(23, 23.7322, 90.3960, amenity="restaurant", name="Hall Canteen II"),
        ],
    }
    draft = osm.to_rows(response, areas)
    assert [(r["name"], r["area"]) for r in draft.rows] == [
        ("Ruqayyah Hall, Test Cabin", "hall-rokeya-hall")
    ]
    assert draft.not_du == ["Test Hall Canteen"]
    assert draft.skipped["generic name only (e.g. 'Canteen')"] == 1


@pytest.mark.parametrize(
    ("name", "slug"),
    [
        ("Shahidullah Hall Canteen", "hall-dr-muhammad-shahidullah-hall"),
        ("Kabi Jasim Uddin Hall Canteen", "hall-kabi-jasimuddin-hall"),
        ("Shamsunnahar Hall Dining", "hall-shamsun-nahar-hall"),
        ("International Hall Canteen", "hall-sir-p-j-hartog-international-hall"),
        ("Bijou Ekattor Canteen", "hall-bijoy-ekattor-hall"),
        ("Ahsanullah Hall Canteen", None),  # BUET
        ("Test Biryani House", None),
    ],
)
def test_du_hall_in(name: str, slug: str | None) -> None:
    assert osm.du_hall_in(name) == slug


def test_clean_name_tidies_punctuation_only() -> None:
    assert (
        osm.clean_name("Ruqayyah Hall, Boshonto Cabin , Canteen & Dinning,")
        == "Ruqayyah Hall, Boshonto Cabin, Canteen & Dining"
    )
    assert osm.clean_name("  Test   Cafe ") == "Test Cafe"


def test_review_decisions_exclude_publish_and_never_verify() -> None:
    rows = osm.to_rows(RESPONSE, AREAS).rows
    decisions = osm.read_decisions(
        "place_ref,decision,area,note\n"
        "OSM-n1,exclude,,duplicate\n"
        "OSM-n2,keep_unpublished,,check on site\n"
        "OSM-n3,publish,nilkhet,area fixed\n"
    )
    reviewed = {r["place_ref"]: r for r in osm.apply_review(rows, decisions, "publish")}
    assert "OSM-n1" not in reviewed
    assert reviewed["OSM-n2"]["publish"] == "no"
    assert reviewed["OSM-n3"]["publish"] == "yes"
    assert reviewed["OSM-n3"]["area"] == "nilkhet"
    assert reviewed["OSM-w8"]["publish"] == "yes"  # the default
    assert all(r["verified"] == "no" for r in reviewed.values())
    with pytest.raises(ValueError, match="unknown decision"):
        osm.apply_review(rows, {"OSM-n1": ("verify", "")}, "publish")


@pytest.mark.parametrize(
    ("raw", "clean"),
    [
        ("Al-Test Juice Bar ~ Test Bazar, near test, Dhaka", "Al-Test Juice Bar"),
        ("Test Hotel & Restaurant, Test Rd, Dhaka", "Test Hotel & Restaurant"),
    ],
)
def test_clean_name_drops_address_tails(raw: str, clean: str) -> None:
    assert osm.clean_name(raw) == clean


def test_buet_and_bangla_canteen_names() -> None:
    assert osm.category_for({"amenity": "restaurant"}, "চারুকলা ক্যানটিন") == "canteen"
    assert osm.category_for({"amenity": "restaurant"}, "Test Cafeteria") == "canteen"
    response = {
        "osm3s": {"timestamp_osm_base": "2026-12-08T07:50:50Z"},
        "elements": [_node(31, 23.7319, 90.3962, amenity="restaurant", name="BUET Test Cafe")],
    }
    assert osm.to_rows(response, AREAS).not_du == ["BUET Test Cafe"]


def test_review_decisions_exclude_publish_and_keep_rows_unverified() -> None:
    rows = osm.to_rows(RESPONSE, AREAS).rows
    decisions = osm.read_decisions(
        "place_ref,decision,area,note\n"
        "OSM-n1,exclude,,duplicate\n"
        "OSM-n2,keep_unpublished,,check on site\n"
        "OSM-n3,publish,hall-rokeya-hall,\n"
    )
    reviewed = {r["place_ref"]: r for r in osm.apply_review(rows, decisions, "publish")}
    assert "OSM-n1" not in reviewed
    assert reviewed["OSM-n2"]["publish"] == "no"
    assert reviewed["OSM-n3"]["publish"] == "yes"
    assert reviewed["OSM-n3"]["area"] == "hall-rokeya-hall"
    assert reviewed["OSM-w8"]["publish"] == "yes"  # default
    assert all(r["verified"] == "no" for r in reviewed.values())
    with pytest.raises(ValueError, match="unknown decision"):
        osm.apply_review(rows, {"OSM-n1": ("approve", "")}, "publish")
