"""University of Dhaka reference geography (Phase 5): real names, externally sourced points.

Real, public reference data -- NOT synthetic and NOT field-surveyed:

* neighbourhood / landmark campus areas around DU (the four areas created in 0005 get their
  coordinates; the others are added),
* DU residential halls (also offered as campus areas so students can measure from their hall),
* DU academic departments and institutes (names only).

Coordinates come from OpenStreetMap (Overpass API, data timestamp 2026-12-01T11:43:06Z),
recorded per row as ``location_method = 'external_reference'`` with the OSM element in
``location_source``. They are feature centroids or a representative feature inside the hall
(e.g. its mosque or entrance road) -- approximate, unsurveyed, accuracy unknown. Halls without a
clear OSM match keep NULL coordinates (never guessed). Food places are not created here: no
real establishment receives synthetic reviews, ratings or hygiene values.

Map data © OpenStreetMap contributors, available under the Open Database License (ODbL).

Revision ID: 0009
Revises: 0008
Create Date: 2026-12-01 12:20:00+00:00
"""

from collections.abc import Sequence

from alembic import op
from sqlalchemy import text

revision: str = "0009"
down_revision: str | Sequence[str] | None = "0008"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

OSM_TIMESTAMP = "2026-12-01T11:43:06Z"
ODBL = "© OpenStreetMap contributors (ODbL)"

# slug, name, kind, latitude, longitude, OSM element
EXISTING_AREAS = [
    ("tsc", 23.731810, 90.396173, "way 296813434 (TSC Ground)"),
    ("nilkhet", 23.732936, 90.386085, "node 9034519817"),
    ("palashi", 23.727076, 90.389338, "node 3006696194"),
    ("shahbagh", 23.737336, 90.396172, "node 9031839911"),
]
NEW_AREAS = [
    ("azimpur", "Azimpur", "other", 23.725295, 90.383464, "node 9031543667"),
    ("chankharpul", "Chankharpul", "commercial_area", 23.723134, 90.399890, "node 9076503767"),
    ("bakshibazar", "Bakshibazar", "commercial_area", 23.721822, 90.394966, "node 9081884485"),
    ("katabon", "Katabon", "commercial_area", 23.737647, 90.388938, "node 7880933181"),
    ("doel-chattar", "Doel Chattar", "landmark", 23.727976, 90.400304, "node 6385028685"),
    ("arts-faculty", "Arts Faculty (Kala Bhaban)", "landmark", 23.734232, 90.392792,
     "way 1152392502"),
    ("science-library", "Science Library", "landmark", 23.728360, 90.399253, "way 1533179899"),
    ("charukola", "Faculty of Fine Arts (Charukola)", "landmark", 23.735720, 90.395253,
     "node 354464056"),
    ("du-metro-station", "Dhaka University Metro Station", "landmark", 23.731575, 90.396892,
     "way 1125773732"),
]  # fmt: skip

# name, short_name, latitude, longitude, OSM element (None = no reliable match)
HALLS = [
    ("Salimullah Muslim Hall", "SM Hall", 23.729919, 90.390712, "node 8948878933 (hall mosque)"),
    ("Jagannath Hall", "JN Hall", 23.729240, 90.394039, "way 296837996 (hall mandir)"),
    ("Fazlul Huq Muslim Hall", "FH Hall", 23.726228, 90.403479, "relation 16667639"),
    ("Dr. Muhammad Shahidullah Hall", "SH Hall", 23.725819, 90.401611, "relation 12791249"),
    ("Shaheed Sergeant Zahurul Huq Hall", "ZH Hall", 23.732113, 90.389277,
     "way 723127973 (entrance road)"),
    ("Haji Muhammad Mohsin Hall", "Mohsin Hall", 23.734849, 90.388857, "way 296096176"),
    ("Kabi Jasimuddin Hall", "KJ Hall", 23.736890, 90.392497, "way 337747606"),
    ("Sir P. J. Hartog International Hall", "IH Hall", 23.735992, 90.392096, "way 296091238"),
    ("Masterda Surja Sen Hall", "SS Hall", 23.736174, 90.390296, "way 295557755"),
    ("A. F. Rahman Hall", "AFR Hall", 23.734288, 90.388297, "way 296097290"),
    ("Bijoy Ekattor Hall", "B71 Hall", 23.737580, 90.390794, "node 3523064957 (hall office)"),
    ("Amar Ekushey Hall", "AE Hall", 23.724392, 90.402932, "way 234107435"),
    ("Rokeya Hall", "Rokeya Hall", 23.732508, 90.394858, "node 11871905750"),
    ("Shamsun Nahar Hall", "SN Hall", 23.731379, 90.394197, "way 697680321"),
    ("Kabi Sufia Kamal Hall", "SK Hall", None, None, None),
    ("Bangladesh-Kuwait Maitree Hall", "BKM Hall", None, None, None),
    ("Muktijoddha Ziaur Rahman Hall", "MZR Hall", None, None, None),
]  # fmt: skip

# name, short_name, kind, faculty
UNITS = [
    ("Computer Science and Engineering", "CSE", "department", "Faculty of Engineering and Technology"),
    ("Electrical and Electronic Engineering", "EEE", "department",
     "Faculty of Engineering and Technology"),
    ("Applied Chemistry and Chemical Engineering", "ACCE", "department",
     "Faculty of Engineering and Technology"),
    ("Nuclear Engineering", "NE", "department", "Faculty of Engineering and Technology"),
    ("Robotics and Mechatronics Engineering", "RME", "department",
     "Faculty of Engineering and Technology"),
    ("Physics", "PHY", "department", "Faculty of Science"),
    ("Chemistry", "CHEM", "department", "Faculty of Science"),
    ("Mathematics", "MATH", "department", "Faculty of Science"),
    ("Statistics", "STAT", "department", "Faculty of Science"),
    ("Applied Mathematics", "AMATH", "department", "Faculty of Science"),
    ("Theoretical Physics", "TPHY", "department", "Faculty of Science"),
    ("Botany", "BOT", "department", "Faculty of Biological Sciences"),
    ("Zoology", "ZOO", "department", "Faculty of Biological Sciences"),
    ("Biochemistry and Molecular Biology", "BMB", "department", "Faculty of Biological Sciences"),
    ("Microbiology", "MICRO", "department", "Faculty of Biological Sciences"),
    ("Psychology", "PSY", "department", "Faculty of Biological Sciences"),
    ("Genetic Engineering and Biotechnology", "GEB", "department",
     "Faculty of Biological Sciences"),
    ("Soil, Water and Environment", "SWE", "department", "Faculty of Biological Sciences"),
    ("Geography and Environment", "GEO", "department", "Faculty of Earth and Environmental Sciences"),
    ("Geology", "GEOL", "department", "Faculty of Earth and Environmental Sciences"),
    ("Bangla", "BAN", "department", "Faculty of Arts"),
    ("English", "ENG", "department", "Faculty of Arts"),
    ("Philosophy", "PHIL", "department", "Faculty of Arts"),
    ("History", "HIST", "department", "Faculty of Arts"),
    ("Islamic History and Culture", "IHC", "department", "Faculty of Arts"),
    ("Linguistics", "LING", "department", "Faculty of Arts"),
    ("Information Science and Library Management", "ISLM", "department", "Faculty of Arts"),
    ("Economics", "ECON", "department", "Faculty of Social Sciences"),
    ("Political Science", "POL", "department", "Faculty of Social Sciences"),
    ("International Relations", "IR", "department", "Faculty of Social Sciences"),
    ("Sociology", "SOC", "department", "Faculty of Social Sciences"),
    ("Mass Communication and Journalism", "MCJ", "department", "Faculty of Social Sciences"),
    ("Anthropology", "ANTH", "department", "Faculty of Social Sciences"),
    ("Public Administration", "PA", "department", "Faculty of Social Sciences"),
    ("Development Studies", "DS", "department", "Faculty of Social Sciences"),
    ("Accounting and Information Systems", "AIS", "department", "Faculty of Business Studies"),
    ("Management", "MGT", "department", "Faculty of Business Studies"),
    ("Marketing", "MKT", "department", "Faculty of Business Studies"),
    ("Finance", "FIN", "department", "Faculty of Business Studies"),
    ("Banking and Insurance", "BI", "department", "Faculty of Business Studies"),
    ("Management Information Systems", "MIS", "department", "Faculty of Business Studies"),
    ("Law", "LAW", "department", "Faculty of Law"),
    ("Institute of Business Administration", "IBA", "institute", None),
    ("Institute of Information Technology", "IIT", "institute", None),
    ("Institute of Statistical Research and Training", "ISRT", "institute", None),
    ("Institute of Education and Research", "IER", "institute", None),
]  # fmt: skip

AREA_NOTE = "Reference point from OpenStreetMap (external source, not field-surveyed; approximate)."
HALL_AREA_NOTE = "University of Dhaka residential hall. " + AREA_NOTE


def _hall_slug(name: str) -> str:
    cleaned = "".join(c.lower() if c.isalnum() else "-" for c in name)
    return "hall-" + "-".join(part for part in cleaned.split("-") if part)


def _point(lat: float, lon: float) -> str:
    return f"ST_SetSRID(ST_MakePoint({lon}, {lat}), 4326)::geography"


def upgrade() -> None:
    bind = op.get_bind()
    observed = f"TIMESTAMPTZ '{OSM_TIMESTAMP}'"
    for slug, lat, lon, ref in EXISTING_AREAS:
        bind.execute(
            text(
                f"UPDATE campus_areas SET centroid = {_point(lat, lon)}, "
                "location_method = 'external_reference', location_accuracy_m = NULL, "
                f"location_observed_at = {observed}, location_source = :src, "
                "description = :note, data_source = 'public_record' "
                "WHERE slug = :slug AND institution_id = 1 AND NOT is_synthetic "
                "AND centroid IS NULL"
            ),
            {"slug": slug, "src": f"OpenStreetMap {ref}; {ODBL}", "note": AREA_NOTE},
        )
    for slug, name, kind, lat, lon, ref in NEW_AREAS:
        bind.execute(
            text(
                "INSERT INTO campus_areas (institution_id, slug, name, kind, description, centroid, "
                "location_method, location_observed_at, location_source, data_source, "
                f"is_synthetic) VALUES (1, :slug, :name, :kind, :note, {_point(lat, lon)}, "
                f"'external_reference', {observed}, :src, 'public_record', false)"
            ),
            {
                "slug": slug,
                "name": name,
                "kind": kind,
                "note": AREA_NOTE,
                "src": f"OpenStreetMap {ref}; {ODBL}",
            },
        )
    for name, short, lat, lon, ref in HALLS:
        has_point = lat is not None and lon is not None
        hall_id = bind.execute(
            text(
                "INSERT INTO residential_halls (institution_id, name, short_name, location, "
                "location_method, location_source, data_source, is_synthetic) VALUES "
                f"(1, :name, :short, {_point(lat, lon) if has_point else 'NULL'}, "
                ":method, :src, 'public_record', false) RETURNING id"
            ),
            {
                "name": name,
                "short": short,
                "method": "external_reference" if has_point else None,
                "src": f"OpenStreetMap {ref}; {ODBL}" if has_point else None,
            },
        ).scalar_one()
        if has_point:
            bind.execute(
                text(
                    "INSERT INTO campus_areas (institution_id, slug, name, kind, description, "
                    "residential_hall_id, centroid, location_method, location_observed_at, "
                    "location_source, data_source, is_synthetic) VALUES (1, :slug, :name, "
                    f"'residential_hall', :note, :hall, {_point(lat, lon)}, "
                    f"'external_reference', {observed}, :src, 'public_record', false)"
                ),
                {
                    "slug": _hall_slug(name),
                    "name": name,
                    "note": HALL_AREA_NOTE,
                    "hall": hall_id,
                    "src": f"OpenStreetMap {ref}; {ODBL}",
                },
            )
    for name, short, kind, faculty in UNITS:
        bind.execute(
            text(
                "INSERT INTO academic_units (institution_id, name, short_name, kind, faculty_name, "
                "data_source, is_synthetic) VALUES (1, :name, :short, :kind, :faculty, "
                "'public_record', false)"
            ),
            {"name": name, "short": short, "kind": kind, "faculty": faculty},
        )


def downgrade() -> None:
    # Fails (FK RESTRICT) if real data now references these rows -- intentionally.
    bind = op.get_bind()
    hall_areas = [_hall_slug(n) for n, _s, lat, _lon, _r in HALLS if lat is not None]
    new_slugs = [s for s, *_ in NEW_AREAS] + hall_areas
    bind.execute(
        text("DELETE FROM campus_areas WHERE institution_id = 1 AND slug = ANY(:s)"),
        {"s": new_slugs},
    )
    bind.execute(
        text(
            "DELETE FROM residential_halls WHERE institution_id = 1 AND NOT is_synthetic "
            "AND name = ANY(:n)"
        ),
        {"n": [n for n, *_ in HALLS]},
    )
    bind.execute(
        text(
            "DELETE FROM academic_units WHERE institution_id = 1 AND NOT is_synthetic "
            "AND name = ANY(:n)"
        ),
        {"n": [n for n, *_ in UNITS]},
    )
    bind.execute(
        text(
            "UPDATE campus_areas SET centroid = NULL, location_method = NULL, "
            "location_observed_at = NULL, location_source = NULL, data_source = 'admin_entered', "
            "description = 'Named in the MealMind requirements; centroid not yet surveyed.' "
            "WHERE institution_id = 1 AND slug = ANY(:s) AND location_method = 'external_reference'"
        ),
        {"s": [s for s, *_ in EXISTING_AREAS]},
    )
