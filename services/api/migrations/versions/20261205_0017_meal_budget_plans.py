"""Meal budget plans (Feature 09, intelligent budget planner): one plan per account.

Revision ID: 0017
Revises: 0016
Create Date: 2026-12-05 14:24:33.041642+00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0017"
down_revision: str | Sequence[str] | None = "0016"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "meal_budget_plans",
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("institution_id", sa.Integer(), server_default=sa.text("1"), nullable=False),
        sa.Column("total_bdt", sa.Integer(), nullable=False),
        sa.Column("days", sa.SmallInteger(), nullable=False),
        sa.Column("breakfast_pct", sa.SmallInteger(), nullable=False),
        sa.Column("lunch_pct", sa.SmallInteger(), nullable=False),
        sa.Column("snacks_pct", sa.SmallInteger(), nullable=False),
        sa.Column("dinner_pct", sa.SmallInteger(), nullable=False),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("is_synthetic", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column(
            "synthetic_dataset",
            sa.Enum(
                "dev_fixture",
                "demo",
                name="meal_budget_plan_synthetic_dataset",
                native_enum=False,
                create_constraint=True,
                length=32,
            ),
            nullable=True,
        ),
        sa.CheckConstraint(
            "breakfast_pct BETWEEN 0 AND 100 AND lunch_pct BETWEEN 0 AND 100 AND snacks_pct BETWEEN 0 AND 100 AND dinner_pct BETWEEN 0 AND 100 AND breakfast_pct + lunch_pct + snacks_pct + dinner_pct = 100",
            name=op.f("ck_meal_budget_plans_shares_sum_100"),
        ),
        sa.CheckConstraint("days BETWEEN 1 AND 31", name=op.f("ck_meal_budget_plans_days_range")),
        sa.CheckConstraint(
            "is_synthetic = (synthetic_dataset IS NOT NULL)",
            name=op.f("ck_meal_budget_plans_synthetic_dataset_consistent"),
        ),
        sa.CheckConstraint(
            "total_bdt BETWEEN days * 20 AND days * 2000",
            name=op.f("ck_meal_budget_plans_total_range"),
        ),
        sa.ForeignKeyConstraint(
            ["institution_id"],
            ["institutions.id"],
            name=op.f("fk_meal_budget_plans_institution_id_institutions"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["user_id", "institution_id"],
            ["users.id", "users.institution_id"],
            name="fk_meal_budget_plans_user_institution",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("user_id", name=op.f("pk_meal_budget_plans")),
    )
    op.create_index(
        op.f("ix_meal_budget_plans_institution_id"),
        "meal_budget_plans",
        ["institution_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_meal_budget_plans_synthetic_dataset"),
        "meal_budget_plans",
        ["synthetic_dataset"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index(op.f("ix_meal_budget_plans_synthetic_dataset"), table_name="meal_budget_plans")
    op.drop_index(op.f("ix_meal_budget_plans_institution_id"), table_name="meal_budget_plans")
    op.drop_table("meal_budget_plans")
