"""Public discovery (/places, /areas, /place-categories, /meal-categories) and admin catalogue
management (/admin/places, /admin/menu-items, /admin/areas)."""

from __future__ import annotations

import re
import uuid
from dataclasses import dataclass, replace
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from mealmind_api.core.config import Settings
from mealmind_api.core.errors import AppError
from mealmind_api.db.enums import PlaceStatus
from mealmind_api.modules.catalog import schemas as s
from mealmind_api.modules.catalog import service
from mealmind_api.modules.catalog.models import CampusArea
from mealmind_api.modules.geo.distance import (
    in_service_area,
    max_straight_line_for_minutes,
    round_coordinate,
)
from mealmind_api.modules.identity.deps import AdminAuth, CsrfProtected, DbDep, SettingsDep
from mealmind_api.modules.institutions.service import active_institution_id
from mealmind_api.schemas.common import Page
from mealmind_api.schemas.errors import error_responses

public_router = APIRouter(tags=["discovery"])


class LocationError(AppError):
    """A syntactically valid location that cannot be used (outside area / not surveyed)."""

    status_code = 422


@dataclass(frozen=True)
class Origin:
    latitude: float
    longitude: float
    source: Literal["coordinates", "area"]
    area: s.AreaOut | None = None


def public_scope(db: DbDep, settings: SettingsDep) -> service.PlaceFilters:
    """This deployment's institution plus the synthetic datasets it may show publicly."""
    return service.PlaceFilters(
        institution_id=active_institution_id(db, settings),
        datasets=settings.visible_synthetic_datasets,
    )


PublicScope = Annotated[service.PlaceFilters, Depends(public_scope)]


def resolve_origin(
    db: Session,
    settings: Settings,
    lat: float | None,
    lon: float | None,
    area_slug: str | None,
    scope: service.PlaceFilters | None = None,
) -> Origin | None:
    """Validate and resolve a user-chosen origin. Coordinates are rounded (privacy) and must
    be inside the service area; areas must have surveyed coordinates (never invented)."""
    if (lat is None) != (lon is None):
        raise service.field_error("near_lat", "Give near_lat and near_lon together.", "query")
    if lat is not None and area_slug:
        raise service.field_error("near_area", "Use either coordinates or near_area.", "query")
    if lat is not None and lon is not None:
        if not in_service_area(settings, lat, lon):
            raise LocationError(
                "That location is outside the area MealMind covers (around the University "
                "of Dhaka). Choose a campus area instead.",
                code="location_out_of_area",
                details=[{"loc": ["query", "near_lat"], "msg": "Outside the service area."}],
            )
        return Origin(
            round_coordinate(lat, settings), round_coordinate(lon, settings), "coordinates"
        )
    if area_slug:
        area = service.area_by_slug(db, area_slug, scope.institution_id if scope else None)
        if (
            scope is not None
            and scope.datasets is not None
            and area.synthetic_dataset is not None
            and area.synthetic_dataset not in scope.datasets
        ):
            raise service.field_error("area_slug", f"Unknown campus area '{area_slug}'.")
        if area.centroid is None:
            raise LocationError(
                f"The area '{area.name}' has no surveyed coordinates yet, so distances cannot "
                "be calculated from it. Use your location or pick a point on the map.",
                code="area_without_coordinates",
            )
        lat_v, lon_v = db.execute(
            select(service.lat_of(CampusArea.centroid), service.lon_of(CampusArea.centroid)).where(
                CampusArea.id == area.id
            )
        ).one()
        return Origin(
            float(lat_v),
            float(lon_v),
            "area",
            s.AreaOut(slug=area.slug, name=area.name, kind=area.kind),
        )
    return None


admin_router = APIRouter(prefix="/admin", tags=["admin catalogue"])

PUBLIC_ERRORS = error_responses(404, 422)
ADMIN_ERRORS = error_responses(401, 403, 404, 409, 422)
SlugQuery = Annotated[list[str], Query(max_length=20)]


# ---- Public ------------------------------------------------------------------------------


@dataclass(frozen=True)
class PlaceQuery:
    """Validated discovery filters shared by the list and map endpoints."""

    filters: service.PlaceFilters
    origin: Origin | None
    radius_m: int | None
    max_walk_minutes: int | None
    effective_radius_m: float | None


def place_query(
    db: DbDep,
    settings: SettingsDep,
    scope: PublicScope,
    q: Annotated[str | None, Query(min_length=1, max_length=100)] = None,
    area: SlugQuery = [],  # noqa: B006 - FastAPI query list default
    category: SlugQuery = [],  # noqa: B006
    status_filter: Annotated[list[PlaceStatus], Query(alias="status", max_length=3)] = [],  # noqa: B006
    price_min_bdt: Annotated[int | None, Query(ge=1, le=100_000)] = None,
    price_max_bdt: Annotated[int | None, Query(ge=1, le=100_000)] = None,
    budget_bdt: Annotated[int | None, Query(ge=1, le=100_000)] = None,
    near_lat: Annotated[float | None, Query(ge=-90, le=90)] = None,
    near_lon: Annotated[float | None, Query(ge=-180, le=180)] = None,
    near_area: Annotated[str | None, Query(max_length=64)] = None,
    radius_m: Annotated[int | None, Query(ge=50, le=50_000)] = None,
    max_walk_minutes: Annotated[int | None, Query(ge=1, le=60)] = None,
) -> PlaceQuery:
    if price_min_bdt is not None and price_max_bdt is not None and price_min_bdt > price_max_bdt:
        raise service.field_error(
            "price_min_bdt", "price_min_bdt must not exceed price_max_bdt.", "query"
        )
    for slug in (*area, *category, *((near_area,) if near_area else ())):
        if not re.fullmatch(r"[a-z0-9]+(-[a-z0-9]+)*", slug) or len(slug) > 64:
            raise service.field_error("area", f"Invalid slug '{slug[:64]}'.", "query")
    origin = resolve_origin(db, settings, near_lat, near_lon, near_area, scope)
    if origin is None and (radius_m is not None or max_walk_minutes is not None):
        raise service.field_error(
            "near_lat", "radius_m, max_walk_minutes and sort=nearest need a location.", "query"
        )
    radius: float | None = None
    if origin is not None:
        requested = radius_m or settings.nearby_default_radius_m
        if requested > settings.nearby_max_radius_m:
            raise service.field_error(
                "radius_m", f"radius_m must be at most {settings.nearby_max_radius_m}.", "query"
            )
        radius = float(requested)
        if max_walk_minutes is not None:
            radius = min(radius, max_straight_line_for_minutes(max_walk_minutes, settings))
    filters = service.PlaceFilters(
        q=q.strip() or None if q else None,
        areas=tuple(area),
        categories=tuple(category),
        statuses=tuple(status_filter),
        price_min_bdt=price_min_bdt,
        price_max_bdt=price_max_bdt,
        budget_bdt=budget_bdt,
        origin=(origin.latitude, origin.longitude) if origin else None,
        radius_m=radius,
        institution_id=scope.institution_id,
        datasets=scope.datasets,
    )
    return PlaceQuery(filters, origin, radius_m, max_walk_minutes, radius)


PlaceQueryDep = Annotated[PlaceQuery, Depends(place_query)]


def _location(db: Session, settings: Settings, query: PlaceQuery) -> s.LocationContext | None:
    origin, radius = query.origin, query.effective_radius_m
    if origin is None or radius is None:
        return None
    return s.LocationContext(
        origin_source=origin.source,
        area=origin.area,
        latitude=origin.latitude,
        longitude=origin.longitude,
        requested_radius_m=query.radius_m or settings.nearby_default_radius_m,
        effective_radius_m=round(radius),
        max_walk_minutes=query.max_walk_minutes,
        places_without_location=service.count_places_without_location(db, query.filters),
        estimation=s.EstimationInfo(
            walking_speed_mps=settings.walking_speed_mps,
            detour_factor=settings.walk_detour_factor,
        ),
    )


@public_router.get(
    "/places",
    response_model=s.PlaceListResponse,
    responses=PUBLIC_ERRORS,
    summary="Discover food places (published only), optionally near a location",
    description=(
        "**Budget/price semantics:** a place matches `budget_bdt`, `price_min_bdt` or "
        "`price_max_bdt` only if it has at least one *confirmed* item — available, not "
        "archived, with a **known** price — inside the bounds (`budget_bdt` and "
        "`price_max_bdt` combine as the lower cap; bounds are inclusive). Items with unknown "
        "prices never count as within budget.\n\n"
        "**Nearby:** give an origin with `near_lat`+`near_lon` (WGS84; inside the service "
        "area) or `near_area` (a campus area with surveyed coordinates). Results are limited "
        "to `radius_m` (straight line, PostGIS `ST_DWithin` on geography) and carry "
        "`distance` (straight-line meters + walking-time **estimate**). `max_walk_minutes` "
        "is converted to a straight-line radius with the same estimate "
        "(speed and detour factor in `location.estimation`); it is NOT based on routed "
        "walking times, which can be longer. Places without coordinates are excluded from "
        "nearby results and counted in `location.places_without_location`. "
        "`sort=nearest` requires an origin (ties: name, then id).\n\n"
        "**Search** `q` matches place names and current menu-item names. **Status** defaults "
        "to everything except `permanently_closed`."
    ),
)
def list_places(
    db: DbDep,
    settings: SettingsDep,
    query: PlaceQueryDep,
    sort: s.PlaceSort = "name",
    limit: Annotated[int, Query(ge=1, le=50)] = 20,
    offset: Annotated[int, Query(ge=0, le=10_000)] = 0,
) -> s.PlaceListResponse:
    if query.origin is None and sort == "nearest":
        raise service.field_error(
            "near_lat", "radius_m, max_walk_minutes and sort=nearest need a location.", "query"
        )
    filters = replace(query.filters, sort=sort)
    items, total = service.list_public_places(
        db, filters, limit=limit, offset=offset, settings=settings
    )
    return s.PlaceListResponse(
        items=items,
        total=total,
        limit=limit,
        offset=offset,
        sort=sort,
        location=_location(db, settings, query),
    )


@public_router.get(
    "/map/places",
    response_model=s.PlaceMapResponse,
    responses=PUBLIC_ERRORS,
    summary="Every matching place that has coordinates, for the map (same filters as /places)",
    description=(
        "Takes the same filters as `GET /places` but no paging: returns every matching "
        "published place **with coordinates**, ordered by name, up to "
        f"{service.MAP_PLACES_MAX} (`truncated` is true when more match). "
        "`places_without_location` counts matching places that cannot be shown on a map."
    ),
)
def map_places(db: DbDep, settings: SettingsDep, query: PlaceQueryDep) -> s.PlaceMapResponse:
    items, total, without = service.list_public_map_places(db, query.filters, settings=settings)
    return s.PlaceMapResponse(
        items=items,
        total=total,
        truncated=total > len(items),
        places_without_location=without,
        location=_location(db, settings, query),
    )


@public_router.get(
    "/places/{slug}",
    response_model=s.PlaceDetail,
    responses=PUBLIC_ERRORS,
    summary="Food place details (published only)",
)
def place_detail(slug: str, db: DbDep, scope: PublicScope) -> s.PlaceDetail:
    return service.get_public_place(db, slug, scope)


@public_router.get(
    "/places/{slug}/menu",
    response_model=s.MenuResponse,
    responses=PUBLIC_ERRORS,
    summary="Current menu (non-archived items; price null = unknown)",
)
def place_menu(slug: str, db: DbDep, scope: PublicScope) -> s.MenuResponse:
    return service.get_public_menu(db, slug, scope)


@public_router.get(
    "/places/{slug}/menu/{item_id}/prices",
    response_model=s.PublicPriceHistory,
    responses=PUBLIC_ERRORS,
    summary="Dated price history of one menu item (newest first, at most 24)",
)
def place_menu_item_prices(
    slug: str, item_id: uuid.UUID, db: DbDep, scope: PublicScope
) -> s.PublicPriceHistory:
    return service.get_public_price_history(db, slug, item_id, scope)


@public_router.get("/areas", response_model=list[s.AreaDetailOut], summary="Campus areas")
def areas(db: DbDep, scope: PublicScope) -> list[s.AreaDetailOut]:
    return service.list_areas(db, scope)


@public_router.get(
    "/place-categories", response_model=list[s.CategoryOut], summary="Food-place types"
)
def place_categories(db: DbDep) -> list[s.CategoryOut]:
    return service.list_place_categories(db)


@public_router.get(
    "/meal-categories", response_model=list[s.CategoryOut], summary="Menu meal categories"
)
def meal_categories(db: DbDep) -> list[s.CategoryOut]:
    return service.list_meal_categories(db)


# ---- Admin: places -----------------------------------------------------------------------


@admin_router.get(
    "/places",
    response_model=Page[s.AdminPlaceListItem],
    responses=ADMIN_ERRORS,
    summary="All places incl. drafts and archived",
)
def admin_list_places(
    db: DbDep,
    ctx: AdminAuth,
    q: Annotated[str | None, Query(max_length=100)] = None,
    visibility: Literal["draft", "published", "archived"] | None = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> Page[s.AdminPlaceListItem]:
    items, total = service.list_admin_places(
        db,
        institution_id=ctx.user.institution_id,
        q=q,
        visibility_filter=visibility,
        limit=limit,
        offset=offset,
    )
    return Page[s.AdminPlaceListItem](items=items, total=total, limit=limit, offset=offset)


@admin_router.post(
    "/places",
    response_model=s.AdminPlaceOut,
    status_code=status.HTTP_201_CREATED,
    dependencies=[CsrfProtected],
    responses=ADMIN_ERRORS,
    summary="Create a place (starts as an unpublished draft)",
)
def admin_create_place(
    body: s.PlaceCreate, db: DbDep, settings: SettingsDep, ctx: AdminAuth
) -> s.AdminPlaceOut:
    place = service.create_place(db, settings, ctx.user, body)
    db.commit()
    return service.admin_place_out(db, place)


@admin_router.get("/places/{place_id}", response_model=s.AdminPlaceOut, responses=ADMIN_ERRORS)
def admin_get_place(place_id: uuid.UUID, db: DbDep, ctx: AdminAuth) -> s.AdminPlaceOut:
    return service.admin_place_out(db, service.get_place(db, ctx.user.institution_id, place_id))


@admin_router.patch(
    "/places/{place_id}",
    response_model=s.AdminPlaceOut,
    dependencies=[CsrfProtected],
    responses=ADMIN_ERRORS,
)
def admin_update_place(
    place_id: uuid.UUID, body: s.PlaceUpdate, db: DbDep, settings: SettingsDep, ctx: AdminAuth
) -> s.AdminPlaceOut:
    place = service.update_place(
        db,
        settings,
        ctx.user,
        service.get_place(db, ctx.user.institution_id, place_id, lock=True),
        body,
    )
    db.commit()
    return service.admin_place_out(db, place)


def _lifecycle(action: Literal["publish", "unpublish", "archive", "restore"]):  # type: ignore[no-untyped-def]
    def endpoint(place_id: uuid.UUID, db: DbDep, ctx: AdminAuth) -> s.AdminPlaceOut:
        place = service.set_visibility(
            db,
            ctx.user,
            service.get_place(db, ctx.user.institution_id, place_id, lock=True),
            action,
        )
        db.commit()
        return service.admin_place_out(db, place)

    return endpoint


_LIFECYCLE: tuple[tuple[Literal["publish", "unpublish", "archive", "restore"], str], ...] = (
    ("publish", "Publish (visible in public discovery)"),
    ("unpublish", "Unpublish (back to draft)"),
    ("archive", "Archive instead of deleting (hidden everywhere public; restorable)"),
    ("restore", "Restore an archived place"),
)
for _action, _summary in _LIFECYCLE:
    admin_router.add_api_route(
        f"/places/{{place_id}}/{_action}",
        _lifecycle(_action),
        methods=["POST"],
        response_model=s.AdminPlaceOut,
        dependencies=[CsrfProtected],
        responses=ADMIN_ERRORS,
        summary=_summary,
        name=f"admin_place_{_action}",
    )


@admin_router.post(
    "/places/{place_id}/verify",
    response_model=s.AdminPlaceOut,
    dependencies=[CsrfProtected],
    responses=ADMIN_ERRORS,
    summary="Mark the place details verified now (note required)",
)
def admin_verify_place(
    place_id: uuid.UUID, body: s.VerifyRequest, db: DbDep, ctx: AdminAuth
) -> s.AdminPlaceOut:
    place = service.verify_place(
        db, ctx.user, service.get_place(db, ctx.user.institution_id, place_id, lock=True), body.note
    )
    db.commit()
    return service.admin_place_out(db, place)


# ---- Admin: menu items & prices ----------------------------------------------------------


@admin_router.get(
    "/places/{place_id}/menu-items",
    response_model=list[s.AdminMenuItemOut],
    responses=ADMIN_ERRORS,
    summary="All menu items incl. archived",
)
def admin_menu(place_id: uuid.UUID, db: DbDep, ctx: AdminAuth) -> list[s.AdminMenuItemOut]:
    return service.admin_menu(db, service.get_place(db, ctx.user.institution_id, place_id))


@admin_router.post(
    "/places/{place_id}/menu-items",
    response_model=s.AdminMenuItemOut,
    status_code=status.HTTP_201_CREATED,
    dependencies=[CsrfProtected],
    responses=ADMIN_ERRORS,
)
def admin_create_menu_item(
    place_id: uuid.UUID, body: s.MenuItemCreate, db: DbDep, settings: SettingsDep, ctx: AdminAuth
) -> s.AdminMenuItemOut:
    item = service.create_menu_item(
        db, settings, ctx.user, service.get_place(db, ctx.user.institution_id, place_id), body
    )
    db.commit()
    return service.admin_menu_item_out(db, item)


@admin_router.patch(
    "/menu-items/{item_id}",
    response_model=s.AdminMenuItemOut,
    dependencies=[CsrfProtected],
    responses=ADMIN_ERRORS,
    summary="Edit item details (prices change only via price observations)",
)
def admin_update_menu_item(
    item_id: uuid.UUID, body: s.MenuItemUpdate, db: DbDep, ctx: AdminAuth
) -> s.AdminMenuItemOut:
    item = service.update_menu_item(
        db, ctx.user, service.get_menu_item(db, ctx.user.institution_id, item_id, lock=True), body
    )
    db.commit()
    return service.admin_menu_item_out(db, item)


@admin_router.post(
    "/menu-items/{item_id}/prices",
    response_model=s.AdminMenuItemOut,
    status_code=status.HTTP_201_CREATED,
    dependencies=[CsrfProtected],
    responses=ADMIN_ERRORS,
    summary="Record a price observation (history is append-only)",
)
def admin_add_price(
    item_id: uuid.UUID, body: s.PriceObservationCreate, db: DbDep, ctx: AdminAuth
) -> s.AdminMenuItemOut:
    item = service.get_menu_item(db, ctx.user.institution_id, item_id, lock=True)
    service.add_price_observation(db, ctx.user, item, body)
    db.commit()
    return service.admin_menu_item_out(db, item)


@admin_router.get(
    "/menu-items/{item_id}/prices",
    response_model=list[s.PriceHistoryOut],
    responses=ADMIN_ERRORS,
    summary="Full price history (newest first)",
)
def admin_price_history(item_id: uuid.UUID, db: DbDep, ctx: AdminAuth) -> list[s.PriceHistoryOut]:
    return service.price_history(db, service.get_menu_item(db, ctx.user.institution_id, item_id))


@admin_router.post(
    "/menu-items/{item_id}/price/clear",
    response_model=s.AdminMenuItemOut,
    dependencies=[CsrfProtected],
    responses=ADMIN_ERRORS,
    summary="Mark the current price unknown (history kept)",
)
def admin_clear_price(
    item_id: uuid.UUID, body: s.ClearPriceRequest, db: DbDep, ctx: AdminAuth
) -> s.AdminMenuItemOut:
    item = service.clear_current_price(
        db,
        ctx.user,
        service.get_menu_item(db, ctx.user.institution_id, item_id, lock=True),
        body.reason,
    )
    db.commit()
    return service.admin_menu_item_out(db, item)


@admin_router.post(
    "/menu-items/{item_id}/archive",
    response_model=s.AdminMenuItemOut,
    dependencies=[CsrfProtected],
    responses=ADMIN_ERRORS,
)
def admin_archive_menu_item(item_id: uuid.UUID, db: DbDep, ctx: AdminAuth) -> s.AdminMenuItemOut:
    item = service.set_menu_item_archived(
        db, ctx.user, service.get_menu_item(db, ctx.user.institution_id, item_id, lock=True), True
    )
    db.commit()
    return service.admin_menu_item_out(db, item)


@admin_router.post(
    "/menu-items/{item_id}/restore",
    response_model=s.AdminMenuItemOut,
    dependencies=[CsrfProtected],
    responses=ADMIN_ERRORS,
)
def admin_restore_menu_item(item_id: uuid.UUID, db: DbDep, ctx: AdminAuth) -> s.AdminMenuItemOut:
    item = service.set_menu_item_archived(
        db, ctx.user, service.get_menu_item(db, ctx.user.institution_id, item_id, lock=True), False
    )
    db.commit()
    return service.admin_menu_item_out(db, item)


# ---- Admin: observations & areas ---------------------------------------------------------


@admin_router.get(
    "/places/{place_id}/observations",
    response_model=list[s.AdminObservationOut],
    responses=ADMIN_ERRORS,
)
def admin_observations(
    place_id: uuid.UUID, db: DbDep, ctx: AdminAuth
) -> list[s.AdminObservationOut]:
    return service.list_observations(db, service.get_place(db, ctx.user.institution_id, place_id))


@admin_router.post(
    "/places/{place_id}/observations",
    response_model=s.AdminObservationOut,
    status_code=status.HTTP_201_CREATED,
    dependencies=[CsrfProtected],
    responses=ADMIN_ERRORS,
    summary="Record a field observation (data team; not a student rating)",
)
def admin_create_observation(
    place_id: uuid.UUID, body: s.ObservationCreate, db: DbDep, ctx: AdminAuth
) -> s.AdminObservationOut:
    observation = service.create_observation(
        db, ctx.user, service.get_place(db, ctx.user.institution_id, place_id), body
    )
    db.commit()
    return s.AdminObservationOut.model_validate(observation, from_attributes=True)


@admin_router.post(
    "/areas",
    response_model=s.AreaDetailOut,
    status_code=status.HTTP_201_CREATED,
    dependencies=[CsrfProtected],
    responses=ADMIN_ERRORS,
)
def admin_create_area(
    body: s.AreaCreate, db: DbDep, settings: SettingsDep, ctx: AdminAuth
) -> s.AreaDetailOut:
    area = service.create_area(db, settings, ctx.user, body)
    db.commit()
    return service.area_out(db, area)


@admin_router.patch(
    "/areas/{slug}",
    response_model=s.AreaDetailOut,
    dependencies=[CsrfProtected],
    responses=ADMIN_ERRORS,
)
def admin_update_area(
    slug: str, body: s.AreaUpdate, db: DbDep, settings: SettingsDep, ctx: AdminAuth
) -> s.AreaDetailOut:
    area = service.update_area(db, settings, ctx.user, slug, body)
    db.commit()
    return service.area_out(db, area)
