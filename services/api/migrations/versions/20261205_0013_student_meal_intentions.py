"""Student meal intentions (Feature 03).

* ``meal_intentions``: a student's non-binding plan to eat one menu item at a canteen in one
  meal period of a day (no payment, no order). One plan per student, day and meal time.
* Composite foreign keys keep the student, the place and the item in one institution / place.
* Provenance (``is_synthetic`` / ``synthetic_dataset``) follows the student's account.

Revision ID: 0013
Revises: 0012
Create Date: 2026-12-05 10:23:25.250530+00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0013"
down_revision: str | Sequence[str] | None = "0012"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "meal_intentions",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=False), nullable=False),
        sa.Column("institution_id", sa.Integer(), server_default=sa.text("1"), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("place_id", sa.Uuid(), nullable=False),
        sa.Column("menu_item_id", sa.Uuid(), nullable=False),
        sa.Column("service_date", sa.Date(), nullable=False),
        sa.Column(
            "meal_time",
            sa.Enum(
                "breakfast",
                "lunch",
                "snacks",
                "dinner",
                name="meal_intention_meal_time",
                native_enum=False,
                create_constraint=True,
                length=32,
            ),
            nullable=False,
        ),
        sa.Column("is_synthetic", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column(
            "synthetic_dataset",
            sa.Enum(
                "dev_fixture",
                "demo",
                name="meal_intention_synthetic_dataset",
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
            "is_synthetic = (synthetic_dataset IS NOT NULL)",
            name=op.f("ck_meal_intentions_synthetic_dataset_consistent"),
        ),
        sa.ForeignKeyConstraint(
            ["institution_id"],
            ["institutions.id"],
            name=op.f("fk_meal_intentions_institution_id_institutions"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["menu_item_id", "place_id"],
            ["menu_items.id", "menu_items.place_id"],
            name="fk_meal_intentions_item_place",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["place_id", "institution_id"],
            ["food_places.id", "food_places.institution_id"],
            name="fk_meal_intentions_place_institution",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["user_id", "institution_id"],
            ["users.id", "users.institution_id"],
            name="fk_meal_intentions_user_institution",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_meal_intentions")),
        sa.UniqueConstraint(
            "user_id", "service_date", "meal_time", name="uq_meal_intentions_user_day_meal"
        ),
    )
    op.create_index(
        op.f("ix_meal_intentions_institution_id"),
        "meal_intentions",
        ["institution_id"],
        unique=False,
    )
    op.create_index(
        "ix_meal_intentions_place_day",
        "meal_intentions",
        ["place_id", "service_date"],
        unique=False,
    )
    op.create_index(
        op.f("ix_meal_intentions_synthetic_dataset"),
        "meal_intentions",
        ["synthetic_dataset"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index(op.f("ix_meal_intentions_synthetic_dataset"), table_name="meal_intentions")
    op.drop_index("ix_meal_intentions_place_day", table_name="meal_intentions")
    op.drop_index(op.f("ix_meal_intentions_institution_id"), table_name="meal_intentions")
    op.drop_table("meal_intentions")
