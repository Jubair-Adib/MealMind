"""Smart meal combo: the cheapest set of menu items that covers the food groups a student wants.

Pure functions (no database), tested in ``tests/test_meal_combos.py``.

* **Food groups** come from the item name, by keyword (English and common Bangla
  transliterations): rice, meat/fish/egg, vegetables, dal. A dish can cover several groups
  ("Rice, dal & bhaji" covers rice, dal and vegetables). Items matching no wanted group, and
  items without a known price, are never chosen.
* **Optimisation** is an exact 0/1 dynamic programme over the budget: each item is used at most
  once, the total price may not exceed the budget, and the objective is lexicographic:
  1. cover as many of the wanted groups as possible;
  2. then spend the least (the student keeps the rest);
  3. then use fewer items, then the alphabetically first names (deterministic ties).
  The state is the set of covered groups (at most 2^4 = 16 states), so each place takes
  O(items x 16) steps: the exact optimum, not a heuristic.
"""

from __future__ import annotations

import re
import uuid
from dataclasses import dataclass
from enum import StrEnum


class FoodGroup(StrEnum):
    RICE = "rice"
    PROTEIN = "protein"
    VEGETABLE = "vegetable"
    DAL = "dal"


GROUP_ORDER = list(FoodGroup)

# Whole-word keywords (lower case). Bangla transliterations included: bhat = rice, morog/murgi =
# chicken, gorur = beef, khasi = mutton, maach/mach = fish, dim = egg, sobji/shobji = vegetables,
# bhaji/bhorta/shak = vegetable dishes, daal = dal.
KEYWORDS: dict[FoodGroup, tuple[str, ...]] = {
    FoodGroup.RICE: (
        "rice",
        "bhat",
        "polao",
        "pulao",
        "khichuri",
        "khichdi",
        "biryani",
        "biriyani",
        "kacchi",
        "tehari",
    ),
    FoodGroup.PROTEIN: (
        "chicken",
        "morog",
        "murgi",
        "beef",
        "gorur",
        "mutton",
        "khasi",
        "meat",
        "mangsho",
        "fish",
        "maach",
        "mach",
        "ilish",
        "rui",
        "egg",
        "dim",
        "kabab",
        "kebab",
        "chaap",
        "kacchi",
    ),
    FoodGroup.VEGETABLE: (
        "vegetable",
        "vegetables",
        "veg",
        "sobji",
        "shobji",
        "sabji",
        "bhaji",
        "bhorta",
        "shak",
        "salad",
        "mixed veg",
    ),
    FoodGroup.DAL: ("dal", "daal", "dhal", "lentil", "lentils", "khichuri", "khichdi"),
}
_PATTERNS = {
    group: re.compile(r"\b(" + "|".join(re.escape(w) for w in words) + r")\b")
    for group, words in KEYWORDS.items()
}


def groups_of(name: str) -> frozenset[FoodGroup]:
    """The food groups an item name names (empty when none is recognised)."""
    text = name.lower().replace("-", " ")
    return frozenset(g for g, pattern in _PATTERNS.items() if pattern.search(text))


@dataclass(frozen=True)
class Item:
    id: uuid.UUID
    name: str
    price_bdt: int
    groups: frozenset[FoodGroup]


@dataclass(frozen=True)
class Combo:
    items: tuple[Item, ...]
    covered: frozenset[FoodGroup]

    @property
    def total_bdt(self) -> int:
        return sum(i.price_bdt for i in self.items)


def _mask(groups: frozenset[FoodGroup], wanted: list[FoodGroup]) -> int:
    return sum(1 << i for i, g in enumerate(wanted) if g in groups)


def best_combo(items: list[Item], budget_bdt: int, wanted: list[FoodGroup]) -> Combo | None:
    """The optimal combo within ``budget_bdt`` (see the module docstring), or None if no
    affordable item covers any wanted group."""
    if budget_bdt < 1 or not wanted:
        return None
    candidates = sorted(
        (i for i in items if 0 < i.price_bdt <= budget_bdt and _mask(i.groups, wanted)),
        key=lambda i: (i.price_bdt, i.name.lower(), str(i.id)),
    )

    # best[mask] = (cost, number of items, names, chosen items): the cheapest way found so far
    # to cover exactly ``mask``. Every item is considered once (0/1 knapsack); iterating over a
    # snapshot of the table keeps an item from being added twice.
    def key(entry: tuple[int, tuple[Item, ...]]) -> tuple[int, int, tuple[str, ...]]:
        cost, chosen = entry
        return (cost, len(chosen), tuple(sorted(i.name.lower() for i in chosen)))

    best: dict[int, tuple[int, tuple[Item, ...]]] = {0: (0, ())}
    for item in candidates:
        item_mask = _mask(item.groups, wanted)
        for mask, (cost, chosen) in list(best.items()):
            new_mask, new_cost = mask | item_mask, cost + item.price_bdt
            if new_mask == mask or new_cost > budget_bdt:
                continue  # adds no wanted group, or over budget
            entry = (new_cost, (*chosen, item))
            if new_mask not in best or key(entry) < key(best[new_mask]):
                best[new_mask] = entry

    reached = [m for m in best if m]
    if not reached:
        return None
    mask = min(reached, key=lambda m: (-bin(m).count("1"), key(best[m])))
    chosen = tuple(
        sorted(best[mask][1], key=lambda i: (min(GROUP_ORDER.index(g) for g in i.groups), i.name))
    )
    covered = frozenset(g for i, g in enumerate(wanted) if mask >> i & 1)
    return Combo(items=chosen, covered=covered)
