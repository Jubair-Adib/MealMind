"""Canteen demand endpoints for admins (every canteen) and canteen managers (assigned canteens).

Record sales and pre-orders, forecast a day, and see a day's dashboard. Admins also assign
canteen managers. Managers get 404 for canteens that are not theirs.
"""

from __future__ import annotations

import uuid
from datetime import date
from typing import Annotated

from fastapi import APIRouter, Query, Response, status

from mealmind_api.modules.canteen_demand import managers, service
from mealmind_api.modules.canteen_demand import schemas as s
from mealmind_api.modules.identity.deps import (
    AdminAuth,
    CanteenAuth,
    CsrfProtected,
    DbDep,
    SettingsDep,
)
from mealmind_api.schemas.errors import error_responses

router = APIRouter(prefix="/admin/canteen-demand", tags=["admin: canteen demand"])
Cost = Annotated[float, Query(gt=0, le=10)]


def _no_store(response: Response) -> None:
    response.headers["Cache-Control"] = "private, no-store"


@router.get(
    "/places",
    response_model=list[s.DemandPlaceOut],
    responses=error_responses(401, 403),
    summary="Canteens and hall dining rooms with their recorded sales history",
)
def list_places(
    response: Response, db: DbDep, settings: SettingsDep, ctx: CanteenAuth
) -> list[s.DemandPlaceOut]:
    _no_store(response)
    return managers.places_for(db, settings, ctx.user)


@router.get(
    "/places/{place_id}/days/{day}",
    response_model=s.DaySheetOut,
    responses=error_responses(401, 403, 404, 422),
    summary="Sales, pre-orders and calendar flags recorded for one day",
)
def get_day(
    place_id: uuid.UUID,
    day: date,
    response: Response,
    db: DbDep,
    settings: SettingsDep,
    ctx: CanteenAuth,
) -> s.DaySheetOut:
    _no_store(response)
    managers.check_access(db, ctx.user, place_id)
    return service.day_sheet(db, settings, ctx.user.institution_id, place_id, day)


@router.put(
    "/places/{place_id}/days/{day}",
    response_model=s.DaySheetOut,
    responses=error_responses(401, 403, 404, 422),
    dependencies=[CsrfProtected],
    summary="Record (or clear) a day's sales and pre-orders, and its calendar flags",
)
def put_day(
    place_id: uuid.UUID,
    day: date,
    body: s.DaySheetIn,
    response: Response,
    db: DbDep,
    settings: SettingsDep,
    ctx: CanteenAuth,
) -> s.DaySheetOut:
    _no_store(response)
    managers.check_access(db, ctx.user, place_id)
    service.save_day(db, settings, ctx.user.institution_id, place_id, day, body, ctx.user.id)
    db.commit()
    return service.day_sheet(db, settings, ctx.user.institution_id, place_id, day)


@router.get(
    "/places/{place_id}/forecast",
    response_model=s.ForecastOut,
    responses=error_responses(401, 403, 404, 422),
    summary="Predicted demand, range and recommended preparation for a service day",
)
def get_forecast(
    place_id: uuid.UUID,
    response: Response,
    db: DbDep,
    settings: SettingsDep,
    ctx: CanteenAuth,
    target_date: Annotated[
        date | None, Query(description="Default: the day after the latest sales, or tomorrow.")
    ] = None,
    shortage_cost: Cost = 1.5,
    waste_cost: Cost = 1.0,
) -> s.ForecastOut:
    _no_store(response)
    managers.check_access(db, ctx.user, place_id)
    return service.forecast(
        db,
        settings,
        ctx.user.institution_id,
        place_id,
        target_date=target_date,
        shortage_cost=shortage_cost,
        waste_cost=waste_cost,
    )


@router.get(
    "/places/{place_id}/dashboard",
    response_model=s.DashboardOut,
    responses=error_responses(401, 403, 404, 422),
    summary="One day's meals sold, estimated revenue, leftovers, rating and sales per item",
)
def get_dashboard(
    place_id: uuid.UUID,
    response: Response,
    db: DbDep,
    settings: SettingsDep,
    ctx: CanteenAuth,
    day: Annotated[
        date | None, Query(description="Default: today if recorded, else the latest recorded day.")
    ] = None,
) -> s.DashboardOut:
    _no_store(response)
    return managers.dashboard(db, settings, ctx.user, place_id, day)


@router.get(
    "/places/{place_id}/managers",
    response_model=list[s.ManagerOut],
    responses=error_responses(401, 403, 404),
    summary="Canteen managers of a canteen (admin only)",
)
def get_managers(
    place_id: uuid.UUID, response: Response, db: DbDep, settings: SettingsDep, ctx: AdminAuth
) -> list[s.ManagerOut]:
    _no_store(response)
    return managers.list_managers(db, settings, ctx.user, place_id)


@router.post(
    "/places/{place_id}/managers",
    response_model=list[s.ManagerOut],
    responses=error_responses(401, 403, 404, 409, 422),
    dependencies=[CsrfProtected],
    summary="Make a student of your institution a manager of this canteen (admin only)",
)
def post_manager(
    place_id: uuid.UUID,
    body: s.ManagerAssignIn,
    response: Response,
    db: DbDep,
    settings: SettingsDep,
    ctx: AdminAuth,
) -> list[s.ManagerOut]:
    _no_store(response)
    managers.assign_manager(db, settings, ctx.user, place_id, body.email)
    db.commit()
    return managers.list_managers(db, settings, ctx.user, place_id)


@router.delete(
    "/places/{place_id}/managers/{user_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    responses=error_responses(401, 403, 404),
    dependencies=[CsrfProtected],
    summary="Remove a manager from this canteen (their last canteen makes them a student again)",
)
def delete_manager(
    place_id: uuid.UUID, user_id: uuid.UUID, db: DbDep, settings: SettingsDep, ctx: AdminAuth
) -> Response:
    managers.remove_manager(db, settings, ctx.user, place_id, user_id)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
