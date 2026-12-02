"""Institutions layer (Phase 5): University of Dhaka as the first and only active institution.

Creates ``institutions`` (DU = id 1) and adds ``institution_id`` to academic units, residential
halls, campus areas, users, student profiles, DU-verification requests and food places. All
existing rows are backfilled to DU. Composite foreign keys keep related rows inside one
institution (a profile's account, department and hall; an area's department and hall; a
place's area; a verification request's applicant). Name uniqueness becomes per institution;
slugs stay globally unique because they appear in URLs.

Downgrade fails if names would collide across institutions (intentional: no silent merges).

Revision ID: 0007
Revises: 0006
Create Date: 2026-12-01 12:00:00+00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0007"
down_revision: str | Sequence[str] | None = "0006"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

SCOPED_TABLES = (
    "academic_units",
    "residential_halls",
    "campus_areas",
    "users",
    "student_profiles",
    "student_verification_requests",
    "food_places",
)
# (table, columns, name) -- per-institution uniqueness that replaces global uniqueness.
OLD_UNIQUES = (
    ("academic_units", ["name"], "uq_academic_units_name"),
    ("academic_units", ["short_name"], "uq_academic_units_short_name"),
    ("residential_halls", ["name"], "uq_residential_halls_name"),
    ("residential_halls", ["short_name"], "uq_residential_halls_short_name"),
    ("campus_areas", ["name"], "uq_campus_areas_name"),
)
NEW_UNIQUES = (
    ("academic_units", ["institution_id", "name"], "uq_academic_units_institution_name"),
    (
        "academic_units",
        ["institution_id", "short_name"],
        "uq_academic_units_institution_short_name",
    ),
    ("academic_units", ["id", "institution_id"], "uq_academic_units_id_institution"),
    ("residential_halls", ["institution_id", "name"], "uq_residential_halls_institution_name"),
    (
        "residential_halls",
        ["institution_id", "short_name"],
        "uq_residential_halls_institution_short_name",
    ),
    ("residential_halls", ["id", "institution_id"], "uq_residential_halls_id_institution"),
    ("campus_areas", ["institution_id", "name"], "uq_campus_areas_institution_name"),
    ("campus_areas", ["id", "institution_id"], "uq_campus_areas_id_institution"),
    ("users", ["id", "institution_id"], "uq_users_id_institution"),
)
# (name, table, local columns, referred table, onupdate)
COMPOSITE_FKS = (
    (
        "fk_student_profiles_user_institution",
        "student_profiles",
        ["user_id", "institution_id"],
        "users",
        "CASCADE",
    ),
    (
        "fk_student_profiles_unit_institution",
        "student_profiles",
        ["academic_unit_id", "institution_id"],
        "academic_units",
        None,
    ),
    (
        "fk_student_profiles_hall_institution",
        "student_profiles",
        ["residential_hall_id", "institution_id"],
        "residential_halls",
        None,
    ),
    (
        "fk_student_verification_requests_user_institution",
        "student_verification_requests",
        ["user_id", "institution_id"],
        "users",
        "CASCADE",
    ),
    (
        "fk_campus_areas_unit_institution",
        "campus_areas",
        ["academic_unit_id", "institution_id"],
        "academic_units",
        None,
    ),
    (
        "fk_campus_areas_hall_institution",
        "campus_areas",
        ["residential_hall_id", "institution_id"],
        "residential_halls",
        None,
    ),
    (
        "fk_food_places_area_institution",
        "food_places",
        ["campus_area_id", "institution_id"],
        "campus_areas",
        None,
    ),
)


def upgrade() -> None:
    op.create_table(
        "institutions",
        sa.Column("id", sa.Integer(), sa.Identity(always=False), nullable=False),
        sa.Column("slug", sa.String(length=32), nullable=False),
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column("short_name", sa.String(length=32), nullable=False),
        sa.Column("country_code", sa.String(length=2), nullable=False),
        sa.Column("timezone", sa.String(length=64), nullable=False),
        sa.Column("is_active", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.Column(
            "verification_policy",
            sa.Enum(
                "admin_document_review",
                name="institution_verification_policy",
                native_enum=False,
                create_constraint=True,
                length=32,
            ),
            nullable=False,
        ),
        sa.Column("verification_note", sa.String(length=500), nullable=True),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "country_code ~ '^[A-Z]{2}$'", name=op.f("ck_institutions_country_code_format")
        ),
        sa.CheckConstraint(
            "slug ~ '^[a-z0-9]+(-[a-z0-9]+)*$'", name=op.f("ck_institutions_slug_format")
        ),
        sa.CheckConstraint("char_length(btrim(name)) >= 3", name=op.f("ck_institutions_name_min")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_institutions")),
        sa.UniqueConstraint("name", name=op.f("uq_institutions_name")),
        sa.UniqueConstraint("short_name", name=op.f("uq_institutions_short_name")),
        sa.UniqueConstraint("slug", name=op.f("uq_institutions_slug")),
    )
    op.execute(
        "INSERT INTO institutions (id, slug, name, short_name, country_code, timezone, "
        "verification_policy, verification_note) VALUES (1, 'du', 'University of Dhaka', 'DU', "
        "'BD', 'Asia/Dhaka', 'admin_document_review', "
        "'An administrator checks student evidence (e.g. ID card shown in person).')"
    )
    op.execute("SELECT setval(pg_get_serial_sequence('institutions', 'id'), 1)")

    for table in SCOPED_TABLES:
        # Existing rows are backfilled to the University of Dhaka by the server default.
        op.add_column(
            table,
            sa.Column("institution_id", sa.Integer(), server_default=sa.text("1"), nullable=False),
        )
        op.create_index(op.f(f"ix_{table}_institution_id"), table, ["institution_id"])
        op.create_foreign_key(
            op.f(f"fk_{table}_institution_id_institutions"),
            table,
            "institutions",
            ["institution_id"],
            ["id"],
            ondelete="RESTRICT",
        )

    for table, _cols, name in OLD_UNIQUES:
        op.drop_constraint(op.f(name), table, type_="unique")
    for table, cols, name in NEW_UNIQUES:
        op.create_unique_constraint(name, table, cols)
    for name, table, cols, referred, onupdate in COMPOSITE_FKS:
        op.create_foreign_key(
            name, table, referred, cols, ["id", "institution_id"], onupdate=onupdate
        )


def downgrade() -> None:
    for name, table, *_ in reversed(COMPOSITE_FKS):
        op.drop_constraint(name, table, type_="foreignkey")
    for table, _cols, name in reversed(NEW_UNIQUES):
        op.drop_constraint(name, table, type_="unique")
    for table, cols, name in OLD_UNIQUES:
        op.create_unique_constraint(op.f(name), table, cols)
    for table in reversed(SCOPED_TABLES):
        op.drop_constraint(
            op.f(f"fk_{table}_institution_id_institutions"), table, type_="foreignkey"
        )
        op.drop_index(op.f(f"ix_{table}_institution_id"), table_name=table)
        op.drop_column(table, "institution_id")
    op.drop_table("institutions")
