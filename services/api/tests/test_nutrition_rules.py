"""Healthy-food filter rules (pure)."""

from __future__ import annotations

import pytest

from mealmind_api.modules.nutrition.rules import (
    Facts,
    HealthTag,
    energy_shares,
    plausible,
    protein_per_taka,
    tags_of,
)

T = HealthTag
DAL_BHAT = Facts(calories_kcal=520, protein_g=18, carbs_g=92, fat_g=8)  # rice + dal + bhaji
CHICKEN_BIRYANI = Facts(calories_kcal=780, protein_g=32, carbs_g=88, fat_g=33)
EGG_CURRY = Facts(calories_kcal=230, protein_g=13, carbs_g=6, fat_g=17)
SALAD = Facts(calories_kcal=60, protein_g=2, carbs_g=11, fat_g=1)
CHICKEN_RICE = Facts(calories_kcal=600, protein_g=30, carbs_g=75, fat_g=18)


def test_tags_follow_the_documented_thresholds() -> None:
    # 72 % of the energy from carbohydrate: above the 45-65 % range, so not "balanced".
    assert tags_of(DAL_BHAT, is_vegetarian=True, price_bdt=60) == {
        T.VEGETARIAN,
        T.LESS_OILY,
        T.BUDGET_PROTEIN,  # 18 g for Tk 60 = 0.30 g/Tk
    }
    # Protein 21 %, carbohydrate 52 %, fat 28 % of 582 kcal.
    assert tags_of(CHICKEN_RICE, is_vegetarian=False, price_bdt=120) == {
        T.HIGH_PROTEIN,
        T.BALANCED,
        T.BUDGET_PROTEIN,
    }
    assert tags_of(CHICKEN_BIRYANI, is_vegetarian=False, price_bdt=180) == {T.HIGH_PROTEIN}
    assert tags_of(EGG_CURRY, is_vegetarian=None, price_bdt=40) == {T.LOW_CALORIE, T.BUDGET_PROTEIN}
    assert tags_of(SALAD, is_vegetarian=True, price_bdt=30) == {
        T.VEGETARIAN,
        T.LOW_CALORIE,
        T.LESS_OILY,
    }


def test_unknown_is_never_healthy() -> None:
    assert tags_of(None, is_vegetarian=None, price_bdt=50) == set()
    assert tags_of(None, is_vegetarian=True, price_bdt=None) == {T.VEGETARIAN}
    # Budget protein needs a known price.
    assert T.BUDGET_PROTEIN not in tags_of(DAL_BHAT, is_vegetarian=True, price_bdt=None)
    assert protein_per_taka(DAL_BHAT, None) is None


@pytest.mark.parametrize(
    ("kcal", "tag", "inside"),
    [(20, T.HIGH_PROTEIN, True), (19, T.HIGH_PROTEIN, False)],
)
def test_boundaries_are_inclusive(kcal: int, tag: HealthTag, inside: bool) -> None:
    facts = Facts(calories_kcal=400, protein_g=kcal, carbs_g=40, fat_g=10)
    assert (tag in tags_of(facts, is_vegetarian=None, price_bdt=None)) is inside
    assert T.LOW_CALORIE in tags_of(facts, is_vegetarian=None, price_bdt=None)  # 400 = limit


def test_energy_shares_and_plausibility() -> None:
    shares = energy_shares(DAL_BHAT)
    assert shares is not None
    assert sum(shares.values()) == pytest.approx(1)
    assert shares["carbs"] == pytest.approx(368 / 512)
    assert energy_shares(Facts(0, 0, 0, 0)) is None
    assert plausible(DAL_BHAT) and plausible(CHICKEN_BIRYANI) and plausible(EGG_CURRY)
    assert not plausible(Facts(calories_kcal=500, protein_g=200, carbs_g=90, fat_g=10))


def test_synthetic_values_are_plausible() -> None:
    from mealmind_api.modules.nutrition.synthetic import VALUES

    for name, (_, grams, kcal, p, c, f) in VALUES.items():
        assert 0 < grams <= 3000 and 0 <= kcal <= 5000, name
        assert plausible(Facts(kcal, p, c, f)), name
