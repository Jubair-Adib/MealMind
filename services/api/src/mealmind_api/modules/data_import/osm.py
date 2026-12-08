"""Draft a `food_places.csv` import file from OpenStreetMap (names and points only).

    make osm-food-places            # one Overpass request -> data/processed/osm/ (git-ignored)

The output is a *draft for human review*, never an automatic import:

* Only what OpenStreetMap states is copied: name, point, address and opening hours. No rating,
  review, hygiene value, menu or price is created; those come only from students and field
  work. Rows are `data_source = public_record`, `coordinate_method = external_reference`,
  `verified = no`, `publish = no`, and cite the OSM element and the ODbL in `source_note`.
* The administrator checks every row (OSM points can be outdated or misplaced), then uploads
  the file through the admin import preview.
* One request per run, with a generic User-Agent, following the Overpass usage policy. The app
  itself never queries OpenStreetMap.

Map data © OpenStreetMap contributors, available under the Open Database License (ODbL).
"""

from __future__ import annotations

import csv
import io
import json
import math
import re
import urllib.parse
import urllib.request
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from typing import Any

from mealmind_api.db.enums import ImportKind
from mealmind_api.modules.assistant.parser import AREA_ALIASES
from mealmind_api.modules.data_import.spec import SPECS

OVERPASS_URL = "https://overpass-api.de/api/interpreter"
USER_AGENT = "MealMind-reference-lookup/1.0"
ODBL = "© OpenStreetMap contributors (ODbL)"
# south, west, north, east: University of Dhaka campus and its neighbourhoods (WGS84).
DU_BBOX = (23.715, 90.375, 23.745, 90.410)
# A place gets the nearest named campus area within this distance; otherwise none.
AREA_MAX_M = 500.0
# Two points with the same name this close are one place (e.g. a canteen's entrance and hall).
DUPLICATE_M = 40.0

FOOD_AMENITIES = ("restaurant", "cafe", "fast_food", "food_court")
# Some DU canteens are mapped only as rough `amenity=fixme` notes; keep those whose name says
# they serve food, and skip shops, guest rooms or washrooms mapped the same way.
_FOODISH = re.compile(
    r"canteen|cafeteria|cabin|dining|restaurant|cafe|café|tea stall|tong|hotel|ক্যানটিন|ক্যান্টিন",
    re.I,
)
_CANTEEN = re.compile(r"canteen|cafeteria|cabin|dining|ক্যানটিন|ক্যান্টিন", re.I)
# Places of the neighbouring BUET campus are not DU places.
_NOT_DU_CAMPUS = re.compile(r"\bBUET\b", re.I)
_HALL = re.compile(r"\bhall\b|হল", re.I)
# A bare type word does not identify a place for students ("Canteen" twice in one area).
GENERIC_NAMES = frozenset(
    {
        "canteen", "cafe", "café", "cafeteria", "restaurant", "hotel", "tea stall", "dining",
        "food court", "খাবারের হোটেল",
    }
)  # fmt: skip
_TONG = re.compile(r"\btong\b|tea stall|\bcha\b|টং", re.I)
# "Hall Canteen", "Hall Dining II": no hall named, so students cannot tell which one it is.
_UNNAMED_HALL_PLACE = re.compile(r"^hall (canteen|dining)( [ivx\d]+)?$", re.I)

# DU hall names as they appear on OpenStreetMap, by campus-area slug: the assistant's hall
# aliases plus spellings seen in OSM names. A name that mentions a hall gets that hall's area
# (when the hall has a point); a name that mentions a hall NOT in this list (for example a
# BUET hall next to DU) is left out, because MealMind lists DU places only.
HALL_ALIASES: dict[str, tuple[str, ...]] = {
    slug: aliases for slug, aliases in AREA_ALIASES.items() if slug.startswith("hall-")
}
for _slug, _extra in {
    "hall-bijoy-ekattor-hall": ("bijou ekattor",),
    "hall-sir-p-j-hartog-international-hall": ("international hall",),
    "hall-shamsun-nahar-hall": ("shamsunnahar",),
    "hall-kabi-sufia-kamal-hall": ("sufia kamal",),
    "hall-bangladesh-kuwait-maitree-hall": ("kuwait maitree",),
    "hall-muktijoddha-ziaur-rahman-hall": ("ziaur rahman",),
}.items():
    HALL_ALIASES[_slug] = (*HALL_ALIASES.get(_slug, ()), *_extra)


@dataclass(frozen=True)
class Area:
    slug: str
    latitude: float
    longitude: float


def overpass_query(bbox: tuple[float, float, float, float] = DU_BBOX) -> str:
    box = ",".join(f"{v:.3f}" for v in bbox)
    amenities = "|".join(FOOD_AMENITIES)
    return (
        "[out:json][timeout:60];("
        f'nwr["amenity"~"^({amenities})$"]["name"]({box});'
        f'nwr["amenity"="fixme"]["name"]({box});'
        ");out center tags;"
    )


def fetch(query: str, *, url: str = OVERPASS_URL, timeout: float = 90.0) -> dict[str, Any]:
    """One POST to the Overpass API (the only network call in this module)."""
    body = urllib.parse.urlencode({"data": query}).encode()
    request = urllib.request.Request(url, data=body, headers={"User-Agent": USER_AGENT})  # noqa: S310
    with urllib.request.urlopen(request, timeout=timeout) as response:  # noqa: S310
        data: dict[str, Any] = json.load(response)
    return data


def distance_m(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Great-circle distance in meters (haversine, mean Earth radius)."""
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = p2 - p1, math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * 6_371_008.8 * math.asin(math.sqrt(a))


def category_for(tags: Mapping[str, str], name: str) -> str | None:
    """Map OSM tags to a MealMind place category; None = not a food place."""
    amenity = tags.get("amenity", "")
    if amenity == "fixme" and not _FOODISH.search(name):
        return None
    if amenity not in (*FOOD_AMENITIES, "fixme"):
        return None
    if _TONG.search(name):
        return "tong-shop"
    if _CANTEEN.search(name):
        return "hall-dining" if _HALL.search(name) else "canteen"
    if amenity == "cafe":
        return "cafe"
    return "restaurant"


def display_name(tags: Mapping[str, str]) -> str:
    """The English name when OSM has one (the app's UI is English), else the main name."""
    return " ".join((tags.get("name:en") or tags.get("name") or "").split())


def nearest_area(lat: float, lon: float, areas: Iterable[Area]) -> str:
    best = min(areas, key=lambda a: distance_m(lat, lon, a.latitude, a.longitude), default=None)
    if best is None or distance_m(lat, lon, best.latitude, best.longitude) > AREA_MAX_M:
        return ""
    return best.slug


def _compact(text: str) -> str:
    return re.sub(r"[^0-9a-z\u0980-\u09ff]", "", text.casefold())


def du_hall_in(name: str) -> str | None:
    """The DU hall (campus-area slug) a place name refers to, if any."""
    lowered = " ".join(re.sub(r"[^\w\u0980-\u09ff]+", " ", name.casefold()).split())
    compact = _compact(name)
    for slug, aliases in sorted(HALL_ALIASES.items()):
        for alias in aliases:
            if re.search(rf"(?<!\w){re.escape(alias.casefold())}(?!\w)", lowered):
                return slug
            if len(_compact(alias)) >= 8 and _compact(alias) in compact:
                return slug
    return None


def clean_name(name: str) -> str:
    """Tidy punctuation and spacing in an OSM name (the words themselves are kept as mapped)."""
    name = " ".join(name.split())
    # "Name ~ Street, near X, Dhaka" or "Name, Some Rd, Dhaka": keep the name only.
    name = re.sub(r"\s+~\s+.*$", "", name)
    name = re.sub(r",\s*[^,]*\b(?:Rd|Road)\b[^,]*,\s*Dhaka$", "", name, flags=re.I)
    name = re.sub(r"\s+([,;:])", r"\1", name)
    name = re.sub(r"([,;:])(?=\S)", r"\1 ", name)
    name = re.sub(r"\bDinning\b", "Dining", name)  # the one spelling slip seen in DU OSM names
    return name.strip(" ,;:-")


def _address(tags: Mapping[str, str]) -> str:
    parts = [tags.get(k, "") for k in ("addr:housenumber", "addr:street", "addr:city")]
    return ", ".join(p.strip() for p in parts if p.strip())[:300]


@dataclass
class Draft:
    rows: list[dict[str, str]]
    # Reason -> count of OSM elements left out of the draft.
    skipped: dict[str, int]
    # Names of places left out because they name a hall that is not a DU hall (for review).
    not_du: list[str]


def to_rows(data: Mapping[str, Any], areas: Iterable[Area]) -> Draft:
    """Convert an Overpass JSON response into `food_places.csv` rows (deterministic order).

    Kept: named food places within AREA_MAX_M of a DU campus area or hall (MealMind is
    DU-focused). Skipped and counted: unnamed or non-food elements, places farther away,
    bare generic names, and repeats of a name already kept in the same area.
    """
    area_list = list(areas)
    area_slugs = {a.slug for a in area_list}
    skipped: dict[str, int] = {}
    not_du: list[str] = []

    def skip(reason: str) -> None:
        skipped[reason] = skipped.get(reason, 0) + 1

    timestamp = str(data.get("osm3s", {}).get("timestamp_osm_base", ""))
    collected = timestamp[:10]
    if not collected:
        raise ValueError("The Overpass response has no data timestamp (osm3s.timestamp_osm_base).")
    rows: list[dict[str, str]] = []
    kept: list[tuple[str, float, float]] = []
    names_in_area: set[tuple[str, str]] = set()
    elements = sorted(data.get("elements", []), key=lambda e: (e.get("type", ""), e.get("id", 0)))
    for element in elements:
        tags: Mapping[str, str] = element.get("tags", {})
        name = clean_name(display_name(tags))[:160]
        category = category_for(tags, name) if name else None
        point = element.get("center") or element
        lat, lon = point.get("lat"), point.get("lon")
        if category is None or lat is None or lon is None:
            skip("unnamed, not a food place, or no point")
            continue
        lat, lon = round(float(lat), 6), round(float(lon), 6)
        key = name.casefold()
        if key in GENERIC_NAMES or _UNNAMED_HALL_PLACE.match(name):
            skip("generic name only (e.g. 'Canteen')")
            continue
        if any(
            k == key and distance_m(lat, lon, klat, klon) <= DUPLICATE_M for k, klat, klon in kept
        ):
            skip(f"same name within {DUPLICATE_M:.0f} m (one place mapped twice)")
            continue
        area = nearest_area(lat, lon, area_list)
        if not area:
            skip(f"farther than {AREA_MAX_M:.0f} m from every DU area")
            continue
        hall = du_hall_in(name)
        if (hall is None and _HALL.search(name)) or _NOT_DU_CAMPUS.search(name):
            skip("names a hall or campus that is not DU (e.g. BUET)")
            not_du.append(name)
            continue
        if hall in area_slugs:
            area = hall
        if (key, area) in names_in_area:
            skip("same name again in the same area (e.g. a second branch)")
            continue
        kept.append((key, lat, lon))
        names_in_area.add((key, area))
        kind = element["type"]
        rough = ""
        if tags.get("amenity") == "fixme":
            rough = " Mapped as amenity=fixme: check name and point."
        rows.append(
            {
                "place_ref": f"OSM-{kind[0]}{element['id']}",
                "name": name,
                "category": category,
                "area": area,
                "address": _address(tags),
                "latitude": f"{lat:.6f}",
                "longitude": f"{lon:.6f}",
                "coordinate_method": "external_reference",
                "coordinate_accuracy_m": "",
                "opening_hours": " ".join(tags.get("opening_hours", "").split())[:300],
                "contact_phone": "",
                "operational_status": "active",
                "description": "",
                "data_source": "public_record",
                "source_note": (
                    f"OpenStreetMap {kind} {element['id']} (amenity={tags.get('amenity')}), "
                    f"data {timestamp}; {ODBL}.{rough}"
                )[:500],
                "collected_at": collected,
                "collector_code": "",
                "verified": "no",
                "publish": "no",
            }
        )
    return Draft(rows, dict(sorted(skipped.items())), sorted(not_du))


REVIEW_DECISIONS = ("publish", "keep_unpublished", "exclude")


def apply_review(
    rows: Iterable[Mapping[str, str]], decisions: Mapping[str, tuple[str, str]], default: str
) -> list[dict[str, str]]:
    """Apply a reviewer's decisions to draft rows.

    ``decisions`` maps place_ref -> (decision, area override or ""). Rows without a decision get
    ``default``. ``exclude`` drops the row, ``publish`` sets publish=yes; ``verified`` stays no
    (only an on-site check or the owner can verify a place).
    """
    for ref, (decision, _area) in decisions.items():
        if decision not in REVIEW_DECISIONS:
            raise ValueError(f"{ref}: unknown decision {decision!r}")
    if default not in REVIEW_DECISIONS:
        raise ValueError(f"unknown default decision {default!r}")
    out: list[dict[str, str]] = []
    for row in rows:
        decision, area = decisions.get(row["place_ref"], (default, ""))
        if decision == "exclude":
            continue
        reviewed = dict(row)
        reviewed["publish"] = "yes" if decision == "publish" else "no"
        reviewed["verified"] = "no"
        if area:
            reviewed["area"] = area
        out.append(reviewed)
    return out


def read_decisions(content: str) -> dict[str, tuple[str, str]]:
    """Read a review file with columns place_ref, decision, area (optional), note."""
    reader = csv.DictReader(io.StringIO(content))
    return {
        r["place_ref"].strip(): (r["decision"].strip(), (r.get("area") or "").strip())
        for r in reader
        if r.get("place_ref", "").strip()
    }


def to_csv(rows: Iterable[Mapping[str, str]]) -> str:
    columns = SPECS[ImportKind.FOOD_PLACES].column_names
    out = io.StringIO(newline="")
    writer = csv.DictWriter(out, fieldnames=columns, lineterminator="\n")
    writer.writeheader()
    for row in rows:
        writer.writerow({c: row.get(c, "") for c in columns})
    return out.getvalue()
