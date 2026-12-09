"""A student's saved meal budget plan (Feature 09). One row per account.

Provenance follows the account. Shares are whole percentages that add up to 100 (CHECK).
"""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKeyConstraint,
    Integer,
    SmallInteger,
    Uuid,
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from mealmind_api.db.base import Base
from mealmind_api.db.enums import SyntheticDataset
from mealmind_api.db.types import SYNTHETIC_DATASET_CHECK, institution_fk, synthetic_dataset_column
from mealmind_api.modules.budget_planner.rules import MAX_DAYS, MAX_PER_DAY, MIN_DAYS, MIN_PER_DAY


class MealBudgetPlan(Base):
    __tablename__ = "meal_budget_plans"
    __table_args__ = (
        ForeignKeyConstraint(
            ["user_id", "institution_id"],
            ["users.id", "users.institution_id"],
            name="fk_meal_budget_plans_user_institution",
            ondelete="CASCADE",
        ),
        CheckConstraint(f"days BETWEEN {MIN_DAYS} AND {MAX_DAYS}", name="days_range"),
        CheckConstraint(
            f"total_bdt BETWEEN days * {MIN_PER_DAY} AND days * {MAX_PER_DAY}",
            name="total_range",
        ),
        CheckConstraint(
            "breakfast_pct BETWEEN 0 AND 100 AND lunch_pct BETWEEN 0 AND 100 "
            "AND snacks_pct BETWEEN 0 AND 100 AND dinner_pct BETWEEN 0 AND 100 "
            "AND breakfast_pct + lunch_pct + snacks_pct + dinner_pct = 100",
            name="shares_sum_100",
        ),
        CheckConstraint(SYNTHETIC_DATASET_CHECK, name="synthetic_dataset_consistent"),
    )

    user_id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True)
    institution_id: Mapped[int] = institution_fk()
    total_bdt: Mapped[int] = mapped_column(Integer, nullable=False)
    days: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    breakfast_pct: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    lunch_pct: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    snacks_pct: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    dinner_pct: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )
    is_synthetic: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=text("false")
    )
    synthetic_dataset: Mapped[SyntheticDataset | None] = synthetic_dataset_column(
        "meal_budget_plan"
    )
