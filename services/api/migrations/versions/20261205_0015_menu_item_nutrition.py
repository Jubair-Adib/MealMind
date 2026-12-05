"""Nutrition facts per menu item serving (Feature 06, healthy food mode).

``menu_item_nutrition``: calories, protein, carbohydrates and fat per stated serving, with the
basis (``estimate`` or ``verified``) and the source. The composite key ties the row to its item
and the item's place; provenance follows the place (synthetic columns + CHECK).

Revision ID: 0015
Revises: 0014
Create Date: 2026-12-05 12:33:48.313551+00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0015"
down_revision: str | Sequence[str] | None = "0014"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "menu_item_nutrition",
        sa.Column("menu_item_id", sa.Uuid(), nullable=False),
        sa.Column("place_id", sa.Uuid(), nullable=False),
        sa.Column("serving_description", sa.String(length=80), nullable=False),
        sa.Column("serving_grams", sa.Integer(), nullable=True),
        sa.Column("calories_kcal", sa.Integer(), nullable=False),
        sa.Column("protein_g", sa.Numeric(precision=5, scale=1), nullable=False),
        sa.Column("carbs_g", sa.Numeric(precision=5, scale=1), nullable=False),
        sa.Column("fat_g", sa.Numeric(precision=5, scale=1), nullable=False),
        sa.Column(
            "basis",
            sa.Enum(
                "estimate",
                "verified",
                name="menu_item_nutrition_basis",
                native_enum=False,
                create_constraint=True,
                length=32,
            ),
            nullable=False,
        ),
        sa.Column("source", sa.String(length=300), nullable=False),
        sa.Column("recorded_by_id", sa.Uuid(), nullable=True),
        sa.Column("is_synthetic", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column(
            "synthetic_dataset",
            sa.Enum(
                "dev_fixture",
                "demo",
                name="menu_item_nutrition_synthetic_dataset",
                native_enum=False,
                create_constraint=True,
                length=32,
            ),
            nullable=True,
        ),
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
            "calories_kcal BETWEEN 0 AND 5000", name=op.f("ck_menu_item_nutrition_calories_range")
        ),
        sa.CheckConstraint(
            "char_length(btrim(serving_description)) >= 1",
            name=op.f("ck_menu_item_nutrition_serving_not_blank"),
        ),
        sa.CheckConstraint(
            "char_length(btrim(source)) >= 3", name=op.f("ck_menu_item_nutrition_source_not_blank")
        ),
        sa.CheckConstraint(
            "is_synthetic = (synthetic_dataset IS NOT NULL)",
            name=op.f("ck_menu_item_nutrition_synthetic_dataset_consistent"),
        ),
        sa.CheckConstraint(
            "protein_g BETWEEN 0 AND 500 AND carbs_g BETWEEN 0 AND 500 AND fat_g BETWEEN 0 AND 500",
            name=op.f("ck_menu_item_nutrition_macros_range"),
        ),
        sa.CheckConstraint(
            "serving_grams IS NULL OR serving_grams BETWEEN 1 AND 3000",
            name=op.f("ck_menu_item_nutrition_serving_range"),
        ),
        sa.ForeignKeyConstraint(
            ["menu_item_id", "place_id"],
            ["menu_items.id", "menu_items.place_id"],
            name="fk_menu_item_nutrition_item_place",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["recorded_by_id"],
            ["users.id"],
            name=op.f("fk_menu_item_nutrition_recorded_by_id_users"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("menu_item_id", name=op.f("pk_menu_item_nutrition")),
    )
    op.create_index(
        op.f("ix_menu_item_nutrition_place_id"), "menu_item_nutrition", ["place_id"], unique=False
    )
    op.create_index(
        op.f("ix_menu_item_nutrition_synthetic_dataset"),
        "menu_item_nutrition",
        ["synthetic_dataset"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index(
        op.f("ix_menu_item_nutrition_synthetic_dataset"), table_name="menu_item_nutrition"
    )
    op.drop_index(op.f("ix_menu_item_nutrition_place_id"), table_name="menu_item_nutrition")
    op.drop_table("menu_item_nutrition")
