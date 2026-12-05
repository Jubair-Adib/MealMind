"""Smart meal combos across places (Feature 04): the best combo per place, best places first.

Only published places this deployment may show, and only available, non-archived items with a
known price take part (an unknown price is never treated as affordable). A combo comes from a
single place: a student eats in one place. Places are ranked by wanted groups covered (more
first), then total price (cheaper first), then rating (higher first, more reviews first), then
name.
"""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Literal

from sqlalchemy import select
from sqlalchemy.orm import Session

from mealmind_api.db.enums import NutritionBasis
from mealmind_api.modules.catalog.models import (
    CampusArea,
    FoodPlace,
    MenuItem,
    PlaceCategory,
    PlaceRatingSummary,
)
from mealmind_api.modules.catalog.service import PlaceFilters, _datasets, confirmed_item, is_public
from mealmind_api.modules.meal_combos import schemas as s
from mealmind_api.modules.meal_combos.combos import (
    GROUP_ORDER,
    Combo,
    FoodGroup,
    Item,
    best_combo,
    groups_of,
)
from mealmind_api.modules.nutrition.models import MenuItemNutrition


def suggest(
    db: Session, scope: PlaceFilters, budget_bdt: int, wanted: list[FoodGroup], limit: int
) -> s.ComboResponse:
    wanted = [g for g in GROUP_ORDER if g in set(wanted)]
    stmt = (
        select(MenuItem, FoodPlace)
        .join(FoodPlace, FoodPlace.id == MenuItem.place_id)
        .where(is_public(), confirmed_item(), MenuItem.current_price_bdt <= budget_bdt)
    )
    if scope.institution_id is not None:
        stmt = stmt.where(FoodPlace.institution_id == scope.institution_id)
    if scope.datasets is not None:
        stmt = stmt.where(_datasets(FoodPlace.synthetic_dataset, scope.datasets))

    menus: dict[uuid.UUID, list[Item]] = {}
    places: dict[uuid.UUID, FoodPlace] = {}
    checked: dict[uuid.UUID, datetime | None] = {}
    for item, place in db.execute(stmt).all():
        groups = groups_of(item.name)
        if not groups & set(wanted) or item.current_price_bdt is None:
            continue
        places[place.id] = place
        checked[item.id] = item.price_last_verified_at
        menus.setdefault(place.id, []).append(
            Item(item.id, item.name, item.current_price_bdt, groups)
        )

    found: list[tuple[uuid.UUID, Combo]] = []
    for place_id, menu in menus.items():
        combo = best_combo(menu, budget_bdt, wanted)
        if combo is not None:
            found.append((place_id, combo))
    if not found:
        return s.ComboResponse(
            budget_bdt=budget_bdt, wanted=wanted, places_considered=len(menus), combos=[]
        )

    ids = [pid for pid, _ in found]
    meta = {
        pid: (cat, area, summary)
        for pid, cat, area, summary in db.execute(
            select(FoodPlace.id, PlaceCategory.name, CampusArea.name, PlaceRatingSummary)
            .join(PlaceCategory, PlaceCategory.id == FoodPlace.category_id)
            .outerjoin(CampusArea, CampusArea.id == FoodPlace.campus_area_id)
            .outerjoin(PlaceRatingSummary, PlaceRatingSummary.place_id == FoodPlace.id)
            .where(FoodPlace.id.in_(ids))
        ).all()
    }

    def rating(pid: uuid.UUID) -> tuple[float | None, int]:
        summary = meta[pid][2]
        if summary is None or summary.review_count == 0:
            return None, 0
        return round(summary.overall_sum / summary.review_count, 1), summary.review_count

    def rank(entry: tuple[uuid.UUID, Combo]) -> tuple[int, int, float, int, str]:
        pid, combo = entry
        avg, count = rating(pid)
        return (
            -len(combo.covered),
            combo.total_bdt,
            -(avg or 0.0),
            -count,
            places[pid].name.lower(),
        )

    found.sort(key=rank)
    chosen_ids = [i.id for _, combo in found[:limit] for i in combo.items]
    nutrition = {
        n.menu_item_id: n
        for n in db.execute(
            select(MenuItemNutrition).where(MenuItemNutrition.menu_item_id.in_(chosen_ids))
        ).scalars()
    }

    def protein(combo: Combo) -> tuple[float | None, Literal["estimate", "verified"] | None]:
        rows = [nutrition.get(i.id) for i in combo.items]
        known = [r for r in rows if r is not None]
        if len(known) != len(rows):
            return None, None
        verified = all(r.basis == NutritionBasis.VERIFIED for r in known)
        return round(sum(float(r.protein_g) for r in known), 1), (
            "verified" if verified else "estimate"
        )

    out = []
    for pid, combo in found[:limit]:
        place = places[pid]
        avg, count = rating(pid)
        out.append(
            s.ComboOut(
                place=s.ComboPlaceOut(
                    id=place.id,
                    slug=place.slug,
                    name=place.name,
                    category_name=meta[pid][0],
                    area_name=meta[pid][1],
                    rating_average=avg,
                    rating_count=count,
                    synthetic_dataset=place.synthetic_dataset,
                ),
                items=[
                    s.ComboItemOut(
                        id=i.id,
                        name=i.name,
                        price_bdt=i.price_bdt,
                        price_checked_at=checked[i.id],
                        groups=[g for g in wanted if g in i.groups],
                    )
                    for i in combo.items
                ],
                total_bdt=combo.total_bdt,
                saved_bdt=budget_bdt - combo.total_bdt,
                covered=[g for g in wanted if g in combo.covered],
                missing=[g for g in wanted if g not in combo.covered],
                protein_g=protein(combo)[0],
                protein_basis=protein(combo)[1],
            )
        )
    return s.ComboResponse(
        budget_bdt=budget_bdt, wanted=wanted, places_considered=len(menus), combos=out
    )
