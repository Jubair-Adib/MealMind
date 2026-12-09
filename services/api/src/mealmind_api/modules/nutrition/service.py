"""Nutrition facts (admin) and the public healthy-food list (Feature 06)."""

from __future__ import annotations

from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from mealmind_api.core.errors import AppError
from mealmind_api.modules.audit.service import record_audit
from mealmind_api.modules.catalog.models import (
    CampusArea,
    FoodPlace,
    MenuItem,
    PlaceCategory,
)
from mealmind_api.modules.catalog.service import PlaceFilters, _datasets, is_public
from mealmind_api.modules.identity.models import User
from mealmind_api.modules.nutrition import schemas as s
from mealmind_api.modules.nutrition.facts import facts, nutrition_out
from mealmind_api.modules.nutrition.models import MenuItemNutrition
from mealmind_api.modules.nutrition.rules import (
    RULES,
    Facts,
    HealthTag,
    plausible,
    protein_per_taka,
    tags_of,
)


class NutritionError(AppError):
    status_code = 422
    code = "validation_error"


# ---- Admin -----------------------------------------------------------------------------------


def set_nutrition(db: Session, admin: User, item: MenuItem, data: s.NutritionIn) -> None:
    """Create or replace the item's nutrition. Provenance follows the item's place."""
    if not plausible(
        Facts(data.calories_kcal, float(data.protein_g), float(data.carbs_g), float(data.fat_g))
    ):
        raise NutritionError(
            "Calories do not match protein, carbohydrate and fat (4/4/9 kcal per gram). "
            "Check the values and units.",
            details=[{"loc": ["body", "calories_kcal"], "msg": "Inconsistent with the macros."}],
        )
    place = db.get(FoodPlace, item.place_id)
    assert place is not None  # noqa: S101 - FK guarantees the place exists
    row = db.get(MenuItemNutrition, item.id, with_for_update=True)
    created = row is None
    if row is None:
        row = MenuItemNutrition(menu_item_id=item.id, place_id=item.place_id)
        db.add(row)
    for field, value in data.model_dump().items():
        setattr(row, field, value)
    row.recorded_by_id = admin.id
    row.is_synthetic = place.synthetic_dataset is not None
    row.synthetic_dataset = place.synthetic_dataset
    db.flush()
    record_audit(
        db,
        "nutrition.recorded" if created else "nutrition.updated",
        actor_id=admin.id,
        target_type="menu_item",
        target_id=item.id,
        details={"basis": data.basis.value, "calories_kcal": data.calories_kcal},
    )


def clear_nutrition(db: Session, admin: User, item: MenuItem) -> None:
    row = db.get(MenuItemNutrition, item.id, with_for_update=True)
    if row is None:
        return
    db.delete(row)
    db.flush()
    record_audit(
        db, "nutrition.removed", actor_id=admin.id, target_type="menu_item", target_id=item.id
    )


# ---- Public healthy-food list ----------------------------------------------------------------


def healthy_items(
    db: Session,
    scope: PlaceFilters,
    *,
    filters: list[HealthTag],
    budget_bdt: int | None,
    verified_only: bool,
    sort: s.HealthySort,
    limit: int,
    offset: int,
) -> s.HealthyItemsResponse:
    """Available items of visible published places that have recorded nutrition.

    All chosen tags must match (AND). Items without nutrition are never listed: unknown is not
    healthy. With a budget, items with an unknown price are left out.
    """
    stmt = (
        select(MenuItem, MenuItemNutrition, FoodPlace, PlaceCategory.name, CampusArea.name)
        .join(MenuItemNutrition, MenuItemNutrition.menu_item_id == MenuItem.id)
        .join(FoodPlace, FoodPlace.id == MenuItem.place_id)
        .join(PlaceCategory, PlaceCategory.id == FoodPlace.category_id)
        .outerjoin(CampusArea, CampusArea.id == FoodPlace.campus_area_id)
        .where(is_public(), MenuItem.archived_at.is_(None), MenuItem.is_available.is_(True))
    )
    if scope.institution_id is not None:
        stmt = stmt.where(FoodPlace.institution_id == scope.institution_id)
    if scope.datasets is not None:
        stmt = stmt.where(_datasets(FoodPlace.synthetic_dataset, scope.datasets))
    rows = db.execute(stmt).all()

    wanted = set(filters)
    matched: list[tuple[Any, ...]] = []
    for item, nutrition, place, category, area in rows:
        f = facts(nutrition)
        tags = tags_of(f, is_vegetarian=item.is_vegetarian, price_bdt=item.current_price_bdt)
        if not wanted <= tags:
            continue
        if budget_bdt is not None and (
            item.current_price_bdt is None or item.current_price_bdt > budget_bdt
        ):
            continue
        if verified_only and nutrition.basis != "verified":
            continue
        ppt = protein_per_taka(f, item.current_price_bdt)
        matched.append((item, nutrition, place, category, area, tags, ppt))

    def order(r: tuple[Any, ...]) -> tuple[float, str, str]:
        item, nutrition, ppt = r[0], r[1], r[6]
        value: float = {
            "price": float(item.current_price_bdt or "inf"),
            "protein": -float(nutrition.protein_g),
            "calories": float(nutrition.calories_kcal),
            "protein_per_taka": -(ppt if ppt is not None else -1.0),
        }[sort]
        return (value, item.name.lower(), str(item.id))

    matched.sort(key=order)
    page = matched[offset : offset + limit]
    return s.HealthyItemsResponse(
        filters=[t for t in HealthTag if t in wanted],
        rules=RULES,
        items=[
            s.HealthyItemOut(
                id=item.id,
                name=item.name,
                price_bdt=item.current_price_bdt,
                price_checked_at=item.price_last_verified_at,
                is_vegetarian=item.is_vegetarian,
                place=s.HealthyPlaceOut(
                    slug=place.slug,
                    name=place.name,
                    category_name=category,
                    area_name=area,
                    synthetic_dataset=place.synthetic_dataset,
                ),
                nutrition=nutrition_out(nutrition),
                tags=[t for t in HealthTag if t in tags],
                protein_per_taka=round(ppt, 3) if ppt is not None else None,
            )
            for item, nutrition, place, category, area, tags, ppt in page
        ],
        total=len(matched),
        limit=limit,
        offset=offset,
        items_with_nutrition=len(rows),
    )
