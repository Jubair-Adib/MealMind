"""Healthy food mode (Feature 06): public list + admin nutrition facts per menu item."""

from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Query, Response

from mealmind_api.modules.catalog import schemas as cs
from mealmind_api.modules.catalog import service as catalog
from mealmind_api.modules.catalog.router import PublicScope
from mealmind_api.modules.identity.deps import AdminAuth, CsrfProtected, DbDep
from mealmind_api.modules.nutrition import schemas as s
from mealmind_api.modules.nutrition import service
from mealmind_api.modules.nutrition.rules import HealthTag
from mealmind_api.schemas.errors import error_responses

router = APIRouter(tags=["healthy food"])
admin_router = APIRouter(prefix="/admin", tags=["admin catalogue"])


@router.get(
    "/healthy-items",
    response_model=s.HealthyItemsResponse,
    responses=error_responses(422),
    summary="Menu items with recorded nutrition, filtered by healthy-food tags",
)
def healthy_items(
    response: Response,
    db: DbDep,
    scope: PublicScope,
    filters: Annotated[list[HealthTag], Query(max_length=6)] = [],  # noqa: B006
    budget_bdt: Annotated[int | None, Query(ge=10, le=5000)] = None,
    verified_only: bool = False,
    sort: s.HealthySort = "price",
    limit: Annotated[int, Query(ge=1, le=50)] = 20,
    offset: Annotated[int, Query(ge=0, le=10_000)] = 0,
) -> s.HealthyItemsResponse:
    response.headers["Cache-Control"] = "public, max-age=60"
    return service.healthy_items(
        db,
        scope,
        filters=filters,
        budget_bdt=budget_bdt,
        verified_only=verified_only,
        sort=sort,
        limit=limit,
        offset=offset,
    )


@admin_router.put(
    "/menu-items/{item_id}/nutrition",
    response_model=cs.AdminMenuItemOut,
    dependencies=[CsrfProtected],
    responses=error_responses(401, 403, 404, 422),
    summary="Record or replace the item's nutrition per serving (basis and source required)",
)
def put_nutrition(
    item_id: uuid.UUID, body: s.NutritionIn, db: DbDep, ctx: AdminAuth
) -> cs.AdminMenuItemOut:
    item = catalog.get_menu_item(db, ctx.user.institution_id, item_id, lock=True)
    service.set_nutrition(db, ctx.user, item, body)
    db.commit()
    return catalog.admin_menu_item_out(db, item)


@admin_router.delete(
    "/menu-items/{item_id}/nutrition",
    response_model=cs.AdminMenuItemOut,
    dependencies=[CsrfProtected],
    responses=error_responses(401, 403, 404),
    summary="Remove the item's nutrition (it then matches no nutrition filter)",
)
def delete_nutrition(item_id: uuid.UUID, db: DbDep, ctx: AdminAuth) -> cs.AdminMenuItemOut:
    item = catalog.get_menu_item(db, ctx.user.institution_id, item_id, lock=True)
    service.clear_nutrition(db, ctx.user, item)
    db.commit()
    return catalog.admin_menu_item_out(db, item)
