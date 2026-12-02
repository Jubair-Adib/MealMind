"""Column specifications for the dataset CSV templates (single source of truth).

The CSV templates in `data/templates/` and the data dictionary in `docs/DATA_COLLECTION.md`
must match these specs (enforced by tests).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from mealmind_api.db.enums import AreaKind, DataSource, ImportKind, PlaceStatus

CellType = Literal[
    "line",
    "text",
    "slug",
    "ref",
    "price",
    "rating",
    "latitude",
    "longitude",
    "bool",
    "datetime",
    "enum",
    "phone",
    "collector",
    "short_name",
    "accuracy",
]

# Values accepted in the CSV `data_source` column. `synthetic_seed` is only for files in
# data/synthetic/; a file must not mix synthetic and real rows.
IMPORT_DATA_SOURCES = tuple(d.value for d in DataSource)
# "unspecified" exists only for legacy rows and cannot be imported.
COORDINATE_METHODS = (
    "gps_phone",
    "gps_device",
    "surveyed_other",
    "external_reference",
    "synthetic",
)
ACCURACY_WARNING_M = 30


@dataclass(frozen=True)
class Column:
    name: str
    type: CellType
    required: bool
    description: str
    max_length: int | None = None
    choices: tuple[str, ...] = ()


@dataclass(frozen=True)
class KindSpec:
    kind: ImportKind
    template: str
    key: tuple[str, ...]
    columns: tuple[Column, ...]
    description: str

    @property
    def column_names(self) -> tuple[str, ...]:
        return tuple(c.name for c in self.columns)


_COORD_METHOD = Column(
    "coordinate_method",
    "enum",
    False,
    "How the coordinates were taken: gps_phone, gps_device, surveyed_other (synthetic only "
    "for synthetic_seed rows). Required when latitude/longitude are filled.",
    choices=COORDINATE_METHODS,
)
_COORD_ACCURACY = Column(
    "coordinate_accuracy_m",
    "accuracy",
    False,
    f"GPS accuracy radius shown by the device, whole meters (1-500); > {ACCURACY_WARNING_M} m "
    "gets a warning.",
)
_SOURCE = Column(
    "data_source",
    "enum",
    True,
    "How the record was obtained: " + ", ".join(IMPORT_DATA_SOURCES) + ".",
    choices=IMPORT_DATA_SOURCES,
)
_COLLECTED = Column(
    "collected_at",
    "datetime",
    True,
    "When the data was collected (YYYY-MM-DD or ISO 8601; no timezone = Asia/Dhaka).",
)

SPECS: dict[ImportKind, KindSpec] = {
    ImportKind.CAMPUS_AREAS: KindSpec(
        ImportKind.CAMPUS_AREAS,
        "campus_areas.csv",
        ("area_slug",),
        (
            Column("area_slug", "slug", True, "Stable lowercase id, e.g. nilkhet.", 64),
            Column("name", "line", True, "Display name.", 120),
            Column("kind", "enum", True, "Area type.", choices=tuple(k.value for k in AreaKind)),
            Column("latitude", "latitude", False, "WGS84 decimal degrees (e.g. 23.7340)."),
            Column("longitude", "longitude", False, "WGS84 decimal degrees (e.g. 90.3920)."),
            _COORD_METHOD,
            _COORD_ACCURACY,
            Column("description", "line", False, "Short description.", 300),
            Column(
                "academic_unit",
                "short_name",
                False,
                "Short name of the linked department/institute (kind=department).",
                32,
            ),
            Column(
                "residential_hall",
                "short_name",
                False,
                "Short name of the linked hall (kind=residential_hall).",
                32,
            ),
            _SOURCE,
            _COLLECTED,
            Column("collector_code", "collector", False, "Pseudonymous collector code."),
        ),
        "Named campus areas used for manual location selection.",
    ),
    ImportKind.FOOD_PLACES: KindSpec(
        ImportKind.FOOD_PLACES,
        "food_places.csv",
        ("place_ref",),
        (
            Column(
                "place_ref", "ref", True, "Stable unique id from your dataset, e.g. FP-0001.", 64
            ),
            Column("name", "line", True, "Name as displayed at the place.", 160),
            Column(
                "category",
                "slug",
                True,
                "Place type: canteen, hall-dining, restaurant, cafe, tong-shop, street-food.",
                64,
            ),
            Column("area", "slug", False, "Campus area slug, e.g. tsc, nilkhet.", 64),
            Column("address", "line", False, "Landmark-based address.", 300),
            Column("latitude", "latitude", False, "WGS84 decimal degrees, measured on site."),
            Column("longitude", "longitude", False, "WGS84 decimal degrees, measured on site."),
            _COORD_METHOD,
            _COORD_ACCURACY,
            Column("opening_hours", "line", False, "As observed, e.g. 'Sat-Thu 8:00-22:00'.", 300),
            Column(
                "contact_phone", "phone", False, "Public business phone only (with consent).", 32
            ),
            Column(
                "operational_status",
                "enum",
                True,
                "Operational status.",
                choices=tuple(st.value for st in PlaceStatus),
            ),
            Column("description", "text", False, "Neutral description (no ratings).", 2000),
            _SOURCE,
            Column("source_note", "line", False, "Free-text provenance note.", 500),
            _COLLECTED,
            Column("collector_code", "collector", False, "Pseudonymous collector code."),
            Column(
                "verified",
                "bool",
                True,
                "yes only if a team member confirmed the details on site (data_source "
                "field_survey) or the owner confirmed them (owner_submitted).",
            ),
            Column("publish", "bool", True, "yes to make the place publicly visible."),
        ),
        "Food-place metadata.",
    ),
    ImportKind.MENU_ITEMS: KindSpec(
        ImportKind.MENU_ITEMS,
        "menu_items.csv",
        ("place_ref", "item_ref"),
        (
            Column("place_ref", "ref", True, "place_ref of an imported food place.", 64),
            Column("item_ref", "ref", True, "Item id, unique within the place, e.g. M-001.", 64),
            Column("item_name", "line", True, "Item name as written on the menu.", 160),
            Column(
                "meal_category",
                "slug",
                False,
                "breakfast, rice-meals, snacks, fast-food, beverages, sweets-desserts.",
                64,
            ),
            Column("description", "line", False, "Portion/ingredients as stated.", 500),
            Column(
                "price_bdt", "price", False, "Whole taka. Leave EMPTY if unknown — never guess."
            ),
            Column(
                "price_observed_at",
                "datetime",
                False,
                "When the price was seen (required when price_bdt is set).",
            ),
            Column("available", "bool", True, "yes if currently sold."),
            Column("is_vegetarian", "bool", False, "yes/no; EMPTY if unknown."),
            Column("dietary_notes", "line", False, "e.g. 'contains egg' (as stated).", 300),
            Column(
                "dietary_source",
                "enum",
                False,
                "Who stated the dietary info (required if is_vegetarian or dietary_notes).",
                choices=IMPORT_DATA_SOURCES,
            ),
            _SOURCE,
            _COLLECTED,
            Column("collector_code", "collector", False, "Pseudonymous collector code."),
        ),
        "Menu items and observed prices (each priced row is a price observation).",
    ),
    ImportKind.FIELD_OBSERVATIONS: KindSpec(
        ImportKind.FIELD_OBSERVATIONS,
        "field_observations.csv",
        ("observation_ref",),
        (
            Column("observation_ref", "ref", True, "Unique id, e.g. OBS-2026-0001.", 64),
            Column("place_ref", "ref", True, "place_ref of an imported food place.", 64),
            Column("observed_at", "datetime", True, "When the visit took place."),
            Column("collector_code", "collector", True, "Pseudonymous collector code."),
            Column(
                "hygiene_rating",
                "rating",
                False,
                "1-5 using the checklist rubric in docs/DATA_COLLECTION.md; EMPTY if not assessed.",
            ),
            Column("environment_rating", "rating", False, "1-5 rubric; EMPTY if not assessed."),
            Column("handwashing_available", "bool", False, "yes/no/EMPTY."),
            Column("drinking_water_visible", "bool", False, "yes/no/EMPTY."),
            Column("seating_available", "bool", False, "yes/no/EMPTY."),
            Column("shaded_or_indoor", "bool", False, "yes/no/EMPTY."),
            Column("notes", "text", False, "Factual notes; no names or photos of people.", 1000),
            _SOURCE,
        ),
        "Structured on-site observations by the data team (not student ratings).",
    ),
}


def template_csv(kind: ImportKind) -> str:
    return ",".join(SPECS[kind].column_names) + "\n"
