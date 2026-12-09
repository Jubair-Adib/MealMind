"""Catalogue domain logic: public discovery queries and admin management."""

from __future__ import annotations

import re
import unicodedata
import uuid
from dataclasses import dataclass, replace
from datetime import UTC, datetime
from typing import Any, Literal

from sqlalchemy import (
    ColumnElement,
    Select,
    and_,
    cast,
    exists,
    func,
    or_,
    select,
    text,
)
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from mealmind_api.core.config import Settings
from mealmind_api.core.errors import AppError, ConflictError, NotFoundError
from mealmind_api.db.enums import (
    DataSource,
    PlaceStatus,
    RecordVerificationStatus,
    SyntheticDataset,
)
from mealmind_api.db.types import GeographyPoint
from mealmind_api.modules.audit.service import record_audit
from mealmind_api.modules.catalog import schemas as s
from mealmind_api.modules.catalog.models import (
    CampusArea,
    FieldObservation,
    FoodPlace,
    MealCategory,
    MenuItem,
    MenuItemPriceHistory,
    PlaceCategory,
    PlaceRatingSummary,
)
from mealmind_api.modules.geo.distance import estimate_walk, minutes_label
from mealmind_api.modules.identity.models import User
from mealmind_api.modules.nutrition.facts import nutrition_out
from mealmind_api.modules.nutrition.models import MenuItemNutrition

Visibility = Literal["draft", "published", "archived"]


class ValidationAppError(AppError):
    status_code = 422
    code = "validation_error"


def now() -> datetime:
    return datetime.now(UTC)


def field_error(field: str, message: str, location: str = "body") -> ValidationAppError:
    return ValidationAppError(
        "Request validation failed.",
        details=[{"loc": [location, field], "msg": message, "type": "value_error"}],
    )


# ---- Geography ---------------------------------------------------------------------------


def check_bounds(settings: Settings, lat: float, lon: float, field: str = "latitude") -> None:
    if not (
        settings.geo_lat_min <= lat <= settings.geo_lat_max
        and settings.geo_lon_min <= lon <= settings.geo_lon_max
    ):
        raise field_error(
            field,
            f"Coordinates must be within the Dhaka service area (lat {settings.geo_lat_min}-"
            f"{settings.geo_lat_max}, lon {settings.geo_lon_min}-{settings.geo_lon_max}). "
            "Check that latitude and longitude are not swapped.",
        )


def point(lat: float, lon: float) -> ColumnElement[Any]:
    """WGS84 point (note PostGIS order: longitude, latitude)."""
    return cast(func.ST_SetSRID(func.ST_MakePoint(lon, lat), 4326), GeographyPoint())


def _set_provenance(target: Any, data: Any | None) -> None:
    """Coordinates always carry how/when/how accurately they were measured."""
    target.location_method = data.location_method if data is not None else None
    target.location_accuracy_m = data.location_accuracy_m if data is not None else None
    target.location_observed_at = data.location_observed_at if data is not None else None


def lat_of(column: Any) -> ColumnElement[float]:
    return func.ST_Y(func.geometry(column))


def lon_of(column: Any) -> ColumnElement[float]:
    return func.ST_X(func.geometry(column))


# ---- Small helpers -----------------------------------------------------------------------


def slugify(text: str) -> str:
    ascii_text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    slug = re.sub(r"[^a-z0-9]+", "-", ascii_text.lower()).strip("-")
    return slug[:150] or "place"


def unique_slug(db: Session, base: str) -> str:
    candidate, n = base, 1
    while db.execute(select(FoodPlace.id).where(FoodPlace.slug == candidate)).first():
        n += 1
        candidate = f"{base}-{n}"
    return candidate


def like_pattern(q: str) -> str:
    escaped = q.replace("\\", "\\\\").replace("%", r"\%").replace("_", r"\_")
    return f"%{escaped}%"


def category_by_slug(db: Session, slug: str) -> PlaceCategory:
    category = db.execute(
        select(PlaceCategory).where(PlaceCategory.slug == slug)
    ).scalar_one_or_none()
    if category is None:
        raise field_error("category_slug", f"Unknown place category '{slug}'.")
    return category


def mark_synthetic(target: Any, synthetic: bool) -> None:
    """Admin/API-created synthetic rows belong to the dev-fixture dataset (never demo)."""
    target.is_synthetic = synthetic
    target.synthetic_dataset = SyntheticDataset.DEV_FIXTURE if synthetic else None


def area_by_slug(db: Session, slug: str, institution_id: int | None = None) -> CampusArea:
    stmt = select(CampusArea).where(CampusArea.slug == slug)
    if institution_id is not None:
        stmt = stmt.where(CampusArea.institution_id == institution_id)
    area = db.execute(stmt).scalar_one_or_none()
    if area is None:
        raise field_error("area_slug", f"Unknown campus area '{slug}'.")
    return area


def meal_category_by_slug(db: Session, slug: str) -> MealCategory:
    category = db.execute(
        select(MealCategory).where(MealCategory.slug == slug)
    ).scalar_one_or_none()
    if category is None:
        raise field_error("meal_category_slug", f"Unknown meal category '{slug}'.")
    return category


def visibility(place: FoodPlace) -> Visibility:
    if place.archived_at is not None:
        return "archived"
    return "published" if place.published_at is not None else "draft"


def _datasets(column: Any, allowed: tuple[str, ...]) -> ColumnElement[bool]:
    """Real rows (NULL dataset) plus the allowed synthetic datasets."""
    return or_(column.is_(None), column.in_(allowed)) if allowed else column.is_(None)


def is_public() -> ColumnElement[bool]:
    return and_(FoodPlace.published_at.is_not(None), FoodPlace.archived_at.is_(None))


def confirmed_item() -> ColumnElement[bool]:
    """An item counts as a confirmed price: available, not archived, price known."""
    return and_(
        MenuItem.archived_at.is_(None),
        MenuItem.is_available.is_(True),
        MenuItem.current_price_bdt.is_not(None),
    )


# ---- Public discovery --------------------------------------------------------------------


@dataclass(frozen=True)
class PlaceFilters:
    q: str | None = None
    areas: tuple[str, ...] = ()
    categories: tuple[str, ...] = ()
    statuses: tuple[PlaceStatus, ...] = ()
    price_min_bdt: int | None = None
    price_max_bdt: int | None = None
    budget_bdt: int | None = None
    sort: s.PlaceSort = "name"
    # Nearby discovery: (lat, lon) origin and straight-line radius in meters.
    origin: tuple[float, float] | None = None
    radius_m: float | None = None
    # Scope (Phase 5): the deployment's institution and the synthetic datasets it may show
    # (None = no dataset restriction, used by admin views).
    institution_id: int | None = None
    datasets: tuple[str, ...] | None = None

    @property
    def price_cap(self) -> int | None:
        caps = [c for c in (self.price_max_bdt, self.budget_bdt) if c is not None]
        return min(caps) if caps else None

    @property
    def has_price_filter(self) -> bool:
        return self.price_min_bdt is not None or self.price_cap is not None


def _price_stats() -> Any:
    return (
        select(
            MenuItem.place_id.label("place_id"),
            func.min(MenuItem.current_price_bdt).label("min_bdt"),
            func.max(MenuItem.current_price_bdt).label("max_bdt"),
            func.count().label("known"),
        )
        .where(confirmed_item())
        .group_by(MenuItem.place_id)
        .subquery("price_stats")
    )


def _unknown_stats() -> Any:
    return (
        select(MenuItem.place_id.label("place_id"), func.count().label("unknown"))
        .where(
            MenuItem.archived_at.is_(None),
            MenuItem.is_available.is_(True),
            MenuItem.current_price_bdt.is_(None),
        )
        .group_by(MenuItem.place_id)
        .subquery("unknown_stats")
    )


def _place_select(
    filters: PlaceFilters, *, public_only: bool = True
) -> tuple[Select[Any], Any, Any]:
    ps, us = _price_stats(), _unknown_stats()
    match = None
    columns: list[Any] = [
        FoodPlace,
        PlaceCategory,
        CampusArea,
        ps.c.min_bdt,
        ps.c.max_bdt,
        func.coalesce(ps.c.known, 0).label("known"),
        func.coalesce(us.c.unknown, 0).label("unknown"),
        lat_of(FoodPlace.location).label("lat"),
        lon_of(FoodPlace.location).label("lon"),
        func.coalesce(PlaceRatingSummary.review_count, 0).label("review_count"),
        PlaceRatingSummary.overall_sum.label("overall_sum"),
    ]
    origin_point = point(*filters.origin) if filters.origin is not None else None
    if origin_point is not None:
        # Geography distance on the WGS84 spheroid, in meters.
        columns.append(func.ST_Distance(FoodPlace.location, origin_point).label("distance_m"))
    if filters.has_price_filter:
        conditions = [confirmed_item()]
        if filters.price_min_bdt is not None:
            conditions.append(MenuItem.current_price_bdt >= filters.price_min_bdt)
        if filters.price_cap is not None:
            conditions.append(MenuItem.current_price_bdt <= filters.price_cap)
        match = (
            select(MenuItem.place_id.label("place_id"), func.count().label("n"))
            .where(*conditions)
            .group_by(MenuItem.place_id)
            .subquery("price_match")
        )
        columns.append(match.c.n.label("within"))
    else:
        columns.append(None)

    stmt = (
        select(*[c for c in columns if c is not None])
        .join(PlaceCategory, PlaceCategory.id == FoodPlace.category_id)
        .outerjoin(CampusArea, CampusArea.id == FoodPlace.campus_area_id)
        .outerjoin(ps, ps.c.place_id == FoodPlace.id)
        .outerjoin(us, us.c.place_id == FoodPlace.id)
        .outerjoin(PlaceRatingSummary, PlaceRatingSummary.place_id == FoodPlace.id)
    )
    if filters.institution_id is not None:
        stmt = stmt.where(FoodPlace.institution_id == filters.institution_id)
    if filters.datasets is not None:
        stmt = stmt.where(_datasets(FoodPlace.synthetic_dataset, filters.datasets))
    if match is not None:
        stmt = stmt.join(match, match.c.place_id == FoodPlace.id)
    if origin_point is not None and filters.radius_m is not None:
        # Index-assisted (GiST on food_places.location) radius filter; NULL locations drop out.
        stmt = stmt.where(func.ST_DWithin(FoodPlace.location, origin_point, filters.radius_m))
    if public_only:
        stmt = stmt.where(is_public())
    if filters.statuses:
        stmt = stmt.where(FoodPlace.status.in_(filters.statuses))
    elif public_only:
        stmt = stmt.where(FoodPlace.status != PlaceStatus.PERMANENTLY_CLOSED)
    if filters.areas:
        stmt = stmt.where(CampusArea.slug.in_(filters.areas))
    if filters.categories:
        stmt = stmt.where(PlaceCategory.slug.in_(filters.categories))
    if filters.q:
        pattern = like_pattern(filters.q)
        menu_match = exists().where(
            MenuItem.place_id == FoodPlace.id,
            MenuItem.archived_at.is_(None),
            MenuItem.name.ilike(pattern, escape="\\"),
        )
        stmt = stmt.where(or_(FoodPlace.name.ilike(pattern, escape="\\"), menu_match))
    return stmt, ps, match


def _order(stmt: Select[Any], sort: s.PlaceSort, ps: Any) -> Select[Any]:
    tiebreak = (func.lower(FoodPlace.name), FoodPlace.id)
    if sort == "nearest":
        return stmt.order_by(text("distance_m ASC NULLS LAST"), *tiebreak)
    if sort == "price_low":
        return stmt.order_by(ps.c.min_bdt.asc().nulls_last(), *tiebreak)
    if sort == "recently_verified":
        return stmt.order_by(FoodPlace.last_verified_at.desc().nulls_last(), *tiebreak)
    return stmt.order_by(*tiebreak)


def _distance(row: Any, settings: Settings | None) -> s.DistanceInfo | None:
    meters = getattr(row, "distance_m", None)
    if meters is None or settings is None:
        return None
    estimate = estimate_walk(float(meters), settings)
    return s.DistanceInfo(
        straight_line_m=round(estimate.straight_line_m),
        estimated_walk_m=round(estimate.estimated_walk_m),
        estimated_walk_minutes=minutes_label(estimate.estimated_minutes),
    )


def _list_item(row: Any, with_budget: bool, settings: Settings | None = None) -> s.PlaceListItem:
    place: FoodPlace = row.FoodPlace
    category: PlaceCategory = row.PlaceCategory
    area: CampusArea | None = row.CampusArea
    return s.PlaceListItem(
        id=place.id,
        slug=place.slug,
        name=place.name,
        category=s.CategoryOut(slug=category.slug, name=category.name),
        area=s.AreaOut(slug=area.slug, name=area.name, kind=area.kind) if area else None,
        status=place.status,
        address=place.address_text,
        prices=s.PriceSummary(
            min_bdt=row.min_bdt,
            max_bdt=row.max_bdt,
            known_price_items=row.known,
            unknown_price_items=row.unknown,
        ),
        within_budget_items=int(row.within) if with_budget else None,
        verification_status=place.verification_status,
        last_verified_at=place.last_verified_at,
        data_source=place.data_source,
        is_synthetic=place.is_synthetic,
        synthetic_dataset=place.synthetic_dataset,
        has_location=place.location is not None,
        latitude=row.lat,
        longitude=row.lon,
        distance=_distance(row, settings),
        rating=_rating_brief(row),
    )


def _rating_brief(row: Any) -> s.RatingBrief | None:
    count = int(getattr(row, "review_count", 0) or 0)
    if count == 0:
        return None
    return s.RatingBrief(overall_mean=round(row.overall_sum / count, 2), review_count=count)


def list_public_places(
    db: Session,
    filters: PlaceFilters,
    *,
    limit: int,
    offset: int,
    settings: Settings | None = None,
) -> tuple[list[s.PlaceListItem], int]:
    stmt, ps, _ = _place_select(filters)
    total = db.execute(
        select(func.count()).select_from(stmt.order_by(None).subquery())
    ).scalar_one()
    rows = db.execute(_order(stmt, filters.sort, ps).limit(limit).offset(offset)).all()
    return [_list_item(r, filters.has_price_filter, settings) for r in rows], int(total)


MAP_PLACES_MAX = 500


def list_public_map_places(
    db: Session, filters: PlaceFilters, *, settings: Settings | None = None
) -> tuple[list[s.PlaceListItem], int, int]:
    """Matching places with coordinates for the map: (items by name, total with
    coordinates, matching places without coordinates). At most MAP_PLACES_MAX items."""
    plain = replace(filters, sort="name")
    stmt, ps, _ = _place_select(plain)
    located = stmt.where(FoodPlace.location.is_not(None))
    total = db.execute(
        select(func.count()).select_from(located.order_by(None).subquery())
    ).scalar_one()
    rows = db.execute(_order(located, "name", ps).limit(MAP_PLACES_MAX)).all()
    items = [_list_item(r, filters.has_price_filter, settings) for r in rows]
    return items, int(total), count_places_without_location(db, filters)


def list_favorite_places(
    db: Session, user_id: uuid.UUID, filters: PlaceFilters
) -> list[s.PlaceListItem]:
    """A student's saved places that are still public and visible in this deployment
    (newest saved first). Saved places that were archived or are hidden simply drop out."""
    from mealmind_api.modules.engagement.models import UserFavorite

    stmt, _, _ = _place_select(filters)
    stmt = stmt.join(
        UserFavorite,
        (UserFavorite.place_id == FoodPlace.id) & (UserFavorite.user_id == user_id),
    ).order_by(UserFavorite.created_at.desc(), FoodPlace.id)
    return [_list_item(r, False) for r in db.execute(stmt.limit(200)).all()]


def count_places_without_location(db: Session, filters: PlaceFilters) -> int:
    """Published places matching every non-location filter but lacking coordinates."""
    plain = PlaceFilters(**{**filters.__dict__, "origin": None, "radius_m": None, "sort": "name"})
    stmt, _, _ = _place_select(plain)
    stmt = stmt.where(FoodPlace.location.is_(None))
    return int(db.execute(select(func.count()).select_from(stmt.subquery())).scalar_one())


def _observation_summary(db: Session, place_id: uuid.UUID) -> s.ObservationSummary:
    agg = db.execute(
        select(
            func.count(),
            func.max(FieldObservation.observed_at),
            func.count(FieldObservation.hygiene_rating),
            func.avg(FieldObservation.hygiene_rating),
            func.count(FieldObservation.environment_rating),
            func.avg(FieldObservation.environment_rating),
        ).where(FieldObservation.place_id == place_id)
    ).one()
    recent = db.execute(
        select(FieldObservation)
        .where(FieldObservation.place_id == place_id)
        .order_by(FieldObservation.observed_at.desc(), FieldObservation.id)
        .limit(5)
    ).scalars()
    return s.ObservationSummary(
        count=agg[0],
        latest_observed_at=agg[1],
        hygiene_rating_count=agg[2],
        hygiene_rating_mean=round(float(agg[3]), 2) if agg[3] is not None else None,
        environment_rating_count=agg[4],
        environment_rating_mean=round(float(agg[5]), 2) if agg[5] is not None else None,
        recent=[s.ObservationOut.model_validate(o, from_attributes=True) for o in recent],
    )


def _detail_from_row(db: Session, row: Any) -> dict[str, Any]:
    place: FoodPlace = row.FoodPlace
    base = _list_item(row, with_budget=False).model_dump()
    return {
        **base,
        "description": place.description,
        "opening_hours_note": place.opening_hours_note,
        "contact_phone": place.contact_phone,
        "location_method": place.location_method,
        "location_accuracy_m": place.location_accuracy_m,
        "location_observed_at": place.location_observed_at,
        "source_note": place.source_note,
        "updated_at": place.updated_at,
        "observations": _observation_summary(db, place.id),
    }


def get_public_place(db: Session, slug: str, scope: PlaceFilters) -> s.PlaceDetail:
    """``scope`` carries institution_id/datasets; other filter fields are ignored."""
    stmt, _, _ = _place_select(
        PlaceFilters(
            statuses=tuple(PlaceStatus),
            institution_id=scope.institution_id,
            datasets=scope.datasets,
        )
    )
    row = db.execute(stmt.where(FoodPlace.slug == slug)).first()
    if row is None:
        raise NotFoundError("Food place not found.")
    return s.PlaceDetail(**_detail_from_row(db, row))


def _menu_rows(db: Session, place_id: uuid.UUID, *, include_archived: bool) -> list[Any]:
    latest = (
        select(
            MenuItemPriceHistory.menu_item_id.label("item_id"),
            func.max(MenuItemPriceHistory.observed_at).label("observed_at"),
            func.count().label("history_count"),
        )
        .group_by(MenuItemPriceHistory.menu_item_id)
        .subquery("latest_price")
    )
    stmt = (
        select(
            MenuItem,
            MealCategory,
            MenuItemNutrition,
            latest.c.observed_at,
            latest.c.history_count,
        )
        .outerjoin(MealCategory, MealCategory.id == MenuItem.meal_category_id)
        .outerjoin(MenuItemNutrition, MenuItemNutrition.menu_item_id == MenuItem.id)
        .outerjoin(latest, latest.c.item_id == MenuItem.id)
        .where(MenuItem.place_id == place_id)
        .order_by(MealCategory.id.asc().nulls_last(), func.lower(MenuItem.name), MenuItem.id)
    )
    if not include_archived:
        stmt = stmt.where(MenuItem.archived_at.is_(None))
    return list(db.execute(stmt).all())


def price_status(item: MenuItem) -> s.PriceStatus:
    if item.current_price_bdt is None:
        return "unknown"
    return (
        "verified"
        if item.price_verification_status == RecordVerificationStatus.VERIFIED
        else "unverified"
    )


def _menu_item_fields(row: Any) -> dict[str, Any]:
    item: MenuItem = row.MenuItem
    category: MealCategory | None = row.MealCategory
    return {
        "id": item.id,
        "name": item.name,
        "description": item.description,
        "meal_category": s.CategoryOut(slug=category.slug, name=category.name)
        if category
        else None,
        "price_bdt": item.current_price_bdt,
        "price_status": price_status(item),
        "price_last_verified_at": item.price_last_verified_at,
        "price_observed_at": row.observed_at if item.current_price_bdt is not None else None,
        "is_available": item.is_available,
        "is_vegetarian": item.is_vegetarian,
        "dietary_notes": item.dietary_notes,
        "dietary_info_source": item.dietary_info_source,
        "data_source": item.data_source,
        "is_synthetic": item.is_synthetic,
        "updated_at": item.updated_at,
        "nutrition": nutrition_out(row.MenuItemNutrition) if row.MenuItemNutrition else None,
    }


def public_place_by_slug(db: Session, slug: str, scope: PlaceFilters) -> FoodPlace | None:
    stmt = select(FoodPlace).where(FoodPlace.slug == slug, is_public())
    if scope.institution_id is not None:
        stmt = stmt.where(FoodPlace.institution_id == scope.institution_id)
    if scope.datasets is not None:
        stmt = stmt.where(_datasets(FoodPlace.synthetic_dataset, scope.datasets))
    return db.execute(stmt).scalar_one_or_none()


def get_public_menu(db: Session, slug: str, scope: PlaceFilters) -> s.MenuResponse:
    place = public_place_by_slug(db, slug, scope)
    if place is None:
        raise NotFoundError("Food place not found.")
    rows = _menu_rows(db, place.id, include_archived=False)
    return s.MenuResponse(
        place_slug=slug, items=[s.MenuItemOut(**_menu_item_fields(r)) for r in rows]
    )


def get_public_price_history(
    db: Session, slug: str, item_id: uuid.UUID, scope: PlaceFilters
) -> s.PublicPriceHistory:
    """Dated price observations of one current menu item of a published place."""
    place = public_place_by_slug(db, slug, scope)
    item = db.get(MenuItem, item_id)
    if place is None or item is None or item.place_id != place.id or item.archived_at is not None:
        raise NotFoundError("Menu item not found.")
    history = price_history(db, item)
    return s.PublicPriceHistory(
        item_id=item.id,
        item_name=item.name,
        prices=[
            s.PublicPriceOut(
                price_bdt=h.price_bdt,
                observed_at=h.observed_at,
                verification_status=h.verification_status,
                is_current=h.is_current,
            )
            for h in history[:24]
        ],
    )


def list_areas(db: Session, scope: PlaceFilters | None = None) -> list[s.AreaDetailOut]:
    scope = scope or PlaceFilters()
    place_conditions = [is_public(), FoodPlace.status != PlaceStatus.PERMANENTLY_CLOSED]
    area_conditions: list[ColumnElement[bool]] = []
    if scope.institution_id is not None:
        area_conditions.append(CampusArea.institution_id == scope.institution_id)
    if scope.datasets is not None:
        place_conditions.append(_datasets(FoodPlace.synthetic_dataset, scope.datasets))
        area_conditions.append(_datasets(CampusArea.synthetic_dataset, scope.datasets))
    counts = (
        select(FoodPlace.campus_area_id.label("area_id"), func.count().label("n"))
        .where(*place_conditions)
        .group_by(FoodPlace.campus_area_id)
        .subquery()
    )
    rows = db.execute(
        select(
            CampusArea,
            lat_of(CampusArea.centroid).label("lat"),
            lon_of(CampusArea.centroid).label("lon"),
            func.coalesce(counts.c.n, 0).label("n"),
        )
        .outerjoin(counts, counts.c.area_id == CampusArea.id)
        .where(*area_conditions)
        .order_by(CampusArea.kind, func.lower(CampusArea.name), CampusArea.id)
    ).all()
    return [
        s.AreaDetailOut(
            slug=a.slug,
            name=a.name,
            kind=a.kind,
            description=a.description,
            latitude=lat,
            longitude=lon,
            has_coordinates=lat is not None,
            location_method=a.location_method,
            location_accuracy_m=a.location_accuracy_m,
            location_source=a.location_source,
            data_source=a.data_source,
            is_synthetic=a.is_synthetic,
            public_place_count=n,
        )
        for a, lat, lon, n in rows
    ]


def list_place_categories(db: Session) -> list[s.CategoryOut]:
    rows = db.execute(select(PlaceCategory).order_by(PlaceCategory.id)).scalars()
    return [s.CategoryOut(slug=c.slug, name=c.name) for c in rows]


def list_meal_categories(db: Session) -> list[s.CategoryOut]:
    rows = db.execute(select(MealCategory).order_by(MealCategory.id)).scalars()
    return [s.CategoryOut(slug=c.slug, name=c.name) for c in rows]


# ---- Admin: places -----------------------------------------------------------------------


def get_place(
    db: Session, institution_id: int, place_id: uuid.UUID, *, lock: bool = False
) -> FoodPlace:
    """A place of the given institution (staff never reach another institution's records)."""
    place = db.get(FoodPlace, place_id, with_for_update=lock)
    if place is None or place.institution_id != institution_id:
        raise NotFoundError("Food place not found.")
    return place


def admin_place_out(db: Session, place: FoodPlace) -> s.AdminPlaceOut:
    db.flush()
    stmt, _, _ = _place_select(PlaceFilters(), public_only=False)
    row = db.execute(stmt.where(FoodPlace.id == place.id)).one()
    return s.AdminPlaceOut(
        **_detail_from_row(db, row),
        external_ref=place.external_ref,
        published_at=place.published_at,
        archived_at=place.archived_at,
        visibility=visibility(place),
        created_at=place.created_at,
    )


def list_admin_places(
    db: Session,
    *,
    institution_id: int,
    q: str | None,
    visibility_filter: Visibility | None,
    limit: int,
    offset: int,
) -> tuple[list[s.AdminPlaceListItem], int]:
    item_counts = (
        select(MenuItem.place_id.label("place_id"), func.count().label("n"))
        .where(MenuItem.archived_at.is_(None))
        .group_by(MenuItem.place_id)
        .subquery()
    )
    stmt = (
        select(FoodPlace, PlaceCategory, CampusArea, func.coalesce(item_counts.c.n, 0))
        .join(PlaceCategory, PlaceCategory.id == FoodPlace.category_id)
        .outerjoin(CampusArea, CampusArea.id == FoodPlace.campus_area_id)
        .outerjoin(item_counts, item_counts.c.place_id == FoodPlace.id)
        .where(FoodPlace.institution_id == institution_id)
    )
    if q:
        pattern = like_pattern(q)
        stmt = stmt.where(
            or_(
                FoodPlace.name.ilike(pattern, escape="\\"),
                FoodPlace.external_ref.ilike(pattern, escape="\\"),
            )
        )
    if visibility_filter == "archived":
        stmt = stmt.where(FoodPlace.archived_at.is_not(None))
    elif visibility_filter == "published":
        stmt = stmt.where(is_public())
    elif visibility_filter == "draft":
        stmt = stmt.where(FoodPlace.published_at.is_(None), FoodPlace.archived_at.is_(None))
    total = db.execute(select(func.count()).select_from(stmt.subquery())).scalar_one()
    rows = db.execute(
        stmt.order_by(FoodPlace.updated_at.desc(), FoodPlace.id).limit(limit).offset(offset)
    ).all()
    items = [
        s.AdminPlaceListItem(
            id=p.id,
            slug=p.slug,
            name=p.name,
            category=s.CategoryOut(slug=c.slug, name=c.name),
            area=s.AreaOut(slug=a.slug, name=a.name, kind=a.kind) if a else None,
            status=p.status,
            visibility=visibility(p),
            verification_status=p.verification_status,
            data_source=p.data_source,
            is_synthetic=p.is_synthetic,
            synthetic_dataset=p.synthetic_dataset,
            external_ref=p.external_ref,
            updated_at=p.updated_at,
            menu_item_count=n,
        )
        for p, c, a, n in rows
    ]
    return items, int(total)


def _flush_or_conflict(db: Session, message: str, new: object | None = None) -> None:
    """Flush inside a savepoint so a unique-constraint conflict leaves nothing pending."""
    try:
        with db.begin_nested():
            if new is not None:
                db.add(new)
            db.flush()
    except IntegrityError:
        raise ConflictError(message, code="duplicate") from None


def create_place(db: Session, settings: Settings, admin: User, data: s.PlaceCreate) -> FoodPlace:
    category = category_by_slug(db, data.category_slug)
    area = area_by_slug(db, data.area_slug, admin.institution_id) if data.area_slug else None
    if data.latitude is not None and data.longitude is not None:
        check_bounds(settings, data.latitude, data.longitude)
    slug = data.slug or unique_slug(db, slugify(data.name))
    place = FoodPlace(
        name=data.name,
        slug=slug,
        description=data.description,
        category_id=category.id,
        campus_area_id=area.id if area else None,
        address_text=data.address_text,
        opening_hours_note=data.opening_hours_note,
        contact_phone=data.contact_phone,
        status=data.status,
        data_source=data.data_source,
        source_note=data.source_note,
        external_ref=data.external_ref,
        institution_id=admin.institution_id,
        created_by_id=admin.id,
    )
    mark_synthetic(place, data.data_source == DataSource.SYNTHETIC_SEED)
    if data.latitude is not None and data.longitude is not None:
        place.location = point(data.latitude, data.longitude)
        _set_provenance(place, data)
    _flush_or_conflict(db, "A place with this slug or external reference already exists.", place)
    record_audit(
        db,
        "catalog.place_created",
        actor_id=admin.id,
        target_type="food_place",
        target_id=place.id,
        details={"data_source": data.data_source.value},
    )
    return place


def update_place(
    db: Session, settings: Settings, admin: User, place: FoodPlace, data: s.PlaceUpdate
) -> FoodPlace:
    fields = data.model_fields_set
    if "category_slug" in fields and data.category_slug:
        place.category_id = category_by_slug(db, data.category_slug).id
    if "area_slug" in fields:
        place.campus_area_id = (
            area_by_slug(db, data.area_slug, place.institution_id).id if data.area_slug else None
        )
    if "latitude" in fields:
        if data.latitude is not None and data.longitude is not None:
            check_bounds(settings, data.latitude, data.longitude)
            place.location = point(data.latitude, data.longitude)
            _set_provenance(place, data)
        else:
            place.location = None
            _set_provenance(place, None)
    for name in (
        "name",
        "description",
        "address_text",
        "opening_hours_note",
        "contact_phone",
        "status",
        "data_source",
        "source_note",
        "external_ref",
    ):
        if name in fields:
            value = getattr(data, name)
            if name in ("name", "status", "data_source") and value is None:
                raise field_error(name, f"{name} cannot be null.")
            setattr(place, name, value)
    if "data_source" in fields and data.data_source is not None:
        mark_synthetic(place, data.data_source == DataSource.SYNTHETIC_SEED)
    if "verification_status" in fields and data.verification_status:
        place.verification_status = RecordVerificationStatus(data.verification_status)
    place.updated_at = now()
    _flush_or_conflict(db, "Another place already uses this external reference.")
    record_audit(
        db,
        "catalog.place_updated",
        actor_id=admin.id,
        target_type="food_place",
        target_id=place.id,
        details={"fields": sorted(fields)},
    )
    return place


def set_visibility(
    db: Session,
    admin: User,
    place: FoodPlace,
    action: Literal["publish", "unpublish", "archive", "restore"],
) -> FoodPlace:
    current = visibility(place)
    if action == "publish":
        if current == "archived":
            raise ConflictError("Restore the place before publishing it.", code="archived")
        place.published_at = place.published_at or now()
    elif action == "unpublish":
        if current == "archived":
            raise ConflictError("Archived places are already hidden.", code="archived")
        place.published_at = None
    elif action == "archive":
        if current == "archived":
            raise ConflictError("The place is already archived.", code="archived")
        place.archived_at = now()
    elif action == "restore":
        if current != "archived":
            raise ConflictError("Only archived places can be restored.", code="not_archived")
        place.archived_at = None
    place.updated_at = now()
    record_audit(
        db,
        f"catalog.place_{action}",
        actor_id=admin.id,
        target_type="food_place",
        target_id=place.id,
    )
    return place


def verify_place(db: Session, admin: User, place: FoodPlace, note: str) -> FoodPlace:
    place.verification_status = RecordVerificationStatus.VERIFIED
    place.last_verified_at = now()
    place.last_verified_by_id = admin.id
    place.updated_at = now()
    record_audit(
        db,
        "catalog.place_verified",
        actor_id=admin.id,
        target_type="food_place",
        target_id=place.id,
        details={"note": note},
    )
    return place


# ---- Admin: menu items & prices ----------------------------------------------------------


def get_menu_item(
    db: Session, institution_id: int, item_id: uuid.UUID, *, lock: bool = False
) -> MenuItem:
    item = db.get(MenuItem, item_id, with_for_update=lock)
    place = db.get(FoodPlace, item.place_id) if item is not None else None
    if item is None or place is None or place.institution_id != institution_id:
        raise NotFoundError("Menu item not found.")
    return item


def admin_menu(db: Session, place: FoodPlace) -> list[s.AdminMenuItemOut]:
    return [
        s.AdminMenuItemOut(
            **_menu_item_fields(r),
            place_id=place.id,
            external_ref=r.MenuItem.external_ref,
            archived_at=r.MenuItem.archived_at,
            price_history_count=r.history_count or 0,
        )
        for r in _menu_rows(db, place.id, include_archived=True)
    ]


def admin_menu_item_out(db: Session, item: MenuItem) -> s.AdminMenuItemOut:
    db.flush()
    place = db.get(FoodPlace, item.place_id)
    assert place is not None  # noqa: S101 - FK guarantees the place exists
    return next(i for i in admin_menu(db, place) if i.id == item.id)


def record_price(
    db: Session,
    item: MenuItem,
    *,
    price_bdt: int,
    observed_at: datetime,
    data_source: DataSource,
    verified: bool,
    verified_by: uuid.UUID | None,
    reported_by: uuid.UUID | None,
    note: str | None = None,
    import_batch_id: uuid.UUID | None = None,
) -> bool:
    """Append a price observation (history is never rewritten). Returns False if identical
    observation already exists. The current price changes only if this is the latest one."""
    existing = db.execute(
        select(MenuItemPriceHistory.id).where(
            MenuItemPriceHistory.menu_item_id == item.id,
            MenuItemPriceHistory.observed_at == observed_at,
            MenuItemPriceHistory.price_bdt == price_bdt,
        )
    ).first()
    if existing:
        return False
    latest = db.execute(
        select(func.max(MenuItemPriceHistory.observed_at)).where(
            MenuItemPriceHistory.menu_item_id == item.id
        )
    ).scalar_one()
    status = RecordVerificationStatus.VERIFIED if verified else RecordVerificationStatus.UNVERIFIED
    db.add(
        MenuItemPriceHistory(
            menu_item_id=item.id,
            price_bdt=price_bdt,
            observed_at=observed_at,
            data_source=data_source,
            verification_status=status,
            verified_by_id=verified_by if verified else None,
            reported_by_id=reported_by,
            note=note,
            import_batch_id=import_batch_id,
        )
    )
    if latest is None or observed_at >= latest:
        item.current_price_bdt = price_bdt
        item.price_verification_status = status
        item.price_last_verified_at = observed_at if verified else None
        item.updated_at = now()
    db.flush()
    return True


def _apply_menu_fields(
    db: Session, item: MenuItem, data: s.MenuItemCreate | s.MenuItemUpdate
) -> None:
    fields = data.model_fields_set
    if "meal_category_slug" in fields:
        item.meal_category_id = (
            meal_category_by_slug(db, data.meal_category_slug).id
            if data.meal_category_slug
            else None
        )
    for name in (
        "name",
        "description",
        "is_available",
        "data_source",
        "external_ref",
        "is_vegetarian",
        "dietary_notes",
        "dietary_info_source",
    ):
        if name in fields:
            value = getattr(data, name)
            if name in ("name", "is_available", "data_source") and value is None:
                raise field_error(name, f"{name} cannot be null.")
            setattr(item, name, value)
    if item.data_source is not None:
        item.is_synthetic = item.data_source == DataSource.SYNTHETIC_SEED
    if (item.is_vegetarian is not None or item.dietary_notes) and item.dietary_info_source is None:
        raise field_error("dietary_info_source", "Dietary information needs a source.")


def create_menu_item(
    db: Session, settings: Settings, admin: User, place: FoodPlace, data: s.MenuItemCreate
) -> MenuItem:
    if place.archived_at is not None:
        raise ConflictError("Restore the place before adding menu items.", code="archived")
    item = MenuItem(place_id=place.id, name=data.name, data_source=data.data_source)
    _apply_menu_fields(db, item, data)
    _flush_or_conflict(db, "This place already has a menu item with that name or reference.", item)
    if data.price is not None:
        check_observed_at(data.price.observed_at)
        record_price(
            db,
            item,
            price_bdt=data.price.price_bdt,
            observed_at=data.price.observed_at,
            data_source=data.data_source,
            verified=data.price.verified,
            verified_by=admin.id,
            reported_by=admin.id,
            note=data.price.note,
        )
    record_audit(
        db,
        "catalog.menu_item_created",
        actor_id=admin.id,
        target_type="menu_item",
        target_id=item.id,
        details={"place_id": str(place.id)},
    )
    return item


def update_menu_item(db: Session, admin: User, item: MenuItem, data: s.MenuItemUpdate) -> MenuItem:
    _apply_menu_fields(db, item, data)
    item.updated_at = now()
    _flush_or_conflict(db, "This place already has a menu item with that name or reference.")
    record_audit(
        db,
        "catalog.menu_item_updated",
        actor_id=admin.id,
        target_type="menu_item",
        target_id=item.id,
        details={"fields": sorted(data.model_fields_set)},
    )
    return item


def check_observed_at(observed_at: datetime) -> None:
    if observed_at.tzinfo is None:
        raise field_error("observed_at", "Include a timezone offset (e.g. +06:00 or Z).")
    if observed_at > now():
        raise field_error("observed_at", "Observation time cannot be in the future.")
    if observed_at.year < 2020:
        raise field_error("observed_at", "Observation time is implausibly old.")


def add_price_observation(
    db: Session, admin: User, item: MenuItem, data: s.PriceObservationCreate
) -> bool:
    check_observed_at(data.observed_at)
    created = record_price(
        db,
        item,
        price_bdt=data.price_bdt,
        observed_at=data.observed_at,
        data_source=data.data_source,
        verified=data.verified,
        verified_by=admin.id,
        reported_by=admin.id,
        note=data.note,
    )
    record_audit(
        db,
        "catalog.price_recorded",
        actor_id=admin.id,
        target_type="menu_item",
        target_id=item.id,
        details={"price_bdt": data.price_bdt, "verified": data.verified, "new": created},
    )
    return created


def clear_current_price(db: Session, admin: User, item: MenuItem, reason: str) -> MenuItem:
    """Mark the current price unknown (e.g. menu changed). History is preserved."""
    item.current_price_bdt = None
    item.price_verification_status = RecordVerificationStatus.UNVERIFIED
    item.price_last_verified_at = None
    item.updated_at = now()
    record_audit(
        db,
        "catalog.price_cleared",
        actor_id=admin.id,
        target_type="menu_item",
        target_id=item.id,
        details={"reason": reason},
    )
    return item


def price_history(db: Session, item: MenuItem) -> list[s.PriceHistoryOut]:
    rows = (
        db.execute(
            select(MenuItemPriceHistory)
            .where(MenuItemPriceHistory.menu_item_id == item.id)
            .order_by(MenuItemPriceHistory.observed_at.desc(), MenuItemPriceHistory.id.desc())
        )
        .scalars()
        .all()
    )
    current_id = rows[0].id if rows and item.current_price_bdt == rows[0].price_bdt else None
    return [
        s.PriceHistoryOut(
            id=h.id,
            price_bdt=h.price_bdt,
            observed_at=h.observed_at,
            recorded_at=h.recorded_at,
            data_source=h.data_source,
            verification_status=h.verification_status,
            note=h.note,
            is_current=h.id == current_id,
        )
        for h in rows
    ]


def set_menu_item_archived(db: Session, admin: User, item: MenuItem, archived: bool) -> MenuItem:
    if archived == (item.archived_at is not None):
        raise ConflictError(
            "Menu item is already archived." if archived else "Menu item is not archived.",
            code="archived" if archived else "not_archived",
        )
    item.archived_at = now() if archived else None
    item.updated_at = now()
    record_audit(
        db,
        "catalog.menu_item_" + ("archived" if archived else "restored"),
        actor_id=admin.id,
        target_type="menu_item",
        target_id=item.id,
    )
    return item


# ---- Admin: observations & areas ---------------------------------------------------------


def create_observation(
    db: Session, admin: User, place: FoodPlace, data: s.ObservationCreate
) -> FieldObservation:
    check_observed_at(data.observed_at)
    observation = FieldObservation(
        place_id=place.id,
        recorded_by_id=admin.id,
        is_synthetic=data.data_source == DataSource.SYNTHETIC_SEED,
        **data.model_dump(),
    )
    _flush_or_conflict(
        db, "An observation with this external reference already exists.", observation
    )
    record_audit(
        db,
        "catalog.observation_recorded",
        actor_id=admin.id,
        target_type="food_place",
        target_id=place.id,
    )
    return observation


def list_observations(db: Session, place: FoodPlace) -> list[s.AdminObservationOut]:
    rows = db.execute(
        select(FieldObservation)
        .where(FieldObservation.place_id == place.id)
        .order_by(FieldObservation.observed_at.desc(), FieldObservation.id)
    ).scalars()
    return [s.AdminObservationOut.model_validate(o, from_attributes=True) for o in rows]


def area_out(db: Session, area: CampusArea) -> s.AreaDetailOut:
    db.flush()
    scope = PlaceFilters(institution_id=area.institution_id)
    return next(a for a in list_areas(db, scope) if a.slug == area.slug)


def create_area(db: Session, settings: Settings, admin: User, data: s.AreaCreate) -> CampusArea:
    area = CampusArea(
        slug=data.slug,
        name=data.name,
        kind=data.kind,
        description=data.description,
        academic_unit_id=data.academic_unit_id,
        residential_hall_id=data.residential_hall_id,
        data_source=data.data_source,
        institution_id=admin.institution_id,
    )
    mark_synthetic(area, data.data_source == DataSource.SYNTHETIC_SEED)
    if data.latitude is not None and data.longitude is not None:
        check_bounds(settings, data.latitude, data.longitude)
        area.centroid = point(data.latitude, data.longitude)
        _set_provenance(area, data)
    _flush_or_conflict(db, "An area with this slug or name already exists.", area)
    record_audit(
        db,
        "catalog.area_created",
        actor_id=admin.id,
        target_type="campus_area",
        target_id=area.slug,
    )
    return area


def update_area(
    db: Session, settings: Settings, admin: User, slug: str, data: s.AreaUpdate
) -> CampusArea:
    area = db.execute(
        select(CampusArea).where(
            CampusArea.slug == slug, CampusArea.institution_id == admin.institution_id
        )
    ).scalar_one_or_none()
    if area is None:
        raise NotFoundError("Campus area not found.")
    fields = data.model_fields_set
    if "latitude" in fields:
        if data.latitude is not None and data.longitude is not None:
            check_bounds(settings, data.latitude, data.longitude)
            area.centroid = point(data.latitude, data.longitude)
            _set_provenance(area, data)
        else:
            area.centroid = None
            _set_provenance(area, None)
    for name in (
        "name",
        "kind",
        "description",
        "academic_unit_id",
        "residential_hall_id",
        "data_source",
    ):
        if name in fields:
            value = getattr(data, name)
            if name in ("name", "kind", "data_source") and value is None:
                raise field_error(name, f"{name} cannot be null.")
            setattr(area, name, value)
    if "data_source" in fields and data.data_source is not None:
        mark_synthetic(area, data.data_source == DataSource.SYNTHETIC_SEED)
    _flush_or_conflict(db, "An area with this name already exists.")
    record_audit(
        db,
        "catalog.area_updated",
        actor_id=admin.id,
        target_type="campus_area",
        target_id=area.slug,
        details={"fields": sorted(fields)},
    )
    return area
