"""Meal budget planner arithmetic (pure)."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from mealmind_api.db.enums import MealTime as M
from mealmind_api.modules.budget_planner.rules import DEFAULT_SHARES, allocate, per_day
from mealmind_api.modules.budget_planner.schemas import BudgetPlanIn


def test_example_from_the_brief() -> None:
    # Tk 1,400 over 7 days = Tk 200 a day -> 50 / 80 / 20 / 50.
    assert per_day(1400, 7) == 200
    assert allocate(200, DEFAULT_SHARES) == {
        M.BREAKFAST: 50,
        M.LUNCH: 80,
        M.SNACKS: 20,
        M.DINNER: 50,
    }


def test_rounding_always_adds_up_to_the_day() -> None:
    assert per_day(1000, 7) == 142  # whole taka, rounded down
    for amount in range(20, 400):
        for shares in (DEFAULT_SHARES, {M.BREAKFAST: 33, M.LUNCH: 33, M.SNACKS: 1, M.DINNER: 33}):
            parts = allocate(amount, shares)
            assert sum(parts.values()) == amount
            assert all(abs(parts[m] - amount * shares[m] / 100) < 1 for m in parts)
    # Ties go to the earlier meal.
    assert allocate(3, {M.BREAKFAST: 25, M.LUNCH: 25, M.SNACKS: 25, M.DINNER: 25}) == {
        M.BREAKFAST: 1,
        M.LUNCH: 1,
        M.SNACKS: 1,
        M.DINNER: 0,
    }
    # A skipped meal gets nothing.
    assert allocate(150, {M.BREAKFAST: 0, M.LUNCH: 60, M.SNACKS: 0, M.DINNER: 40})[M.BREAKFAST] == 0


def test_invalid_shares_and_budgets_are_refused() -> None:
    with pytest.raises(ValueError, match="add up to 100"):
        allocate(100, {M.BREAKFAST: 50, M.LUNCH: 40, M.SNACKS: 0, M.DINNER: 0})
    ok = {"breakfast": 25, "lunch": 40, "snacks": 10, "dinner": 25}
    BudgetPlanIn.model_validate({"total_bdt": 1400, "days": 7, "shares": ok})
    for bad in (
        {"total_bdt": 1400, "days": 7, "shares": {**ok, "lunch": 45}},  # 105 %
        {"total_bdt": 100, "days": 7, "shares": ok},  # Tk 14 a day
        {"total_bdt": 1400, "days": 0, "shares": ok},
    ):
        with pytest.raises(ValidationError):
            BudgetPlanIn.model_validate(bad)
