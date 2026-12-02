"""Reviews, moderation and synthetic-dataset provenance (Phase 5).

* ``synthetic_dataset`` (``dev_fixture`` | ``demo`` | NULL = real) on users, food places,
  campus areas, academic units, residential halls and reviews, with
  ``is_synthetic = (synthetic_dataset IS NOT NULL)``. Existing synthetic rows are the
  ``make seed`` fixtures -> backfilled to ``dev_fixture``.
* ``synthetic_dataset_runs``: provenance of each generated dataset (version, seed, counts, hash).
* Reviews: ``rating_taste`` (1-5), status ``withdrawn``, ``simulated_du_verified`` (demo only),
  CHECKs: synthetic reviewers are never genuinely verified; simulation only on synthetic rows.
* Rating summaries: taste sum/count.
* Location method ``external_reference`` (published sources such as OpenStreetMap, not
  field-surveyed) + ``location_source`` citation on campus areas and residential halls;
  halls get ``location_method``.

Revision ID: 0008
Revises: 0007
Create Date: 2026-12-01 12:10:00+00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0008"
down_revision: str | Sequence[str] | None = "0007"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# table -> enum name used by the model (CHECK is ck_<table>_<enum name>)
DATASET_TABLES = {
    "users": "user_synthetic_dataset",
    "food_places": "food_place_synthetic_dataset",
    "campus_areas": "campus_area_synthetic_dataset",
    "academic_units": "academic_unit_synthetic_dataset",
    "residential_halls": "residential_hall_synthetic_dataset",
    "reviews": "review_synthetic_dataset",
}
OLD_METHODS = ["gps_phone", "gps_device", "surveyed_other", "synthetic", "unspecified"]
NEW_METHODS = ["gps_phone", "gps_device", "surveyed_other", "synthetic", "external_reference",
               "unspecified"]  # fmt: skip
METHOD_CHECKS = {
    "food_places": "ck_food_places_food_place_location_method",
    "campus_areas": "ck_campus_areas_campus_area_location_method",
}
OLD_REVIEW_STATUS = ["published", "pending", "hidden", "removed"]
NEW_REVIEW_STATUS = [*OLD_REVIEW_STATUS, "withdrawn"]
OLD_ACTIONS = [
    "hide_review",
    "restore_review",
    "remove_review",
    "warn_user",
    "suspend_user",
    "reinstate_user",
    "hide_place",
    "restore_place",
]
NEW_ACTIONS = [*OLD_ACTIONS, "dismiss_report"]
OLD_COUNTS = (
    "hygiene_count <= review_count AND environment_count <= review_count "
    "AND value_count <= review_count"
)
NEW_COUNTS = OLD_COUNTS + " AND taste_count <= review_count"


def _in(values: list[str]) -> str:
    return ", ".join(f"'{v}'" for v in values)


def _replace_check(table: str, name: str, condition: str) -> None:
    op.execute(f"ALTER TABLE {table} DROP CONSTRAINT IF EXISTS {name}")
    op.execute(f"ALTER TABLE {table} ADD CONSTRAINT {name} CHECK ({condition})")


def upgrade() -> None:
    # ---- synthetic dataset provenance ------------------------------------------------------
    for table, enum_name in DATASET_TABLES.items():
        op.add_column(table, sa.Column("synthetic_dataset", sa.String(length=32), nullable=True))
        op.execute(
            f"ALTER TABLE {table} ADD CONSTRAINT ck_{table}_{enum_name} "
            "CHECK (synthetic_dataset IN ('dev_fixture', 'demo'))"
        )
        op.execute(f"UPDATE {table} SET synthetic_dataset = 'dev_fixture' WHERE is_synthetic")
        op.create_check_constraint(
            op.f(f"ck_{table}_synthetic_dataset_consistent"),
            table,
            "is_synthetic = (synthetic_dataset IS NOT NULL)",
        )
        op.create_index(op.f(f"ix_{table}_synthetic_dataset"), table, ["synthetic_dataset"])

    op.create_table(
        "synthetic_dataset_runs",
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column(
            "dataset",
            sa.Enum(
                "dev_fixture",
                "demo",
                name="synthetic_dataset_run_dataset",
                native_enum=False,
                create_constraint=True,
                length=32,
            ),
            nullable=False,
        ),
        sa.Column("generator_version", sa.String(length=32), nullable=False),
        sa.Column("seed", sa.BigInteger(), nullable=False),
        sa.Column("parameters", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("counts", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("content_sha256", sa.String(length=64), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "char_length(content_sha256) = 64",
            name=op.f("ck_synthetic_dataset_runs_sha256_length"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_synthetic_dataset_runs")),
    )
    op.create_index(
        op.f("ix_synthetic_dataset_runs_dataset"), "synthetic_dataset_runs", ["dataset"]
    )

    # ---- geographic reference provenance ------------------------------------------------------
    for table, name in METHOD_CHECKS.items():
        _replace_check(table, name, f"location_method IN ({_in(NEW_METHODS)})")
    op.add_column("campus_areas", sa.Column("location_source", sa.String(200), nullable=True))
    op.add_column("residential_halls", sa.Column("location_method", sa.String(32), nullable=True))
    op.add_column("residential_halls", sa.Column("location_source", sa.String(200), nullable=True))
    op.execute(
        "ALTER TABLE residential_halls ADD CONSTRAINT "
        "ck_residential_halls_residential_hall_location_method "
        f"CHECK (location_method IN ({_in(NEW_METHODS)}))"
    )
    op.execute(
        "UPDATE residential_halls SET location_method = CASE WHEN is_synthetic THEN 'synthetic' "
        "ELSE 'unspecified' END WHERE location IS NOT NULL"
    )
    op.create_check_constraint(
        op.f("ck_residential_halls_location_has_method"),
        "residential_halls",
        "location IS NULL OR location_method IS NOT NULL",
    )

    # ---- reviews --------------------------------------------------------------------------------
    op.add_column("reviews", sa.Column("rating_taste", sa.SmallInteger(), nullable=True))
    op.add_column(
        "reviews",
        sa.Column(
            "simulated_du_verified", sa.Boolean(), server_default=sa.text("false"), nullable=False
        ),
    )
    op.create_check_constraint(
        op.f("ck_reviews_rating_taste_range"),
        "reviews",
        "rating_taste IS NULL OR rating_taste BETWEEN 1 AND 5",
    )
    op.create_check_constraint(
        op.f("ck_reviews_synthetic_never_verified"),
        "reviews",
        "author_du_status <> 'verified' OR NOT is_synthetic",
    )
    op.create_check_constraint(
        op.f("ck_reviews_simulation_only_synthetic"),
        "reviews",
        "NOT simulated_du_verified OR is_synthetic",
    )
    _replace_check("reviews", "ck_reviews_review_status", f"status IN ({_in(NEW_REVIEW_STATUS)})")
    _replace_check(
        "moderation_actions",
        "ck_moderation_actions_moderation_action_type",
        f"action IN ({_in(NEW_ACTIONS)})",
    )

    op.add_column(
        "place_rating_summaries",
        sa.Column("taste_sum", sa.Integer(), server_default="0", nullable=False),
    )
    op.add_column(
        "place_rating_summaries",
        sa.Column("taste_count", sa.Integer(), server_default="0", nullable=False),
    )
    op.create_check_constraint(
        op.f("ck_place_rating_summaries_taste_sum_in_range"),
        "place_rating_summaries",
        "taste_count >= 0 AND taste_sum BETWEEN taste_count AND 5 * taste_count",
    )
    _replace_check(
        "place_rating_summaries", "ck_place_rating_summaries_dimension_counts_bounded", NEW_COUNTS
    )


def downgrade() -> None:
    _replace_check(
        "place_rating_summaries", "ck_place_rating_summaries_dimension_counts_bounded", OLD_COUNTS
    )
    op.drop_constraint(
        op.f("ck_place_rating_summaries_taste_sum_in_range"),
        "place_rating_summaries",
        type_="check",
    )
    op.drop_column("place_rating_summaries", "taste_count")
    op.drop_column("place_rating_summaries", "taste_sum")

    op.execute(
        "UPDATE moderation_actions SET action = 'restore_review' WHERE action = 'dismiss_report'"
    )
    _replace_check(
        "moderation_actions",
        "ck_moderation_actions_moderation_action_type",
        f"action IN ({_in(OLD_ACTIONS)})",
    )
    # Withdrawn reviews cannot be represented before this revision.
    op.execute("UPDATE reviews SET status = 'removed' WHERE status = 'withdrawn'")
    _replace_check("reviews", "ck_reviews_review_status", f"status IN ({_in(OLD_REVIEW_STATUS)})")
    for name in ("simulation_only_synthetic", "synthetic_never_verified", "rating_taste_range"):
        op.drop_constraint(op.f(f"ck_reviews_{name}"), "reviews", type_="check")
    op.drop_column("reviews", "simulated_du_verified")
    op.drop_column("reviews", "rating_taste")

    op.drop_constraint(
        op.f("ck_residential_halls_location_has_method"), "residential_halls", type_="check"
    )
    op.execute(
        "ALTER TABLE residential_halls DROP CONSTRAINT IF EXISTS "
        "ck_residential_halls_residential_hall_location_method"
    )
    op.drop_column("residential_halls", "location_source")
    op.drop_column("residential_halls", "location_method")
    op.drop_column("campus_areas", "location_source")
    # External-reference coordinates cannot be represented before this revision.
    for table, name in METHOD_CHECKS.items():
        op.execute(
            f"UPDATE {table} SET location_method = 'unspecified' "
            "WHERE location_method = 'external_reference'"
        )
        _replace_check(table, name, f"location_method IN ({_in(OLD_METHODS)})")

    op.drop_index(op.f("ix_synthetic_dataset_runs_dataset"), table_name="synthetic_dataset_runs")
    op.drop_table("synthetic_dataset_runs")
    for table, enum_name in reversed(DATASET_TABLES.items()):
        op.drop_index(op.f(f"ix_{table}_synthetic_dataset"), table_name=table)
        op.drop_constraint(op.f(f"ck_{table}_synthetic_dataset_consistent"), table, type_="check")
        op.execute(f"ALTER TABLE {table} DROP CONSTRAINT IF EXISTS ck_{table}_{enum_name}")
        op.drop_column(table, "synthetic_dataset")
