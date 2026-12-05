"""Synthetic nutrition values for the dev fixtures and the demonstration dataset ONLY.

These are rounded, plausible per-serving numbers written for testing and demonstrating the
healthy-food mode. They are not measurements and not taken from a food-composition table, and
they are only ever attached to synthetic menu items of synthetic places (rows carry
``synthetic_dataset``). Real places get nutrition only through the admin form with a cited source.
Some dishes are deliberately missing so that "not recorded" is visible too.
"""

from __future__ import annotations

import uuid
from decimal import Decimal

from mealmind_api.db.enums import NutritionBasis, SyntheticDataset
from mealmind_api.modules.nutrition.models import MenuItemNutrition

# name -> (serving description, grams, kcal, protein g, carbohydrate g, fat g)
Values = tuple[str, int, int, float, float, float]

VALUES: dict[str, Values] = {
    # dev fixtures (data/synthetic/synthetic_menu_items.csv)
    "Rice and dal set": ("1 plate", 400, 520, 16, 95, 8),
    "Egg curry meal": ("1 plate with 2 eggs", 450, 720, 24, 95, 26),
    "Chicken meal": ("1 plate", 500, 820, 38, 92, 32),
    "Tea": ("1 cup", 120, 70, 2, 11, 2),
    "Hall lunch": ("1 plate", 450, 610, 20, 105, 11),
    "Hall dinner": ("1 plate", 450, 650, 22, 100, 16),
    "Biryani plate": ("1 plate", 450, 900, 30, 110, 38),
    "Fried rice": ("1 plate", 400, 700, 18, 100, 25),
    "Sandwich": ("1 sandwich", 180, 350, 14, 40, 14),
    "Fuchka": ("1 plate (8 pieces)", 200, 300, 7, 45, 10),
    "Chotpoti": ("1 bowl", 250, 320, 12, 50, 8),
    # demonstration dataset (modules/demo/generator.py ITEMS)
    "Paratha": ("1 piece", 80, 260, 5, 34, 12),
    "Ruti": ("1 piece", 50, 120, 4, 24, 1),
    "Dal": ("1 bowl", 200, 150, 9, 22, 3),
    "Egg fry": ("1 egg", 60, 120, 7, 1, 10),
    "Sobji bhaji": ("1 bowl", 150, 140, 3, 14, 8),
    "Khichuri with egg": ("1 plate", 400, 620, 21, 85, 21),
    "Dim-paratha": ("1 piece", 130, 380, 12, 35, 21),
    "Bhuna khichuri": ("1 plate", 400, 650, 18, 90, 24),
    "Chicken biryani": ("1 plate", 450, 800, 32, 95, 32),
    "Kacchi biryani": ("1 plate", 500, 950, 38, 100, 44),
    "Tehari": ("1 plate", 400, 720, 24, 90, 29),
    "Morog polao": ("1 plate", 450, 780, 34, 90, 31),
    "Rice, dal & bhaji": ("1 plate", 450, 540, 17, 98, 8),
    "Fish curry with rice": ("1 plate", 450, 600, 28, 85, 16),
    "Chicken curry with rice": ("1 plate", 450, 680, 32, 88, 22),
    "Beef curry with rice": ("1 plate", 450, 760, 34, 85, 31),
    "Bhorta platter": ("1 plate with rice", 400, 560, 12, 95, 14),
    "Egg curry with rice": ("1 plate", 400, 600, 18, 85, 20),
    "Vegetable khichuri": ("1 plate", 400, 480, 14, 80, 11),
    "Singara": ("1 piece", 60, 160, 3, 18, 8),
    "Samosa": ("1 piece", 50, 150, 3, 16, 8),
    "Aloo chop": ("1 piece", 70, 170, 3, 22, 8),
    "Beguni": ("1 piece", 50, 110, 2, 8, 8),
    "Chicken roll": ("1 roll", 180, 420, 20, 40, 20),
    "Vegetable roll": ("1 roll", 160, 300, 6, 40, 13),
    "Piyaju": ("1 piece", 30, 80, 3, 7, 4.5),
    "Egg chop": ("1 piece", 120, 260, 10, 18, 16),
    "Velpuri": ("1 plate", 200, 330, 8, 50, 11),
    "Chicken chaap": ("1 piece", 200, 480, 30, 12, 34),
    "Shik kabab": ("2 pieces", 150, 330, 26, 6, 22),
    "Corn cup": ("1 cup", 150, 180, 5, 30, 5),
    "Chicken burger": ("1 burger", 200, 520, 24, 45, 26),
    "Fried chicken": ("2 pieces", 220, 560, 38, 18, 37),
    "Club sandwich": ("1 sandwich", 250, 520, 26, 45, 25),
    "Chicken shawarma": ("1 wrap", 250, 550, 28, 50, 25),
    "French fries": ("1 portion", 150, 420, 5, 50, 22),
    "Chowmein": ("1 plate", 350, 600, 20, 80, 22),
    "Cha": ("1 cup", 120, 40, 0, 10, 0),
    "Dudh cha": ("1 cup", 150, 90, 3, 13, 3),
    "Lassi": ("1 glass", 250, 220, 8, 32, 6),
    "Borhani": ("1 glass", 250, 120, 6, 14, 4),
    "Mishti doi": ("1 cup", 150, 210, 6, 32, 6),
    "Rosogolla": ("1 piece", 50, 130, 3, 28, 1),
}

SOURCE = {
    SyntheticDataset.DEV_FIXTURE: (
        "[DEV] Synthetic test value: not measured, not real nutrition data."
    ),
    SyntheticDataset.DEMO: (
        "Synthetic demonstration value: approximate, not measured, not real nutrition data."
    ),
}


def synthetic_nutrition(
    item_id: uuid.UUID, place_id: uuid.UUID, name: str, dataset: SyntheticDataset
) -> MenuItemNutrition | None:
    """A labelled synthetic row for a synthetic item, or None when the dish has no value."""
    values = VALUES.get(name)
    if values is None:
        return None
    serving, grams, kcal, protein, carbs, fat = values
    return MenuItemNutrition(
        menu_item_id=item_id,
        place_id=place_id,
        serving_description=serving,
        serving_grams=grams,
        calories_kcal=kcal,
        protein_g=Decimal(str(protein)),
        carbs_g=Decimal(str(carbs)),
        fat_g=Decimal(str(fat)),
        basis=NutritionBasis.ESTIMATE,
        source=SOURCE[dataset],
        is_synthetic=True,
        synthetic_dataset=dataset,
    )
