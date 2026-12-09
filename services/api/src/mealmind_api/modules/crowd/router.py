"""Live crowd and waiting time (Feature 07)."""

from __future__ import annotations

from fastapi import APIRouter, Response, status

from mealmind_api.core.errors import NotFoundError
from mealmind_api.modules.catalog import service as catalog
from mealmind_api.modules.catalog.router import PublicScope
from mealmind_api.modules.crowd import schemas as s
from mealmind_api.modules.crowd import service
from mealmind_api.modules.identity.deps import (
    CsrfProtected,
    CurrentAuth,
    DbDep,
    OptionalAuth,
    SettingsDep,
)
from mealmind_api.schemas.errors import error_responses

router = APIRouter(tags=["crowd"])


@router.get(
    "/crowd",
    response_model=s.CrowdListOut,
    summary="Live crowd and estimated waiting time of places reported in the last 30 minutes",
)
def crowd(response: Response, db: DbDep, scope: PublicScope) -> s.CrowdListOut:
    response.headers["Cache-Control"] = "no-store"
    return service.crowd_list(db, scope)


@router.get(
    "/places/{slug}/crowd",
    response_model=s.PlaceCrowdOut,
    responses=error_responses(404),
    summary="One place's live crowd status, and whether you can report it",
)
def place_crowd(
    slug: str,
    response: Response,
    db: DbDep,
    settings: SettingsDep,
    scope: PublicScope,
    ctx: OptionalAuth,
) -> s.PlaceCrowdOut:
    response.headers["Cache-Control"] = "private, no-store"
    place = catalog.public_place_by_slug(db, slug, scope)
    if place is None:
        raise NotFoundError("Food place not found.")
    return s.PlaceCrowdOut(
        status=service.status_out(service.place_status(db, place)),
        you=service.you(db, settings, ctx.user, place) if ctx else None,
    )


@router.post(
    "/places/{slug}/crowd-reports",
    response_model=s.PlaceCrowdOut,
    status_code=status.HTTP_201_CREATED,
    dependencies=[CsrfProtected],
    responses=error_responses(401, 403, 404, 422, 429),
    summary="Report how crowded a place is now and the waiting time",
)
def report_crowd(
    slug: str,
    body: s.CrowdReportIn,
    response: Response,
    db: DbDep,
    settings: SettingsDep,
    scope: PublicScope,
    ctx: CurrentAuth,
) -> s.PlaceCrowdOut:
    response.headers["Cache-Control"] = "private, no-store"
    place = catalog.public_place_by_slug(db, slug, scope)
    if place is None or place.institution_id != ctx.user.institution_id:
        raise NotFoundError("Food place not found.")
    service.report(db, settings, ctx.user, place, body)
    db.commit()
    return s.PlaceCrowdOut(
        status=service.status_out(service.place_status(db, place)),
        you=service.you(db, settings, ctx.user, place),
    )
