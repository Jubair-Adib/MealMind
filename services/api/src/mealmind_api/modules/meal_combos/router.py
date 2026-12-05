"""Public endpoint: smart meal combo within a budget (Feature 04). No sign-in needed."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Query, Response

from mealmind_api.modules.catalog.router import PublicScope
from mealmind_api.modules.identity.deps import DbDep
from mealmind_api.modules.meal_combos import schemas as s
from mealmind_api.modules.meal_combos import service
from mealmind_api.modules.meal_combos.combos import FoodGroup
from mealmind_api.schemas.errors import error_responses

router = APIRouter(tags=["meal combos"])


@router.get(
    "/meal-combos",
    response_model=s.ComboResponse,
    responses=error_responses(422),
    summary="Cheapest combo per place that covers the wanted food groups within a budget",
)
def get_combos(
    response: Response,
    db: DbDep,
    scope: PublicScope,
    budget_bdt: Annotated[int, Query(ge=10, le=1000, description="Hard limit, whole taka.")],
    groups: Annotated[
        list[FoodGroup], Query(min_length=1, max_length=4, description="Wanted food groups.")
    ] = [FoodGroup.RICE, FoodGroup.PROTEIN, FoodGroup.VEGETABLE, FoodGroup.DAL],  # noqa: B006
    limit: Annotated[int, Query(ge=1, le=20)] = 5,
) -> s.ComboResponse:
    response.headers["Cache-Control"] = "public, max-age=60"
    return service.suggest(db, scope, budget_bdt, groups, limit)
