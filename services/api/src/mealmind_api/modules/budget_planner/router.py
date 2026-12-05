"""Meal budget planner (Feature 09)."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Query, Response
from fastapi.exceptions import RequestValidationError
from pydantic import ValidationError

from mealmind_api.modules.budget_planner import schemas as s
from mealmind_api.modules.budget_planner import service
from mealmind_api.modules.catalog.router import PublicScope
from mealmind_api.modules.identity.deps import CsrfProtected, CurrentAuth, DbDep
from mealmind_api.schemas.errors import error_responses

router = APIRouter(tags=["budget planner"])
Pct = Annotated[int, Query(ge=0, le=100)]


@router.get(
    "/me/budget-plan",
    response_model=s.BudgetPlanOut,
    responses=error_responses(401),
    summary="Your saved meal budget plan, or the example allocation (saved=false)",
)
def get_plan(response: Response, db: DbDep, ctx: CurrentAuth) -> s.BudgetPlanOut:
    response.headers["Cache-Control"] = "private, no-store"
    return service.get_plan(db, ctx.user)


@router.put(
    "/me/budget-plan",
    response_model=s.BudgetPlanOut,
    dependencies=[CsrfProtected],
    responses=error_responses(401, 422),
    summary="Save your total food budget, number of days and meal shares (sum 100 %)",
)
def put_plan(
    body: s.BudgetPlanIn, response: Response, db: DbDep, ctx: CurrentAuth
) -> s.BudgetPlanOut:
    response.headers["Cache-Control"] = "private, no-store"
    out = service.save_plan(db, ctx.user, body)
    db.commit()
    return out


@router.delete(
    "/me/budget-plan",
    response_model=s.BudgetPlanOut,
    dependencies=[CsrfProtected],
    responses=error_responses(401),
    summary="Forget your plan (back to the example allocation)",
)
def delete_plan(response: Response, db: DbDep, ctx: CurrentAuth) -> s.BudgetPlanOut:
    response.headers["Cache-Control"] = "private, no-store"
    out = service.delete_plan(db, ctx.user)
    db.commit()
    return out


@router.get(
    "/budget-plan/options",
    response_model=s.BudgetOptionsOut,
    responses=error_responses(422),
    summary="Split a budget over days and meals, and show what each meal's amount buys",
)
def options(
    response: Response,
    db: DbDep,
    scope: PublicScope,
    total_bdt: Annotated[int, Query(ge=1, le=100_000)],
    days: Annotated[int, Query(ge=1, le=31)],
    breakfast_pct: Pct,
    lunch_pct: Pct,
    snacks_pct: Pct,
    dinner_pct: Pct,
) -> s.BudgetOptionsOut:
    try:
        data = s.BudgetPlanIn(
            total_bdt=total_bdt,
            days=days,
            shares=s.Shares(
                breakfast=breakfast_pct, lunch=lunch_pct, snacks=snacks_pct, dinner=dinner_pct
            ),
        )
    except ValidationError as exc:
        raise RequestValidationError(exc.errors(include_url=False)) from exc
    response.headers["Cache-Control"] = "public, max-age=60"
    return service.options(db, scope, data)
