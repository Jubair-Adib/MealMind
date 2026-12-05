"""Nutrition facts per menu item serving (Feature 06, healthy food mode).

One row per menu item. Values are per stated serving and are never shown without their basis
(``estimate`` from a cited food-composition table, or ``verified``) and their source. Provenance
follows the item's place: synthetic places get synthetic values, real places only real ones
(service guard), and nothing is ever inferred for items without a row.
"""

from __future__ import annotations

import uuid
from decimal import Decimal

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    ForeignKey,
    ForeignKeyConstraint,
    Integer,
    Numeric,
    String,
    Uuid,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from mealmind_api.db.base import Base
from mealmind_api.db.enums import NutritionBasis, SyntheticDataset
from mealmind_api.db.types import (
    SYNTHETIC_DATASET_CHECK,
    TimestampMixin,
    str_enum,
    synthetic_dataset_column,
)

MAX_KCAL = 5000
MAX_GRAMS = 500


class MenuItemNutrition(TimestampMixin, Base):
    __tablename__ = "menu_item_nutrition"
    __table_args__ = (
        # The item and its place travel together (the item cannot move to another place).
        ForeignKeyConstraint(
            ["menu_item_id", "place_id"],
            ["menu_items.id", "menu_items.place_id"],
            name="fk_menu_item_nutrition_item_place",
            ondelete="CASCADE",
        ),
        CheckConstraint(f"calories_kcal BETWEEN 0 AND {MAX_KCAL}", name="calories_range"),
        CheckConstraint(
            f"protein_g BETWEEN 0 AND {MAX_GRAMS} AND carbs_g BETWEEN 0 AND {MAX_GRAMS} "
            f"AND fat_g BETWEEN 0 AND {MAX_GRAMS}",
            name="macros_range",
        ),
        CheckConstraint(
            "serving_grams IS NULL OR serving_grams BETWEEN 1 AND 3000", name="serving_range"
        ),
        CheckConstraint("char_length(btrim(serving_description)) >= 1", name="serving_not_blank"),
        CheckConstraint("char_length(btrim(source)) >= 3", name="source_not_blank"),
        CheckConstraint(SYNTHETIC_DATASET_CHECK, name="synthetic_dataset_consistent"),
    )

    menu_item_id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True)
    place_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False, index=True)
    serving_description: Mapped[str] = mapped_column(String(80), nullable=False)
    serving_grams: Mapped[int | None] = mapped_column(Integer)
    calories_kcal: Mapped[int] = mapped_column(Integer, nullable=False)
    protein_g: Mapped[Decimal] = mapped_column(Numeric(5, 1), nullable=False)
    carbs_g: Mapped[Decimal] = mapped_column(Numeric(5, 1), nullable=False)
    fat_g: Mapped[Decimal] = mapped_column(Numeric(5, 1), nullable=False)
    basis: Mapped[NutritionBasis] = mapped_column(
        str_enum(NutritionBasis, "menu_item_nutrition_basis"), nullable=False
    )
    source: Mapped[str] = mapped_column(String(300), nullable=False)
    recorded_by_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL")
    )
    is_synthetic: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=text("false")
    )
    synthetic_dataset: Mapped[SyntheticDataset | None] = synthetic_dataset_column(
        "menu_item_nutrition"
    )
