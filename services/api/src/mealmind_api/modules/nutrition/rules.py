"""Healthy-food filters (Feature 06): fixed, documented thresholds per serving.

Pure functions, tested in ``tests/test_nutrition_rules.py``. Every tag needs data: an item with
no nutrition row matches no nutrition tag (unknown is never "healthy"), and an item whose
vegetarian status is unknown is not vegetarian.

Energy shares use the Atwater factors (4 kcal/g protein and carbohydrate, 9 kcal/g fat).
"Balanced" uses the Acceptable Macronutrient Distribution Ranges for adults (Institute of
Medicine, Dietary Reference Intakes, 2005): protein 10-35 %, carbohydrate 45-65 %, fat 20-35 %
of energy, for a meal-sized serving (300-900 kcal). These are general guides, not medical advice.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum


class HealthTag(StrEnum):
    HIGH_PROTEIN = "high_protein"
    LOW_CALORIE = "low_calorie"
    VEGETARIAN = "vegetarian"
    LESS_OILY = "less_oily"
    BALANCED = "balanced"
    BUDGET_PROTEIN = "budget_protein"


HIGH_PROTEIN_G = 20.0
LOW_CALORIE_KCAL = 400
LESS_OILY_FAT_G = 10.0
BALANCED_KCAL = (300, 900)
BALANCED_SHARES = {"protein": (0.10, 0.35), "carbs": (0.45, 0.65), "fat": (0.20, 0.35)}
BUDGET_PROTEIN_MIN_G = 10.0
BUDGET_PROTEIN_G_PER_TK = 0.20  # e.g. at least 16 g protein for Tk 80

RULES: dict[HealthTag, str] = {
    HealthTag.HIGH_PROTEIN: f"At least {HIGH_PROTEIN_G:g} g protein per serving.",
    HealthTag.LOW_CALORIE: f"At most {LOW_CALORIE_KCAL} kcal per serving.",
    HealthTag.VEGETARIAN: "Marked vegetarian, with a recorded source.",
    HealthTag.LESS_OILY: f"At most {LESS_OILY_FAT_G:g} g fat per serving.",
    HealthTag.BALANCED: (
        f"{BALANCED_KCAL[0]}-{BALANCED_KCAL[1]} kcal with protein 10-35 %, carbohydrate 45-65 % "
        "and fat 20-35 % of energy (adult AMDR, Institute of Medicine 2005)."
    ),
    HealthTag.BUDGET_PROTEIN: (
        f"At least {BUDGET_PROTEIN_MIN_G:g} g protein and "
        f"{BUDGET_PROTEIN_G_PER_TK:g} g protein per taka (known price)."
    ),
}


@dataclass(frozen=True)
class Facts:
    calories_kcal: int
    protein_g: float
    carbs_g: float
    fat_g: float


def energy_shares(f: Facts) -> dict[str, float] | None:
    """Share of energy from protein, carbohydrate and fat (None when the macros are all 0)."""
    energy = {"protein": 4 * f.protein_g, "carbs": 4 * f.carbs_g, "fat": 9 * f.fat_g}
    total = sum(energy.values())
    if total <= 0:
        return None
    return {k: v / total for k, v in energy.items()}


def protein_per_taka(f: Facts | None, price_bdt: int | None) -> float | None:
    if f is None or not price_bdt:
        return None
    return f.protein_g / price_bdt


def tags_of(
    facts: Facts | None, *, is_vegetarian: bool | None, price_bdt: int | None
) -> set[HealthTag]:
    tags: set[HealthTag] = set()
    if is_vegetarian is True:
        tags.add(HealthTag.VEGETARIAN)
    if facts is None:
        return tags
    if facts.protein_g >= HIGH_PROTEIN_G:
        tags.add(HealthTag.HIGH_PROTEIN)
    if facts.calories_kcal <= LOW_CALORIE_KCAL:
        tags.add(HealthTag.LOW_CALORIE)
    if facts.fat_g <= LESS_OILY_FAT_G:
        tags.add(HealthTag.LESS_OILY)
    shares = energy_shares(facts)
    if (
        shares is not None
        and BALANCED_KCAL[0] <= facts.calories_kcal <= BALANCED_KCAL[1]
        and all(lo <= shares[k] <= hi for k, (lo, hi) in BALANCED_SHARES.items())
    ):
        tags.add(HealthTag.BALANCED)
    ppt = protein_per_taka(facts, price_bdt)
    if (
        ppt is not None
        and facts.protein_g >= BUDGET_PROTEIN_MIN_G
        and ppt >= BUDGET_PROTEIN_G_PER_TK
    ):
        tags.add(HealthTag.BUDGET_PROTEIN)
    return tags


def plausible(f: Facts) -> bool:
    """Stated calories roughly match the macros (Atwater energy within 35 % + 30 kcal).

    Catches typing mistakes such as protein entered in kcal; real foods also contain fibre and
    alcohol-free extras, hence the wide margin.
    """
    atwater = 4 * f.protein_g + 4 * f.carbs_g + 9 * f.fat_g
    return abs(atwater - f.calories_kcal) <= 0.35 * f.calories_kcal + 30
