"""Meal budget planner arithmetic (Feature 09). Pure; tests: tests/test_budget_planner.py.

* Per day = total ÷ days, rounded down to whole taka (amounts are whole taka everywhere).
* The day is split over breakfast, lunch, evening snacks and dinner by percentage shares that
  add up to 100. Rounding uses the largest-remainder method, so the four amounts always add up
  to the per-day amount exactly (ties go to the earlier meal).
* Default shares 25/40/10/25 % (Tk 50/80/20/50 of Tk 200) are an example allocation, labelled
  as such and adjustable; they are not survey results.
"""

from __future__ import annotations

from mealmind_api.db.enums import MealTime

MEALS: tuple[MealTime, ...] = (
    MealTime.BREAKFAST,
    MealTime.LUNCH,
    MealTime.SNACKS,
    MealTime.DINNER,
)
DEFAULT_SHARES: dict[MealTime, int] = {
    MealTime.BREAKFAST: 25,
    MealTime.LUNCH: 40,
    MealTime.SNACKS: 10,
    MealTime.DINNER: 25,
}
DAY_CHOICES = (1, 5, 7, 10)
MIN_DAYS, MAX_DAYS = 1, 31
MIN_PER_DAY, MAX_PER_DAY = 20, 2000
DEFAULT_TOTAL, DEFAULT_DAYS = 1400, 7


def per_day(total_bdt: int, days: int) -> int:
    return total_bdt // days


def allocate(amount: int, shares: dict[MealTime, int]) -> dict[MealTime, int]:
    """Split ``amount`` whole taka by percentage shares (sum 100), exactly."""
    if sorted(shares) != sorted(MEALS) or sum(shares.values()) != 100:
        raise ValueError("Shares must cover the four meals and add up to 100.")
    if any(v < 0 for v in shares.values()):
        raise ValueError("Shares cannot be negative.")
    exact = {m: amount * shares[m] / 100 for m in MEALS}
    out = {m: int(exact[m]) for m in MEALS}
    left = amount - sum(out.values())
    order = sorted(MEALS, key=lambda m: (-(exact[m] - out[m]), MEALS.index(m)))
    for m in order[:left]:
        out[m] += 1
    return out
