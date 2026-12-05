"""Canteen demand prediction: academic calendar, daily sales and pre-orders.

* ``academic_calendar_days``: exam periods, holidays and campus events per institution. Real
  and synthetic calendars are kept apart by ``synthetic_dataset`` (one row per day each).
* ``canteen_sales_records``: what a canteen prepared and sold of one menu item in one meal
  period of one day, with the price charged and the leftover.
* ``canteen_pre_orders``: student meal intentions (pre-orders) for a day, which may be
  recorded before the day.

Every record inherits the provenance of its food place (real places only get real records;
demo places only demo records), so ``make demo-reset`` removes demo sales with the places.
Quantities are whole meals/portions; prices are whole taka.
"""

from __future__ import annotations

import uuid
from datetime import date, datetime

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Identity,
    Index,
    Integer,
    PrimaryKeyConstraint,
    String,
    UniqueConstraint,
    Uuid,
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from mealmind_api.db.base import Base
from mealmind_api.db.enums import DataSource, MealTime, SyntheticDataset
from mealmind_api.db.types import (
    SYNTHETIC_DATASET_CHECK,
    TimestampMixin,
    institution_fk,
    str_enum,
    synthetic_dataset_column,
)
from mealmind_api.modules.catalog.models import MAX_PRICE_BDT

MAX_QUANTITY = 20_000


class AcademicCalendarDay(TimestampMixin, Base):
    """Calendar context for one day. A missing row means "regular day / not recorded"."""

    __tablename__ = "academic_calendar_days"
    __table_args__ = (
        UniqueConstraint(
            "institution_id",
            "day",
            "synthetic_dataset",
            name="uq_academic_calendar_days_day",
            postgresql_nulls_not_distinct=True,
        ),
        CheckConstraint(SYNTHETIC_DATASET_CHECK, name="synthetic_dataset_consistent"),
        CheckConstraint("note IS NULL OR char_length(btrim(note)) >= 1", name="note_not_blank"),
    )

    id: Mapped[int] = mapped_column(Integer, Identity(), primary_key=True)
    institution_id: Mapped[int] = institution_fk()
    day: Mapped[date] = mapped_column(Date, nullable=False)
    is_exam: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=text("false")
    )
    is_holiday: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=text("false")
    )
    is_event: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=text("false")
    )
    note: Mapped[str | None] = mapped_column(String(160))
    data_source: Mapped[DataSource] = mapped_column(
        str_enum(DataSource, "academic_calendar_day_data_source"), nullable=False
    )
    is_synthetic: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=text("false")
    )
    synthetic_dataset: Mapped[SyntheticDataset | None] = synthetic_dataset_column(
        "academic_calendar_day"
    )
    updated_by_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL")
    )


def _record_constraints(table: str) -> tuple[object, ...]:
    return (
        UniqueConstraint(
            "menu_item_id", "service_date", "meal_time", name=f"uq_{table}_item_day_meal"
        ),
        # The record's place belongs to the record's institution ...
        ForeignKeyConstraint(
            ["place_id", "institution_id"],
            ["food_places.id", "food_places.institution_id"],
            name=f"fk_{table}_place_institution",
            ondelete="CASCADE",
        ),
        # ... and its menu item belongs to that place.
        ForeignKeyConstraint(
            ["menu_item_id", "place_id"],
            ["menu_items.id", "menu_items.place_id"],
            name=f"fk_{table}_item_place",
            ondelete="CASCADE",
        ),
        Index(f"ix_{table}_place_day", "place_id", "service_date"),
        CheckConstraint(SYNTHETIC_DATASET_CHECK, name="synthetic_dataset_consistent"),
    )


class CanteenSalesRecord(TimestampMixin, Base):
    __tablename__ = "canteen_sales_records"
    __table_args__ = (
        *_record_constraints("canteen_sales_records"),
        CheckConstraint(f"prepared_qty BETWEEN 0 AND {MAX_QUANTITY}", name="prepared_range"),
        CheckConstraint("sold_qty BETWEEN 0 AND prepared_qty", name="sold_within_prepared"),
        CheckConstraint(
            "leftover_qty IS NULL OR leftover_qty BETWEEN 0 AND prepared_qty - sold_qty",
            name="leftover_within_unsold",
        ),
        CheckConstraint("NOT sold_out OR sold_qty = prepared_qty", name="sold_out_means_all_sold"),
        CheckConstraint(
            f"price_bdt IS NULL OR price_bdt BETWEEN 1 AND {MAX_PRICE_BDT}", name="price_range"
        ),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    institution_id: Mapped[int] = institution_fk()
    place_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    menu_item_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    service_date: Mapped[date] = mapped_column(Date, nullable=False)
    meal_time: Mapped[MealTime] = mapped_column(
        str_enum(MealTime, "canteen_sales_meal_time"), nullable=False
    )
    # Price charged that day (whole taka); NULL = not recorded.
    price_bdt: Mapped[int | None] = mapped_column(Integer)
    prepared_qty: Mapped[int] = mapped_column(Integer, nullable=False)
    sold_qty: Mapped[int] = mapped_column(Integer, nullable=False)
    # Unsold food left at closing (NULL = not recorded; may be less than prepared - sold
    # when portions were given away or reused).
    leftover_qty: Mapped[int | None] = mapped_column(Integer)
    # Everything prepared was sold: true demand was at least sold_qty (censored).
    sold_out: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=text("false")
    )
    data_source: Mapped[DataSource] = mapped_column(
        str_enum(DataSource, "canteen_sales_data_source"), nullable=False
    )
    is_synthetic: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=text("false")
    )
    synthetic_dataset: Mapped[SyntheticDataset | None] = synthetic_dataset_column(
        "canteen_sales_record"
    )
    recorded_by_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL")
    )


class CanteenPreOrder(TimestampMixin, Base):
    """Number of students who said in advance that they will eat this item (meal intention)."""

    __tablename__ = "canteen_pre_orders"
    __table_args__ = (
        *_record_constraints("canteen_pre_orders"),
        CheckConstraint(f"pre_order_count BETWEEN 0 AND {MAX_QUANTITY}", name="count_range"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    institution_id: Mapped[int] = institution_fk()
    place_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    menu_item_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    service_date: Mapped[date] = mapped_column(Date, nullable=False)
    meal_time: Mapped[MealTime] = mapped_column(
        str_enum(MealTime, "canteen_pre_order_meal_time"), nullable=False
    )
    pre_order_count: Mapped[int] = mapped_column(Integer, nullable=False)
    data_source: Mapped[DataSource] = mapped_column(
        str_enum(DataSource, "canteen_pre_order_data_source"), nullable=False
    )
    is_synthetic: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=text("false")
    )
    synthetic_dataset: Mapped[SyntheticDataset | None] = synthetic_dataset_column(
        "canteen_pre_order"
    )
    recorded_by_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL")
    )


class MealIntention(TimestampMixin, Base):
    """A student's non-binding plan to eat one item at a canteen in one meal period.

    No payment and no order: it only signals likely demand. One plan per student, day and
    meal time (changing it replaces the item or place). Provenance follows the student's
    account (synthetic accounts never plan meals at real places: service guard).
    """

    __tablename__ = "meal_intentions"
    __table_args__ = (
        UniqueConstraint(
            "user_id", "service_date", "meal_time", name="uq_meal_intentions_user_day_meal"
        ),
        ForeignKeyConstraint(
            ["user_id", "institution_id"],
            ["users.id", "users.institution_id"],
            name="fk_meal_intentions_user_institution",
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["place_id", "institution_id"],
            ["food_places.id", "food_places.institution_id"],
            name="fk_meal_intentions_place_institution",
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["menu_item_id", "place_id"],
            ["menu_items.id", "menu_items.place_id"],
            name="fk_meal_intentions_item_place",
            ondelete="CASCADE",
        ),
        Index("ix_meal_intentions_place_day", "place_id", "service_date"),
        CheckConstraint(SYNTHETIC_DATASET_CHECK, name="synthetic_dataset_consistent"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    institution_id: Mapped[int] = institution_fk()
    user_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    place_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    menu_item_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    service_date: Mapped[date] = mapped_column(Date, nullable=False)
    meal_time: Mapped[MealTime] = mapped_column(
        str_enum(MealTime, "meal_intention_meal_time"), nullable=False
    )
    is_synthetic: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=text("false")
    )
    synthetic_dataset: Mapped[SyntheticDataset | None] = synthetic_dataset_column("meal_intention")


class CanteenManagerAssignment(Base):
    """A canteen manager runs this canteen: they see and record only assigned canteens.

    Admins assign managers; the account's role becomes ``canteen_manager`` while it has at least
    one assignment. Provenance follows the account (synthetic accounts never manage real
    canteens: service guard).
    """

    __tablename__ = "canteen_manager_assignments"
    __table_args__ = (
        PrimaryKeyConstraint("user_id", "place_id"),
        ForeignKeyConstraint(
            ["user_id", "institution_id"],
            ["users.id", "users.institution_id"],
            name="fk_canteen_manager_assignments_user_institution",
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["place_id", "institution_id"],
            ["food_places.id", "food_places.institution_id"],
            name="fk_canteen_manager_assignments_place_institution",
            ondelete="CASCADE",
        ),
        Index("ix_canteen_manager_assignments_place", "place_id"),
        CheckConstraint(SYNTHETIC_DATASET_CHECK, name="synthetic_dataset_consistent"),
    )

    user_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    place_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    institution_id: Mapped[int] = institution_fk()
    assigned_by_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL")
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    is_synthetic: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=text("false")
    )
    synthetic_dataset: Mapped[SyntheticDataset | None] = synthetic_dataset_column(
        "canteen_manager_assignment"
    )
