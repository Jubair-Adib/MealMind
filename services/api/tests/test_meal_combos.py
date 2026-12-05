"""Smart meal combo algorithm (pure, no database)."""

from __future__ import annotations

import itertools
import random
import uuid

import pytest

from mealmind_api.modules.meal_combos.combos import (
    Combo,
    FoodGroup,
    Item,
    best_combo,
    groups_of,
)

R, P, V, D = FoodGroup.RICE, FoodGroup.PROTEIN, FoodGroup.VEGETABLE, FoodGroup.DAL
ALL = [R, P, V, D]


def item(name: str, price: int) -> Item:
    return Item(uuid.uuid5(uuid.NAMESPACE_DNS, name), name, price, groups_of(name))


@pytest.mark.parametrize(
    ("name", "groups"),
    [
        ("Rice, dal & bhaji", {R, D, V}),
        ("Chicken curry with rice", {R, P}),
        ("Vegetable khichuri", {R, D, V}),
        ("Dim-paratha", {P}),
        ("Sobji bhaji", {V}),
        ("Dal", {D}),
        ("Morog polao", {R, P}),
        ("Cha", set()),
        ("Rosogolla", set()),
        ("Chicken roll", {P}),
        ("Fried rice", {R}),
        ("Kacchi biryani", {R, P}),
    ],
)
def test_food_groups_from_names(name: str, groups: set[FoodGroup]) -> None:
    assert groups_of(name) == groups


def test_cheapest_full_cover_within_budget() -> None:
    menu = [
        item("Plain rice", 20),
        item("Chicken curry", 50),
        item("Dal", 10),
        item("Sobji bhaji", 15),
        item("Egg fry", 20),
        item("Rice, dal & bhaji", 45),
        item("Cha", 8),
    ]
    combo = best_combo(menu, 100, ALL)
    assert combo is not None
    assert combo.covered == frozenset(ALL)
    # Rice 20 + egg 20 + dal 10 + bhaji 15 and the 45-taka set + egg both cost 65:
    # the tie goes to fewer items.
    assert combo.total_bdt == 65
    assert [i.name for i in combo.items] == ["Rice, dal & bhaji", "Egg fry"]


def test_coverage_beats_cost_and_budget_is_a_hard_limit() -> None:
    menu = [item("Plain rice", 20), item("Beef curry", 90), item("Dal", 10)]
    combo = best_combo(menu, 100, ALL)
    assert combo is not None
    # All three cost 120 (over budget). Two groups are possible: rice + dal (30) or
    # beef + dal (100); the cheaper one wins.
    assert combo.covered == frozenset({R, D})
    assert [i.name for i in combo.items] == ["Plain rice", "Dal"]


def test_nothing_affordable_or_wanted() -> None:
    assert best_combo([item("Cha", 8), item("Beef curry", 150)], 100, ALL) is None
    assert best_combo([item("Dal", 10)], 100, []) is None
    assert best_combo([item("Dal", 10)], 0, ALL) is None


def test_only_wanted_groups_count() -> None:
    menu = [item("Plain rice", 20), item("Chicken curry", 50), item("Dal", 10)]
    combo = best_combo(menu, 100, [R, D])
    assert combo is not None and [i.name for i in combo.items] == ["Plain rice", "Dal"]


def brute_force(menu: list[Item], budget: int, wanted: list[FoodGroup]) -> tuple[int, int]:
    best = (0, 0)  # (-groups, cost) minimised; start with "nothing"
    found = False
    for r in range(1, len(menu) + 1):
        for subset in itertools.combinations(menu, r):
            cost = sum(i.price_bdt for i in subset)
            if cost > budget:
                continue
            covered = {g for i in subset for g in i.groups if g in wanted}
            if not covered:
                continue
            cand = (-len(covered), cost)
            if not found or cand < best:
                best, found = cand, True
    return best if found else (0, 0)


def test_matches_brute_force_on_random_menus() -> None:
    names = [
        "Plain rice",
        "Chicken curry",
        "Dal",
        "Sobji bhaji",
        "Egg fry",
        "Rice, dal & bhaji",
        "Fish curry with rice",
        "Vegetable khichuri",
        "Beef curry",
        "Cha",
    ]
    rng = random.Random(7)  # noqa: S311 - deterministic test data, not security
    for _ in range(200):
        menu = [item(n, rng.randint(5, 120)) for n in rng.sample(names, rng.randint(1, 8))]
        budget = rng.randint(20, 200)
        wanted = rng.sample(ALL, rng.randint(1, 4))
        combo: Combo | None = best_combo(menu, budget, wanted)
        expected = brute_force(menu, budget, wanted)
        got = (-len(combo.covered), combo.total_bdt) if combo else (0, 0)
        assert got == expected, (menu, budget, wanted)
