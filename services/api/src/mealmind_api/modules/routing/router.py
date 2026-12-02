"""/api/v1/places/{slug}/walking-route and /api/v1/routing/status."""

from __future__ import annotations

from typing import Annotated, cast

from fastapi import APIRouter, Query, Request
from sqlalchemy import select

from mealmind_api.core.errors import AppError, NotFoundError
from mealmind_api.modules.catalog import service as catalog
from mealmind_api.modules.catalog.models import FoodPlace
from mealmind_api.modules.catalog.router import PublicScope, resolve_origin
from mealmind_api.modules.identity.deps import DbDep, SettingsDep, client_ip
from mealmind_api.modules.identity.rate_limit import enforce_rate_limit
from mealmind_api.modules.routing import service
from mealmind_api.modules.routing.cache import TTLCache
from mealmind_api.modules.routing.providers import LatLon, RoutedPath, RoutingProvider
from mealmind_api.schemas.errors import error_responses

router = APIRouter(tags=["routing"])


def get_provider(request: Request) -> RoutingProvider | None:
    return cast("RoutingProvider | None", request.app.state.routing_provider)


def get_cache(request: Request) -> TTLCache[RoutedPath]:
    return cast("TTLCache[RoutedPath]", request.app.state.route_cache)


class DestinationError(AppError):
    status_code = 422
    code = "destination_without_location"


@router.get(
    "/places/{slug}/walking-route",
    response_model=service.RouteResponse,
    responses=error_responses(404, 422, 429),
    summary="Walking route (or labelled straight-line estimate) to a published place",
    description=(
        "Origin: `from_lat`+`from_lon` (rounded to ~11 m, must be inside the service area) or "
        "`from_area`. Uses the configured pedestrian routing provider server-side. If routing "
        "is not configured, fails, is over budget, or the place is more than "
        "`ROUTING_MAX_STRAIGHT_LINE_M` away, the response is a **straight-line estimate** "
        "(`method=straight_line_estimate`, `fallback_reason` set, `geometry=null`). Rate-limited "
        "per client IP; successful routes are cached in memory."
    ),
)
def walking_route(
    slug: str,
    request: Request,
    db: DbDep,
    settings: SettingsDep,
    scope: PublicScope,
    from_lat: Annotated[float | None, Query(ge=-90, le=90)] = None,
    from_lon: Annotated[float | None, Query(ge=-180, le=180)] = None,
    from_area: Annotated[
        str | None, Query(max_length=64, pattern=r"^[a-z0-9]+(-[a-z0-9]+)*$")
    ] = None,
) -> service.RouteResponse:
    enforce_rate_limit(
        db,
        settings,
        scope="route:ip",
        key=client_ip(request, settings),
        limit=settings.route_requests_per_ip,
    )
    origin = resolve_origin(db, settings, from_lat, from_lon, from_area, scope)
    if origin is None:
        raise catalog.field_error("from_lat", "Give from_lat+from_lon or from_area.", "query")
    place = catalog.public_place_by_slug(db, slug, scope)
    if place is None:
        raise NotFoundError("Food place not found.")
    if place.location is None:
        raise DestinationError("This place has no surveyed coordinates yet.")
    lat, lon = db.execute(
        select(catalog.lat_of(FoodPlace.location), catalog.lon_of(FoodPlace.location)).where(
            FoodPlace.id == place.id
        )
    ).one()
    return service.walking_route(
        db,
        settings,
        get_provider(request),
        get_cache(request),
        slug=place.slug,
        origin=LatLon(origin.latitude, origin.longitude),
        origin_source=origin.source,
        destination=LatLon(float(lat), float(lon)),
    )


@router.get(
    "/routing/status",
    response_model=service.RoutingStatus,
    summary="Which routing provider is active (never exposes credentials)",
)
def routing_status(request: Request, settings: SettingsDep) -> service.RoutingStatus:
    return service.routing_status(settings, get_provider(request))
