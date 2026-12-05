"""Nutrition row -> API shape (no catalogue imports, so the catalogue can use it too)."""

from __future__ import annotations

from mealmind_api.modules.nutrition import schemas as s
from mealmind_api.modules.nutrition.models import MenuItemNutrition
from mealmind_api.modules.nutrition.rules import Facts, energy_shares


def facts(n: MenuItemNutrition) -> Facts:
    return Facts(n.calories_kcal, float(n.protein_g), float(n.carbs_g), float(n.fat_g))


def nutrition_out(n: MenuItemNutrition) -> s.NutritionOut:
    f = facts(n)
    shares = energy_shares(f)
    return s.NutritionOut(
        serving_description=n.serving_description,
        serving_grams=n.serving_grams,
        calories_kcal=n.calories_kcal,
        protein_g=f.protein_g,
        carbs_g=f.carbs_g,
        fat_g=f.fat_g,
        energy_shares={k: round(v, 3) for k, v in shares.items()} if shares else None,
        basis=n.basis,
        source=n.source,
        updated_at=n.updated_at,
        synthetic_dataset=n.synthetic_dataset,
    )
