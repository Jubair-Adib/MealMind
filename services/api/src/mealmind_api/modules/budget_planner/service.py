"""Meal budget planner (Feature 09): the saved plan and what each meal's budget buys.

What a meal's budget buys: available, priced menu items of visible published places whose
menu category is normally sold at that meal (the same mapping as meal plans, Feature 03;
items without a category count for lunch). Per place the dearest item still within the
amount is shown (the most that budget gets there). Places are ordered by their adjusted
rating (shrunk toward 3/5 with 5 pseudo-reviews, so one 5★ review does not win), then price.
When nothing fits, the cheapest recorded item for that meal gives the shortfall.
"""

from __future__ import annotations

import uuid
from collections import defaultdict
from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from mealmind_api.db.enums import MealTime
from mealmind_api.modules.budget_planner import schemas as s
from mealmind_api.modules.budget_planner.models import MealBudgetPlan
from mealmind_api.modules.budget_planner.rules import (
    DEFAULT_DAYS,
    DEFAULT_SHARES,
    DEFAULT_TOTAL,
    MEALS,
    allocate,
    per_day,
)
from mealmind_api.modules.canteen_demand.service import DEFAULT_MEALS, FALLBACK_MEALS
from mealmind_api.modules.catalog.models import (
    CampusArea,
    FoodPlace,
    MealCategory,
    MenuItem,
    PlaceRatingSummary,
)
from mealmind_api.modules.catalog.service import PlaceFilters, _datasets, confirmed_item, is_public
from mealmind_api.modules.identity.models import User

OPTIONS_PER_MEAL = 3
PRIOR_MEAN, PRIOR_K = 3.0, 5.0


def _shares(plan: MealBudgetPlan | None) -> s.Shares:
    if plan is None:
        return s.Shares(**{m.value: DEFAULT_SHARES[m] for m in MEALS})
    return s.Shares(
        breakfast=plan.breakfast_pct,
        lunch=plan.lunch_pct,
        snacks=plan.snacks_pct,
        dinner=plan.dinner_pct,
    )


def plan_out(plan: MealBudgetPlan | None) -> s.BudgetPlanOut:
    return allocation(
        plan.total_bdt if plan else DEFAULT_TOTAL,
        plan.days if plan else DEFAULT_DAYS,
        _shares(plan),
        saved=plan is not None,
        updated_at=plan.updated_at if plan else None,
    )


def allocation(
    total: int,
    days: int,
    shares: s.Shares,
    *,
    saved: bool = False,
    updated_at: datetime | None = None,
) -> s.BudgetPlanOut:
    day = per_day(total, days)
    amounts = allocate(day, shares.by_meal())
    return s.BudgetPlanOut(
        saved=saved,
        total_bdt=total,
        days=days,
        per_day_bdt=day,
        shares=shares,
        meals=[
            s.MealAmountOut(meal=m, share_pct=shares.by_meal()[m], amount_bdt=amounts[m])
            for m in MEALS
        ],
        updated_at=updated_at,
    )


def get_plan(db: Session, user: User) -> s.BudgetPlanOut:
    return plan_out(db.get(MealBudgetPlan, user.id))


def save_plan(db: Session, user: User, data: s.BudgetPlanIn) -> s.BudgetPlanOut:
    plan = db.get(MealBudgetPlan, user.id, with_for_update=True)
    if plan is None:
        plan = MealBudgetPlan(
            user_id=user.id,
            institution_id=user.institution_id,
            is_synthetic=user.is_synthetic,
            synthetic_dataset=user.synthetic_dataset,
        )
        db.add(plan)
    plan.total_bdt, plan.days = data.total_bdt, data.days
    plan.breakfast_pct = data.shares.breakfast
    plan.lunch_pct = data.shares.lunch
    plan.snacks_pct = data.shares.snacks
    plan.dinner_pct = data.shares.dinner
    db.flush()
    db.refresh(plan)
    return plan_out(plan)


def delete_plan(db: Session, user: User) -> s.BudgetPlanOut:
    plan = db.get(MealBudgetPlan, user.id)
    if plan is not None:
        db.delete(plan)
        db.flush()
    return plan_out(None)


# ---- What each meal's budget buys --------------------------------------------------------------


def meal_categories() -> dict[MealTime, list[str]]:
    out: dict[MealTime, list[str]] = {m: [] for m in MEALS}
    for slug, meals in DEFAULT_MEALS.items():
        for m in meals:
            if slug is not None:
                out[m].append(slug)
    return out


def _meals_of(category: str | None) -> tuple[MealTime, ...]:
    return DEFAULT_MEALS.get(category, FALLBACK_MEALS)


@dataclass(frozen=True)
class _Row:
    meal: MealTime
    item_id: uuid.UUID
    item_name: str
    price: int
    place: s.OptionPlaceOut
    adjusted: float


def _rows(db: Session, scope: PlaceFilters) -> list[_Row]:
    stmt = (
        select(
            MenuItem.id,
            MenuItem.name,
            MenuItem.current_price_bdt,
            MealCategory.slug,
            FoodPlace,
            CampusArea.name,
            PlaceRatingSummary.overall_sum,
            PlaceRatingSummary.review_count,
        )
        .join(FoodPlace, FoodPlace.id == MenuItem.place_id)
        .outerjoin(MealCategory, MealCategory.id == MenuItem.meal_category_id)
        .outerjoin(CampusArea, CampusArea.id == FoodPlace.campus_area_id)
        .outerjoin(PlaceRatingSummary, PlaceRatingSummary.place_id == FoodPlace.id)
        .where(is_public(), confirmed_item())
    )
    if scope.institution_id is not None:
        stmt = stmt.where(FoodPlace.institution_id == scope.institution_id)
    if scope.datasets is not None:
        stmt = stmt.where(_datasets(FoodPlace.synthetic_dataset, scope.datasets))
    out: list[_Row] = []
    for item_id, name, price, cat, place, area, total, count in db.execute(stmt).all():
        count = int(count or 0)
        avg = round(total / count, 1) if count else None
        adjusted = ((total or 0) + PRIOR_MEAN * PRIOR_K) / (count + PRIOR_K)
        info = s.OptionPlaceOut(
            id=place.id,
            slug=place.slug,
            name=place.name,
            area_name=area,
            rating_average=avg,
            rating_count=count,
            synthetic_dataset=place.synthetic_dataset,
        )
        out.extend(
            _Row(meal, item_id, name, int(price or 0), info, adjusted) for meal in _meals_of(cat)
        )
    return out


def options(db: Session, scope: PlaceFilters, data: s.BudgetPlanIn) -> s.BudgetOptionsOut:
    plan = allocation(data.total_bdt, data.days, data.shares)
    amounts = {m.meal: m.amount_bdt for m in plan.meals}
    by_meal: dict[MealTime, list[_Row]] = defaultdict(list)
    for row in _rows(db, scope):
        by_meal[row.meal].append(row)
    meals = []
    for meal in MEALS:
        amount = amounts[meal]
        rows = by_meal.get(meal, [])
        within = [r for r in rows if r.price <= amount]
        best: dict[uuid.UUID, _Row] = {}
        for r in within:
            cur = best.get(r.place.id)
            if cur is None or (r.price, r.item_name) > (cur.price, cur.item_name):
                best[r.place.id] = r
        ranked = sorted(
            best.values(), key=lambda r: (-r.adjusted, r.price, r.place.name.lower(), r.item_name)
        )
        cheapest = min((r.price for r in rows), default=None)
        meals.append(
            s.MealOptionsOut(
                meal=meal,
                amount_bdt=amount,
                items_within=len({r.item_id for r in within}),
                places_within=len(best),
                options=[
                    s.MealOptionOut(
                        item_id=r.item_id, item_name=r.item_name, price_bdt=r.price, place=r.place
                    )
                    for r in ranked[:OPTIONS_PER_MEAL]
                ],
                cheapest_bdt=cheapest,
                shortfall_bdt=cheapest - amount
                if cheapest is not None and not within and amount < cheapest
                else None,
            )
        )
    return s.BudgetOptionsOut(
        plan=plan, meals=meals, categories={m.value: c for m, c in meal_categories().items()}
    )
