"""Student meal intentions: "I will probably eat this item here at this meal" (Feature 03).

* Non-binding: no payment, no order, no reservation. A plan only signals likely demand; the
  canteen demand forecast counts plans as pre-orders (``canteen_demand.service``).
* One plan per student, day and meal time; saving again replaces it, deleting withdraws it.
  Plans can be made from today up to ``PLAN_DAYS_AHEAD`` days ahead (Asia/Dhaka).
* Places: published, non-archived canteens and hall dining rooms of the deployment's
  institution that this deployment may show; items: available, non-archived.
* Provenance follows the student's account. Synthetic accounts never plan meals at real
  places, so real demand signals never contain synthetic plans.
"""

from __future__ import annotations

import uuid
from datetime import date, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from mealmind_api.core.config import Settings
from mealmind_api.core.errors import AppError, ForbiddenError, NotFoundError
from mealmind_api.db.enums import MealTime
from mealmind_api.modules.canteen_demand.models import CanteenSalesRecord, MealIntention
from mealmind_api.modules.canteen_demand.service import (
    DEFAULT_MEALS,
    DEMAND_CATEGORIES,
    FALLBACK_MEALS,
    MEAL_ORDER,
    today_dhaka,
)
from mealmind_api.modules.catalog.models import (
    CampusArea,
    FoodPlace,
    MealCategory,
    MenuItem,
    PlaceCategory,
)
from mealmind_api.modules.catalog.service import PlaceFilters, _datasets, is_public
from mealmind_api.modules.identity.models import User
from mealmind_api.modules.meal_plans import schemas as s

PLAN_DAYS_AHEAD = 7
RECENT_SALES_DAYS = 60


class MealPlanValidationError(AppError):
    status_code = 422
    code = "validation_error"


def _window() -> tuple[date, date]:
    today = today_dhaka()
    return today, today + timedelta(days=PLAN_DAYS_AHEAD)


def _check_day(day: date) -> None:
    first, last = _window()
    if not first <= day <= last:
        raise MealPlanValidationError(
            f"Choose a day from {first.isoformat()} to {last.isoformat()} (Asia/Dhaka)."
        )


def _places(db: Session, scope: PlaceFilters) -> list[tuple[FoodPlace, str, str | None]]:
    stmt = (
        select(FoodPlace, PlaceCategory.name, CampusArea.name)
        .join(PlaceCategory, PlaceCategory.id == FoodPlace.category_id)
        .outerjoin(CampusArea, CampusArea.id == FoodPlace.campus_area_id)
        .where(is_public(), PlaceCategory.slug.in_(DEMAND_CATEGORIES))
        .order_by(FoodPlace.name)
    )
    if scope.institution_id is not None:
        stmt = stmt.where(FoodPlace.institution_id == scope.institution_id)
    if scope.datasets is not None:
        stmt = stmt.where(_datasets(FoodPlace.synthetic_dataset, scope.datasets))
    return [(p, c, a) for p, c, a in db.execute(stmt).all()]


def _plannable(user: User, place: FoodPlace) -> bool:
    return not (user.is_synthetic and not place.is_synthetic)


def options(db: Session, scope: PlaceFilters, user: User) -> s.PlanOptionsOut:
    """Canteens and their items a student can plan a meal at, with each item's meal times."""
    places = [row for row in _places(db, scope) if _plannable(user, row[0])]
    ids = [p.id for p, _, _ in places]
    first, last = _window()
    items: dict[uuid.UUID, list[tuple[MenuItem, str | None]]] = {}
    recent: dict[uuid.UUID, set[MealTime]] = {}
    if ids:
        for item, slug in db.execute(
            select(MenuItem, MealCategory.slug)
            .outerjoin(MealCategory, MealCategory.id == MenuItem.meal_category_id)
            .where(
                MenuItem.place_id.in_(ids),
                MenuItem.archived_at.is_(None),
                MenuItem.is_available.is_(True),
            )
            .order_by(MenuItem.name)
        ).all():
            items.setdefault(item.place_id, []).append((item, slug))
        for item_id, meal in db.execute(
            select(CanteenSalesRecord.menu_item_id, CanteenSalesRecord.meal_time)
            .where(
                CanteenSalesRecord.place_id.in_(ids),
                CanteenSalesRecord.service_date >= first - timedelta(days=RECENT_SALES_DAYS),
            )
            .distinct()
        ).all():
            recent.setdefault(item_id, set()).add(meal)

    out: list[s.PlanPlaceOut] = []
    for place, category, area in places:
        plan_items = [
            s.PlanItemOut(
                id=item.id,
                name=item.name,
                price_bdt=item.current_price_bdt,
                meal_times=sorted(
                    set(DEFAULT_MEALS.get(slug, FALLBACK_MEALS)) | recent.get(item.id, set()),
                    key=MEAL_ORDER.__getitem__,
                ),
            )
            for item, slug in items.get(place.id, [])
        ]
        if plan_items:
            out.append(
                s.PlanPlaceOut(
                    id=place.id,
                    name=place.name,
                    slug=place.slug,
                    category_name=category,
                    area_name=area,
                    is_synthetic=place.is_synthetic,
                    synthetic_dataset=place.synthetic_dataset,
                    items=plan_items,
                )
            )
    return s.PlanOptionsOut(first_day=first, last_day=last, places=out)


def _out(row: MealIntention, place: FoodPlace, item: MenuItem) -> s.MealIntentionOut:
    return s.MealIntentionOut(
        service_date=row.service_date,
        meal_time=row.meal_time,
        place_id=place.id,
        place_name=place.name,
        place_slug=place.slug,
        menu_item_id=item.id,
        item_name=item.name,
        price_bdt=item.current_price_bdt,
        updated_at=row.updated_at,
    )


def list_mine(db: Session, user: User) -> list[s.MealIntentionOut]:
    """The student's plans from today on (past plans are kept as demand history, not shown)."""
    first, _ = _window()
    rows = db.execute(
        select(MealIntention, FoodPlace, MenuItem)
        .join(FoodPlace, FoodPlace.id == MealIntention.place_id)
        .join(MenuItem, MenuItem.id == MealIntention.menu_item_id)
        .where(MealIntention.user_id == user.id, MealIntention.service_date >= first)
    ).all()
    out = [_out(r, p, i) for r, p, i in rows]
    out.sort(key=lambda o: (o.service_date, MEAL_ORDER[o.meal_time]))
    return out


def _item_meal_times(db: Session, item: MenuItem) -> set[MealTime]:
    """Meal times ``options()`` offers for an item: category defaults plus recent sales."""
    slug = (
        db.execute(
            select(MealCategory.slug).where(MealCategory.id == item.meal_category_id)
        ).scalar_one_or_none()
        if item.meal_category_id is not None
        else None
    )
    first, _ = _window()
    recent = db.execute(
        select(CanteenSalesRecord.meal_time)
        .where(
            CanteenSalesRecord.menu_item_id == item.id,
            CanteenSalesRecord.service_date >= first - timedelta(days=RECENT_SALES_DAYS),
        )
        .distinct()
    ).scalars()
    return set(DEFAULT_MEALS.get(slug, FALLBACK_MEALS)) | set(recent)


def save(
    db: Session,
    settings: Settings,
    scope: PlaceFilters,
    user: User,
    day: date,
    meal: MealTime,
    data: s.MealIntentionIn,
) -> s.MealIntentionOut:
    _check_day(day)
    # Plans count as pre-orders in canteen forecasts: same rule as reviews against throwaway
    # accounts.
    if settings.review_requires_verified_email and user.email_verified_at is None:
        raise ForbiddenError("Confirm your email address before planning meals.")
    place = next((p for p, _, _ in _places(db, scope) if p.id == data.place_id), None)
    if place is None or place.institution_id != user.institution_id:
        raise NotFoundError("Canteen not found.")
    if not _plannable(user, place):
        raise ForbiddenError("Demonstration accounts cannot plan meals at real canteens.")
    item = db.get(MenuItem, data.menu_item_id)
    if (
        item is None
        or item.place_id != place.id
        or item.archived_at is not None
        or not item.is_available
    ):
        raise NotFoundError("Menu item not found at this canteen.")
    if meal not in _item_meal_times(db, item):
        raise MealPlanValidationError(f"{item.name} is not served at {meal.value} here.")

    row = db.execute(
        select(MealIntention).where(
            MealIntention.user_id == user.id,
            MealIntention.service_date == day,
            MealIntention.meal_time == meal,
        )
    ).scalar_one_or_none()
    if row is None:
        row = MealIntention(
            institution_id=user.institution_id,
            user_id=user.id,
            service_date=day,
            meal_time=meal,
            is_synthetic=user.is_synthetic,
            synthetic_dataset=user.synthetic_dataset,
        )
        db.add(row)
    row.place_id, row.menu_item_id = place.id, item.id
    db.flush()
    db.refresh(row)
    return _out(row, place, item)


def withdraw(db: Session, user: User, day: date, meal: MealTime) -> None:
    row = db.execute(
        select(MealIntention).where(
            MealIntention.user_id == user.id,
            MealIntention.service_date == day,
            MealIntention.meal_time == meal,
        )
    ).scalar_one_or_none()
    if row is None:
        raise NotFoundError("You have no plan for that meal.")
    if day < today_dhaka():
        raise MealPlanValidationError("Past plans cannot be changed.")
    db.delete(row)
    db.flush()
