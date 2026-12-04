"""Learned ranking (Phase 7): model activations, ranker provenance, synthetic interactions.

* ``ml_model_activations``: append-only, institution-scoped log of which learned ranker is
  active (``model_version`` + pinned ``artifact_sha256``); a row without a model means "ML
  off, use the weighted engine". The latest row per institution wins.
* ``recommendation_runs``: ``ranker`` ('weighted' | 'ml'), ``model_version`` (set iff 'ml'),
  and ``is_synthetic`` / ``synthetic_dataset`` provenance (backfilled from the run's user).
* ``recommendation_interactions`` and ``user_favorites``: ``is_synthetic`` /
  ``synthetic_dataset`` provenance (backfilled from the user); new interaction type
  ``visit_intent``.

Revision ID: 0011
Revises: 0010
Create Date: 2026-12-03 10:00:00+00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0011"
down_revision: str | Sequence[str] | None = "0010"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

PROVENANCE_TABLES = {
    "recommendation_runs": "recommendation_run_synthetic_dataset",
    "recommendation_interactions": "recommendation_interaction_synthetic_dataset",
    "user_favorites": "user_favorite_synthetic_dataset",
}
OLD_TYPES = (
    "'impression', 'click', 'save', 'dismiss', 'helpful', 'not_helpful', 'too_expensive', 'too_far'"
)
NEW_TYPES = OLD_TYPES + ", 'visit_intent'"
TYPE_CHECK = "ck_recommendation_interactions_recommendation_interaction_type"


def upgrade() -> None:
    op.create_table(
        "ml_model_activations",
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("institution_id", sa.Integer(), server_default=sa.text("1"), nullable=False),
        sa.Column("model_version", sa.String(length=64), nullable=True),
        sa.Column("artifact_sha256", sa.String(length=64), nullable=True),
        sa.Column("action", sa.String(length=16), nullable=False),
        sa.Column("reason", sa.String(length=500), nullable=False),
        sa.Column("actor_id", sa.Uuid(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("clock_timestamp()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "action IN ('activate', 'deactivate', 'rollback')",
            name=op.f("ck_ml_model_activations_action_known"),
        ),
        sa.CheckConstraint(
            "(model_version IS NULL) = (artifact_sha256 IS NULL)",
            name=op.f("ck_ml_model_activations_version_hash_pair"),
        ),
        sa.CheckConstraint(
            "(action = 'deactivate') = (model_version IS NULL)",
            name=op.f("ck_ml_model_activations_deactivate_without_model"),
        ),
        sa.CheckConstraint(
            "artifact_sha256 IS NULL OR artifact_sha256 ~ '^[0-9a-f]{64}$'",
            name=op.f("ck_ml_model_activations_sha256_format"),
        ),
        sa.CheckConstraint(
            "model_version IS NULL OR model_version ~ '^[a-z0-9][a-z0-9-]{2,63}$'",
            name=op.f("ck_ml_model_activations_version_format"),
        ),
        sa.CheckConstraint(
            "char_length(btrim(reason)) >= 3", name=op.f("ck_ml_model_activations_reason_min")
        ),
        sa.ForeignKeyConstraint(
            ["institution_id"],
            ["institutions.id"],
            name=op.f("fk_ml_model_activations_institution_id_institutions"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["actor_id"],
            ["users.id"],
            name=op.f("fk_ml_model_activations_actor_id_users"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_ml_model_activations")),
    )
    op.create_index(
        op.f("ix_ml_model_activations_institution_id"), "ml_model_activations", ["institution_id"]
    )
    op.create_index(
        "ix_ml_model_activations_institution_created",
        "ml_model_activations",
        ["institution_id", "created_at"],
    )

    op.add_column(
        "recommendation_runs",
        sa.Column("ranker", sa.String(length=16), server_default="weighted", nullable=False),
    )
    op.add_column(
        "recommendation_runs", sa.Column("model_version", sa.String(length=64), nullable=True)
    )
    op.create_check_constraint(
        op.f("ck_recommendation_runs_ranker_known"),
        "recommendation_runs",
        "ranker IN ('weighted', 'ml')",
    )
    op.create_check_constraint(
        op.f("ck_recommendation_runs_model_version_iff_ml"),
        "recommendation_runs",
        "(ranker = 'ml') = (model_version IS NOT NULL)",
    )

    for table, enum_name in PROVENANCE_TABLES.items():
        op.add_column(
            table,
            sa.Column(
                "is_synthetic", sa.Boolean(), server_default=sa.text("false"), nullable=False
            ),
        )
        op.add_column(table, sa.Column("synthetic_dataset", sa.String(length=32), nullable=True))
        op.execute(
            f"ALTER TABLE {table} ADD CONSTRAINT ck_{table}_{enum_name} "
            "CHECK (synthetic_dataset IN ('dev_fixture', 'demo'))"
        )
        # Existing rows inherit the provenance of the account that created them.
        op.execute(
            f"UPDATE {table} t SET is_synthetic = true, synthetic_dataset = u.synthetic_dataset "
            "FROM users u WHERE u.id = t.user_id AND u.is_synthetic"
        )
        op.create_check_constraint(
            op.f(f"ck_{table}_synthetic_dataset_consistent"),
            table,
            "is_synthetic = (synthetic_dataset IS NOT NULL)",
        )
        op.create_index(op.f(f"ix_{table}_synthetic_dataset"), table, ["synthetic_dataset"])

    op.execute(f"ALTER TABLE recommendation_interactions DROP CONSTRAINT {TYPE_CHECK}")
    op.execute(
        f"ALTER TABLE recommendation_interactions ADD CONSTRAINT {TYPE_CHECK} "
        f"CHECK (interaction IN ({NEW_TYPES}))"
    )


def downgrade() -> None:
    op.execute("DELETE FROM recommendation_interactions WHERE interaction = 'visit_intent'")
    op.execute(f"ALTER TABLE recommendation_interactions DROP CONSTRAINT {TYPE_CHECK}")
    op.execute(
        f"ALTER TABLE recommendation_interactions ADD CONSTRAINT {TYPE_CHECK} "
        f"CHECK (interaction IN ({OLD_TYPES}))"
    )
    for table, enum_name in PROVENANCE_TABLES.items():
        op.drop_index(op.f(f"ix_{table}_synthetic_dataset"), table_name=table)
        op.drop_constraint(op.f(f"ck_{table}_synthetic_dataset_consistent"), table, type_="check")
        op.execute(f"ALTER TABLE {table} DROP CONSTRAINT ck_{table}_{enum_name}")
        op.drop_column(table, "synthetic_dataset")
        op.drop_column(table, "is_synthetic")
    op.drop_constraint(
        op.f("ck_recommendation_runs_model_version_iff_ml"), "recommendation_runs", type_="check"
    )
    op.drop_constraint(
        op.f("ck_recommendation_runs_ranker_known"), "recommendation_runs", type_="check"
    )
    op.drop_column("recommendation_runs", "model_version")
    op.drop_column("recommendation_runs", "ranker")
    op.drop_index("ix_ml_model_activations_institution_created", table_name="ml_model_activations")
    op.drop_index(op.f("ix_ml_model_activations_institution_id"), table_name="ml_model_activations")
    op.drop_table("ml_model_activations")
