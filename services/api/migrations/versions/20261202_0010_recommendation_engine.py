"""Recommendation engine (Phase 6).

* ``user_preference_profiles.budget_flexibility_pct`` (0-50, default 20).
* Preference weight server defaults become the documented cohort-level defaults
  (price .20, distance .20, quality .22, hygiene .19, environment .09, reviews .10).
  Existing rows are NOT changed (they hold students' or demo choices).
* ``recommendation_runs``: ``institution_id`` (backfilled to DU), ``mode``, ``origin_kind``.

Revision ID: 0010
Revises: 0009
Create Date: 2026-12-02 10:00:00+00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0010"
down_revision: str | Sequence[str] | None = "0009"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

NEW_DEFAULTS = {
    "price": ("0.250", "0.200"),
    "distance": ("0.200", "0.200"),
    "quality": ("0.200", "0.220"),
    "hygiene": ("0.150", "0.190"),
    "environment": ("0.100", "0.090"),
    "rating": ("0.100", "0.100"),
}
MODES = (
    "'best_overall', 'cheapest_acceptable', 'best_value', 'closest_acceptable', "
    "'best_quality_within_budget', 'hygiene_focused'"
)


def upgrade() -> None:
    op.add_column(
        "user_preference_profiles",
        sa.Column("budget_flexibility_pct", sa.SmallInteger(), server_default="20", nullable=False),
    )
    op.create_check_constraint(
        op.f("ck_user_preference_profiles_budget_flexibility_range"),
        "user_preference_profiles",
        "budget_flexibility_pct BETWEEN 0 AND 50",
    )
    for name, (_old, new) in NEW_DEFAULTS.items():
        op.alter_column(
            "user_preference_profiles", f"weight_{name}", server_default=sa.text(f"'{new}'")
        )

    op.add_column(
        "recommendation_runs",
        sa.Column("institution_id", sa.Integer(), server_default=sa.text("1"), nullable=False),
    )
    op.create_index(
        op.f("ix_recommendation_runs_institution_id"), "recommendation_runs", ["institution_id"]
    )
    op.create_foreign_key(
        op.f("fk_recommendation_runs_institution_id_institutions"),
        "recommendation_runs",
        "institutions",
        ["institution_id"],
        ["id"],
        ondelete="RESTRICT",
    )
    op.add_column(
        "recommendation_runs",
        sa.Column("mode", sa.String(32), server_default="best_overall", nullable=False),
    )
    op.add_column(
        "recommendation_runs",
        sa.Column("origin_kind", sa.String(16), server_default="none", nullable=False),
    )
    op.create_check_constraint(
        op.f("ck_recommendation_runs_mode_known"), "recommendation_runs", f"mode IN ({MODES})"
    )
    op.create_check_constraint(
        op.f("ck_recommendation_runs_origin_kind"),
        "recommendation_runs",
        "origin_kind IN ('none', 'area', 'coordinates')",
    )


def downgrade() -> None:
    op.drop_constraint(
        op.f("ck_recommendation_runs_origin_kind"), "recommendation_runs", type_="check"
    )
    op.drop_constraint(
        op.f("ck_recommendation_runs_mode_known"), "recommendation_runs", type_="check"
    )
    op.drop_column("recommendation_runs", "origin_kind")
    op.drop_column("recommendation_runs", "mode")
    op.drop_constraint(
        op.f("fk_recommendation_runs_institution_id_institutions"),
        "recommendation_runs",
        type_="foreignkey",
    )
    op.drop_index(op.f("ix_recommendation_runs_institution_id"), table_name="recommendation_runs")
    op.drop_column("recommendation_runs", "institution_id")
    for name, (old, _new) in NEW_DEFAULTS.items():
        op.alter_column(
            "user_preference_profiles", f"weight_{name}", server_default=sa.text(f"'{old}'")
        )
    op.drop_constraint(
        op.f("ck_user_preference_profiles_budget_flexibility_range"),
        "user_preference_profiles",
        type_="check",
    )
    op.drop_column("user_preference_profiles", "budget_flexibility_pct")
