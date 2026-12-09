"""Canteen demand prediction: academic calendar, daily sales and pre-orders.

* ``academic_calendar_days``: exam / holiday / campus-event flags per institution and day; real
  and synthetic calendars are separate rows (unique per dataset, NULLs not distinct).
* ``canteen_sales_records``: prepared / sold / leftover per menu item, meal time and day, with
  the price charged and a sell-out flag (sales are capped by what was prepared).
* ``canteen_pre_orders``: student meal intentions recorded for a day.
* ``food_places (id, institution_id)`` and ``menu_items (id, place_id)`` become unique so the
  composite foreign keys keep each record's item in its place and its place in its institution.

Revision ID: 0012
Revises: 0011
Create Date: 2026-12-05 08:40:21.624363+00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0012"
down_revision: str | Sequence[str] | None = "0011"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_unique_constraint(
        "uq_food_places_id_institution", "food_places", ["id", "institution_id"]
    )
    op.create_unique_constraint("uq_menu_items_id_place", "menu_items", ["id", "place_id"])
    op.create_table(
        "academic_calendar_days",
        sa.Column("id", sa.Integer(), sa.Identity(always=False), nullable=False),
        sa.Column("institution_id", sa.Integer(), server_default=sa.text("1"), nullable=False),
        sa.Column("day", sa.Date(), nullable=False),
        sa.Column("is_exam", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("is_holiday", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("is_event", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("note", sa.String(length=160), nullable=True),
        sa.Column(
            "data_source",
            sa.Enum(
                "field_survey",
                "owner_submitted",
                "student_submitted",
                "admin_entered",
                "public_record",
                "synthetic_seed",
                name="academic_calendar_day_data_source",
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
                name="academic_calendar_day_synthetic_dataset",
                native_enum=False,
                create_constraint=True,
                length=32,
            ),
            nullable=True,
        ),
        sa.Column("updated_by_id", sa.Uuid(), nullable=True),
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
            name=op.f("ck_academic_calendar_days_synthetic_dataset_consistent"),
        ),
        sa.CheckConstraint(
            "note IS NULL OR char_length(btrim(note)) >= 1",
            name=op.f("ck_academic_calendar_days_note_not_blank"),
        ),
        sa.ForeignKeyConstraint(
            ["institution_id"],
            ["institutions.id"],
            name=op.f("fk_academic_calendar_days_institution_id_institutions"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["updated_by_id"],
            ["users.id"],
            name=op.f("fk_academic_calendar_days_updated_by_id_users"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_academic_calendar_days")),
        sa.UniqueConstraint(
            "institution_id",
            "day",
            "synthetic_dataset",
            name="uq_academic_calendar_days_day",
            postgresql_nulls_not_distinct=True,
        ),
    )
    op.create_index(
        op.f("ix_academic_calendar_days_institution_id"),
        "academic_calendar_days",
        ["institution_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_academic_calendar_days_synthetic_dataset"),
        "academic_calendar_days",
        ["synthetic_dataset"],
        unique=False,
    )
    op.create_table(
        "canteen_pre_orders",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=False), nullable=False),
        sa.Column("institution_id", sa.Integer(), server_default=sa.text("1"), nullable=False),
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
                name="canteen_pre_order_meal_time",
                native_enum=False,
                create_constraint=True,
                length=32,
            ),
            nullable=False,
        ),
        sa.Column("pre_order_count", sa.Integer(), nullable=False),
        sa.Column(
            "data_source",
            sa.Enum(
                "field_survey",
                "owner_submitted",
                "student_submitted",
                "admin_entered",
                "public_record",
                "synthetic_seed",
                name="canteen_pre_order_data_source",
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
                name="canteen_pre_order_synthetic_dataset",
                native_enum=False,
                create_constraint=True,
                length=32,
            ),
            nullable=True,
        ),
        sa.Column("recorded_by_id", sa.Uuid(), nullable=True),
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
            name=op.f("ck_canteen_pre_orders_synthetic_dataset_consistent"),
        ),
        sa.CheckConstraint(
            "pre_order_count BETWEEN 0 AND 20000", name=op.f("ck_canteen_pre_orders_count_range")
        ),
        sa.ForeignKeyConstraint(
            ["institution_id"],
            ["institutions.id"],
            name=op.f("fk_canteen_pre_orders_institution_id_institutions"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["menu_item_id", "place_id"],
            ["menu_items.id", "menu_items.place_id"],
            name="fk_canteen_pre_orders_item_place",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["place_id", "institution_id"],
            ["food_places.id", "food_places.institution_id"],
            name="fk_canteen_pre_orders_place_institution",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["recorded_by_id"],
            ["users.id"],
            name=op.f("fk_canteen_pre_orders_recorded_by_id_users"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_canteen_pre_orders")),
        sa.UniqueConstraint(
            "menu_item_id", "service_date", "meal_time", name="uq_canteen_pre_orders_item_day_meal"
        ),
    )
    op.create_index(
        op.f("ix_canteen_pre_orders_institution_id"),
        "canteen_pre_orders",
        ["institution_id"],
        unique=False,
    )
    op.create_index(
        "ix_canteen_pre_orders_place_day",
        "canteen_pre_orders",
        ["place_id", "service_date"],
        unique=False,
    )
    op.create_index(
        op.f("ix_canteen_pre_orders_synthetic_dataset"),
        "canteen_pre_orders",
        ["synthetic_dataset"],
        unique=False,
    )
    op.create_table(
        "canteen_sales_records",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=False), nullable=False),
        sa.Column("institution_id", sa.Integer(), server_default=sa.text("1"), nullable=False),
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
                name="canteen_sales_meal_time",
                native_enum=False,
                create_constraint=True,
                length=32,
            ),
            nullable=False,
        ),
        sa.Column("price_bdt", sa.Integer(), nullable=True),
        sa.Column("prepared_qty", sa.Integer(), nullable=False),
        sa.Column("sold_qty", sa.Integer(), nullable=False),
        sa.Column("leftover_qty", sa.Integer(), nullable=True),
        sa.Column("sold_out", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column(
            "data_source",
            sa.Enum(
                "field_survey",
                "owner_submitted",
                "student_submitted",
                "admin_entered",
                "public_record",
                "synthetic_seed",
                name="canteen_sales_data_source",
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
                name="canteen_sales_record_synthetic_dataset",
                native_enum=False,
                create_constraint=True,
                length=32,
            ),
            nullable=True,
        ),
        sa.Column("recorded_by_id", sa.Uuid(), nullable=True),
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
            "NOT sold_out OR sold_qty = prepared_qty",
            name=op.f("ck_canteen_sales_records_sold_out_means_all_sold"),
        ),
        sa.CheckConstraint(
            "is_synthetic = (synthetic_dataset IS NOT NULL)",
            name=op.f("ck_canteen_sales_records_synthetic_dataset_consistent"),
        ),
        sa.CheckConstraint(
            "leftover_qty IS NULL OR leftover_qty BETWEEN 0 AND prepared_qty - sold_qty",
            name=op.f("ck_canteen_sales_records_leftover_within_unsold"),
        ),
        sa.CheckConstraint(
            "prepared_qty BETWEEN 0 AND 20000", name=op.f("ck_canteen_sales_records_prepared_range")
        ),
        sa.CheckConstraint(
            "price_bdt IS NULL OR price_bdt BETWEEN 1 AND 100000",
            name=op.f("ck_canteen_sales_records_price_range"),
        ),
        sa.CheckConstraint(
            "sold_qty BETWEEN 0 AND prepared_qty",
            name=op.f("ck_canteen_sales_records_sold_within_prepared"),
        ),
        sa.ForeignKeyConstraint(
            ["institution_id"],
            ["institutions.id"],
            name=op.f("fk_canteen_sales_records_institution_id_institutions"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["menu_item_id", "place_id"],
            ["menu_items.id", "menu_items.place_id"],
            name="fk_canteen_sales_records_item_place",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["place_id", "institution_id"],
            ["food_places.id", "food_places.institution_id"],
            name="fk_canteen_sales_records_place_institution",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["recorded_by_id"],
            ["users.id"],
            name=op.f("fk_canteen_sales_records_recorded_by_id_users"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_canteen_sales_records")),
        sa.UniqueConstraint(
            "menu_item_id",
            "service_date",
            "meal_time",
            name="uq_canteen_sales_records_item_day_meal",
        ),
    )
    op.create_index(
        op.f("ix_canteen_sales_records_institution_id"),
        "canteen_sales_records",
        ["institution_id"],
        unique=False,
    )
    op.create_index(
        "ix_canteen_sales_records_place_day",
        "canteen_sales_records",
        ["place_id", "service_date"],
        unique=False,
    )
    op.create_index(
        op.f("ix_canteen_sales_records_synthetic_dataset"),
        "canteen_sales_records",
        ["synthetic_dataset"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index(
        op.f("ix_canteen_sales_records_synthetic_dataset"), table_name="canteen_sales_records"
    )
    op.drop_index("ix_canteen_sales_records_place_day", table_name="canteen_sales_records")
    op.drop_index(
        op.f("ix_canteen_sales_records_institution_id"), table_name="canteen_sales_records"
    )
    op.drop_table("canteen_sales_records")
    op.drop_index(op.f("ix_canteen_pre_orders_synthetic_dataset"), table_name="canteen_pre_orders")
    op.drop_index("ix_canteen_pre_orders_place_day", table_name="canteen_pre_orders")
    op.drop_index(op.f("ix_canteen_pre_orders_institution_id"), table_name="canteen_pre_orders")
    op.drop_table("canteen_pre_orders")
    op.drop_index(
        op.f("ix_academic_calendar_days_synthetic_dataset"), table_name="academic_calendar_days"
    )
    op.drop_index(
        op.f("ix_academic_calendar_days_institution_id"), table_name="academic_calendar_days"
    )
    op.drop_table("academic_calendar_days")
    op.drop_constraint("uq_menu_items_id_place", "menu_items", type_="unique")
    op.drop_constraint("uq_food_places_id_institution", "food_places", type_="unique")
