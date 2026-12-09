"""Student endpoints: plan your next meal (non-binding meal intentions, Feature 03)."""

from __future__ import annotations

from datetime import date

from fastapi import APIRouter, Response, status

from mealmind_api.db.enums import MealTime
from mealmind_api.modules.catalog.router import PublicScope
from mealmind_api.modules.identity.deps import CsrfProtected, CurrentAuth, DbDep, SettingsDep
from mealmind_api.modules.meal_plans import schemas as s
from mealmind_api.modules.meal_plans import service
from mealmind_api.schemas.errors import error_responses

router = APIRouter(tags=["meal plans"])
PRIVATE = "private, no-store"


@router.get(
    "/meal-plans/options",
    response_model=s.PlanOptionsOut,
    responses=error_responses(401),
    summary="Canteens, items and meal times you can plan a meal for",
)
def get_options(
    response: Response, db: DbDep, scope: PublicScope, ctx: CurrentAuth
) -> s.PlanOptionsOut:
    response.headers["Cache-Control"] = PRIVATE
    return service.options(db, scope, ctx.user)


@router.get(
    "/me/meal-intentions",
    response_model=list[s.MealIntentionOut],
    responses=error_responses(401),
    summary="Your meal plans from today on",
)
def list_intentions(response: Response, db: DbDep, ctx: CurrentAuth) -> list[s.MealIntentionOut]:
    response.headers["Cache-Control"] = PRIVATE
    return service.list_mine(db, ctx.user)


@router.put(
    "/me/meal-intentions/{day}/{meal_time}",
    response_model=s.MealIntentionOut,
    responses=error_responses(401, 403, 404, 422),
    dependencies=[CsrfProtected],
    summary="Plan (or change) what you will probably eat at one meal (no payment, no order)",
)
def put_intention(
    day: date,
    meal_time: MealTime,
    body: s.MealIntentionIn,
    response: Response,
    db: DbDep,
    settings: SettingsDep,
    scope: PublicScope,
    ctx: CurrentAuth,
) -> s.MealIntentionOut:
    response.headers["Cache-Control"] = PRIVATE
    out = service.save(db, settings, scope, ctx.user, day, meal_time, body)
    db.commit()
    return out


@router.delete(
    "/me/meal-intentions/{day}/{meal_time}",
    status_code=status.HTTP_204_NO_CONTENT,
    responses=error_responses(401, 404, 422),
    dependencies=[CsrfProtected],
    summary="Withdraw your plan for one meal",
)
def delete_intention(day: date, meal_time: MealTime, db: DbDep, ctx: CurrentAuth) -> Response:
    service.withdraw(db, ctx.user, day, meal_time)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
