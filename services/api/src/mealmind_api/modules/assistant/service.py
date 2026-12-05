"""AI Food Assistant: question -> filters -> existing MealMind services (docs/adr/0021).

The parser (rules, or Claude when configured) only produces filters. Every result comes from
the database through the services the rest of the app uses: the recommendation engine, the
healthy-food list and a menu-item search. Nothing here invents a place, price or rating.
"""

from __future__ import annotations

import logging
import re
from typing import Any, Literal

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from mealmind_api.core.config import Settings
from mealmind_api.core.errors import AppError
from mealmind_api.db.enums import PlaceStatus
from mealmind_api.modules.assistant import llm
from mealmind_api.modules.assistant import parser as p
from mealmind_api.modules.assistant import schemas as s
from mealmind_api.modules.catalog import schemas as cs
from mealmind_api.modules.catalog.models import (
    CampusArea,
    FoodPlace,
    MenuItem,
    PlaceCategory,
    PlaceRatingSummary,
)
from mealmind_api.modules.catalog.router import resolve_origin
from mealmind_api.modules.catalog.service import (
    PlaceFilters,
    _datasets,
    is_public,
    lat_of,
    lon_of,
)
from mealmind_api.modules.geo.distance import estimate_walk, haversine_m, minutes_label
from mealmind_api.modules.identity.models import User
from mealmind_api.modules.nutrition import service as nutrition
from mealmind_api.modules.nutrition.rules import HealthTag
from mealmind_api.modules.organization.models import AcademicUnit, StudentProfile
from mealmind_api.modules.recommendations import schemas as rs
from mealmind_api.modules.recommendations import scoring as sc
from mealmind_api.modules.recommendations import service as rec

log = logging.getLogger(__name__)

PLACES_LIMIT = 5
LIST_LIMIT = 10
OriginReason = Literal["question", "department", "chosen", "saved", "none"]


# ---- Vocabulary (what the database knows) ----------------------------------------------------


def vocabulary(db: Session, scope: PlaceFilters) -> p.Vocabulary:
    datasets = scope.datasets or ()
    inst = scope.institution_id or 1
    areas = db.execute(
        select(CampusArea.slug, CampusArea.name)
        .where(
            CampusArea.institution_id == inst,
            _datasets(CampusArea.synthetic_dataset, datasets),
        )
        .order_by(CampusArea.slug)
    ).all()
    units = db.execute(
        select(AcademicUnit.id, AcademicUnit.short_name, AcademicUnit.name)
        .where(
            AcademicUnit.institution_id == inst,
            AcademicUnit.is_active.is_(True),
            _datasets(AcademicUnit.synthetic_dataset, datasets),
        )
        .order_by(AcademicUnit.id)
    ).all()
    names = db.execute(
        select(MenuItem.name)
        .join(FoodPlace, FoodPlace.id == MenuItem.place_id)
        .where(
            is_public(),
            FoodPlace.institution_id == inst,
            _datasets(FoodPlace.synthetic_dataset, datasets),
            MenuItem.archived_at.is_(None),
        )
        .distinct()
    ).scalars()
    words = frozenset(w for n in names for w in re.findall(r"[a-z]{3,}", n.lower()))
    return p.Vocabulary(
        areas=tuple(p.AreaTerm(a.slug, a.name) for a in areas),
        departments=tuple(p.DepartmentTerm(u.id, u.short_name, u.name) for u in units),
        dish_words=words,
    )


def interpret(
    query: str, vocab: p.Vocabulary, settings: Settings, client: Any | None = None
) -> tuple[p.ParsedQuery, s.ParserOut]:
    """Claude when configured (filters only), otherwise, or on any failure, the rules."""
    reason = None
    if settings.assistant_llm_provider == "anthropic":
        try:
            parsed = llm.parse(query, vocab, settings, client)
            return parsed, s.ParserOut(kind="llm", model=settings.assistant_llm_model)
        except llm.LlmUnavailable as exc:
            reason = exc.reason
    return p.parse(query, vocab), s.ParserOut(kind="rules", fallback_reason=reason)


# ---- Start point -----------------------------------------------------------------------------


def _rec_origin(db: Session, origin: Any) -> rec.Origin:
    area_id = None
    if origin.area is not None:
        area_id = db.execute(
            select(CampusArea.id).where(CampusArea.slug == origin.area.slug)
        ).scalar_one()
    return rec.Origin(origin.latitude, origin.longitude, origin.source, origin.area, area_id)


def _department_origin(db: Session, unit_id: int, scope: PlaceFilters) -> rec.Origin | None:
    row = db.execute(
        select(CampusArea, lat_of(CampusArea.centroid), lon_of(CampusArea.centroid))
        .where(
            CampusArea.academic_unit_id == unit_id,
            CampusArea.institution_id == (scope.institution_id or 1),
            CampusArea.centroid.is_not(None),
            _datasets(CampusArea.synthetic_dataset, scope.datasets or ()),
        )
        .order_by(CampusArea.name)
        .limit(1)
    ).first()
    if row is None:
        return None
    area, lat, lon = row
    out = cs.AreaOut(slug=area.slug, name=area.name, kind=area.kind)
    return rec.Origin(float(lat), float(lon), "area", out, area.id)


def _start(
    db: Session,
    settings: Settings,
    scope: PlaceFilters,
    user: User | None,
    q: p.ParsedQuery,
    body: s.AssistantQueryIn,
    notes: list[str],
) -> tuple[rec.Origin | None, OriginReason, str | None]:
    """Question area > question department > area chosen in the UI > saved area."""
    department = None
    if q.area_slug:
        try:
            origin = resolve_origin(db, settings, None, None, q.area_slug, scope)
            if origin is not None:
                return _rec_origin(db, origin), "question", None
        except AppError as exc:
            notes.append(str(exc))
    unit_id = q.department_id
    if unit_id is None and q.my_department and user is not None:
        profile = db.get(StudentProfile, user.id)
        unit_id = profile.academic_unit_id if profile else None
        if unit_id is None:
            notes.append("Add your department to your profile to search near it.")
    elif q.my_department and user is None:
        notes.append("Sign in (with your department in your profile) to search near it.")
    if unit_id is not None:
        unit = db.get(AcademicUnit, unit_id)
        department = (unit.short_name or unit.name) if unit else None
        dept_origin = _department_origin(db, unit_id, scope)
        if dept_origin is not None:
            return dept_origin, "department", department
        notes.append(
            f"MealMind has no surveyed location for {department} yet, so walking distance from "
            "it cannot be estimated. Choose a nearby area to use distance."
        )
    if body.near_lat is not None or body.near_area:
        try:
            origin = resolve_origin(
                db, settings, body.near_lat, body.near_lon, body.near_area, scope
            )
            if origin is not None:
                return _rec_origin(db, origin), "chosen", department
        except AppError as exc:
            notes.append(str(exc))
    if user is not None:
        saved = rec.preferences_out(db, user).default_area_slug
        if saved:
            try:
                origin = resolve_origin(db, settings, None, None, saved, scope)
                if origin is not None:
                    return _rec_origin(db, origin), "saved", department
            except AppError:
                pass
    return None, "none", department


def _walk(settings: Settings, origin: rec.Origin | None, lat: Any, lon: Any) -> Any:
    if origin is None or lat is None or lon is None:
        return None
    est = estimate_walk(
        haversine_m(origin.latitude, origin.longitude, float(lat), float(lon)), settings
    )
    return cs.DistanceInfo(
        straight_line_m=round(est.straight_line_m),
        estimated_walk_m=round(est.estimated_walk_m),
        estimated_walk_minutes=minutes_label(est.estimated_minutes),
    )


def _within(distance: cs.DistanceInfo | None, limit: int | None, origin: Any) -> bool:
    if limit is None or origin is None:
        return True
    return distance is not None and distance.estimated_walk_minutes <= limit


# ---- Result kinds ----------------------------------------------------------------------------


def dish_terms(dish: str) -> list[str]:
    """Latin spellings searched in menu-item names (whole words)."""
    spellings = p.DISH_SYNONYMS.get(dish, (dish,))
    return sorted({t for t in (dish, *spellings) if re.fullmatch(r"[a-z]+( [a-z]+)*", t)})


def dishes(
    db: Session,
    settings: Settings,
    scope: PlaceFilters,
    q: p.ParsedQuery,
    origin: rec.Origin | None,
) -> tuple[list[s.DishMatchOut], int]:
    """Available items of open, published places whose name contains the dish word."""
    terms = dish_terms(q.dish or "")
    patterns = [r"\m" + t.replace(" ", r"\s+") + r"\M" for t in terms]
    stmt = (
        select(
            MenuItem,
            FoodPlace,
            PlaceCategory.name.label("category"),
            CampusArea.name.label("area"),
            lat_of(FoodPlace.location).label("lat"),
            lon_of(FoodPlace.location).label("lon"),
            PlaceRatingSummary.review_count,
            PlaceRatingSummary.overall_sum,
        )
        .join(FoodPlace, FoodPlace.id == MenuItem.place_id)
        .join(PlaceCategory, PlaceCategory.id == FoodPlace.category_id)
        .outerjoin(CampusArea, CampusArea.id == FoodPlace.campus_area_id)
        .outerjoin(PlaceRatingSummary, PlaceRatingSummary.place_id == FoodPlace.id)
        .where(
            is_public(),
            FoodPlace.status == PlaceStatus.ACTIVE,
            FoodPlace.institution_id == (scope.institution_id or 1),
            _datasets(FoodPlace.synthetic_dataset, scope.datasets or ()),
            MenuItem.archived_at.is_(None),
            MenuItem.is_available.is_(True),
            or_(*[MenuItem.name.op("~*")(pat) for pat in patterns]),
        )
    )
    if q.budget_bdt is not None:
        stmt = stmt.where(MenuItem.current_price_bdt <= q.budget_bdt)
    if q.vegetarian:
        stmt = stmt.where(MenuItem.is_vegetarian.is_(True))
    out: list[tuple[tuple[float, float, str], s.DishMatchOut]] = []
    for row in db.execute(stmt).all():
        item, place = row.MenuItem, row.FoodPlace
        distance = _walk(settings, origin, row.lat, row.lon)
        if not _within(distance, q.max_walk_minutes, origin):
            continue
        count = int(row.review_count or 0)
        rating = (
            cs.RatingBrief(overall_mean=round(row.overall_sum / count, 2), review_count=count)
            if count
            else None
        )
        price = item.current_price_bdt
        key = (
            float(distance.estimated_walk_m) if distance else float("inf"),
            float(price) if price is not None else float("inf"),
            f"{item.name.lower()}|{place.slug}",
        )
        if origin is None:
            key = (key[1], 0.0, key[2])
        out.append(
            (
                key,
                s.DishMatchOut(
                    id=item.id,
                    name=item.name,
                    price_bdt=price,
                    price_checked_at=item.price_last_verified_at,
                    is_vegetarian=item.is_vegetarian,
                    place=s.DishPlaceOut(
                        slug=place.slug,
                        name=place.name,
                        category_name=row.category,
                        area_name=row.area,
                        rating=rating,
                        synthetic_dataset=place.synthetic_dataset,
                    ),
                    distance=distance,
                ),
            )
        )
    out.sort(key=lambda x: x[0])
    return [m for _k, m in out[:LIST_LIMIT]], len(out)


def healthy(
    db: Session,
    settings: Settings,
    scope: PlaceFilters,
    q: p.ParsedQuery,
    origin: rec.Origin | None,
) -> tuple[list[s.HealthyMatchOut], int]:
    tags = [HealthTag(t) for t in q.health_tags]
    if q.vegetarian:
        tags.append(HealthTag.VEGETARIAN)
    result = nutrition.healthy_items(
        db,
        scope,
        filters=tags,
        budget_bdt=q.budget_bdt,
        verified_only=False,
        sort="protein" if "high_protein" in q.health_tags else "price",
        limit=10_000,
        offset=0,
    )
    coords = {
        slug: (lat, lon)
        for slug, lat, lon in db.execute(
            select(FoodPlace.slug, lat_of(FoodPlace.location), lon_of(FoodPlace.location)).where(
                FoodPlace.slug.in_({i.place.slug for i in result.items})
            )
        ).all()
    }
    out = []
    for item in result.items:
        lat, lon = coords.get(item.place.slug, (None, None))
        distance = _walk(settings, origin, lat, lon)
        if _within(distance, q.max_walk_minutes, origin):
            out.append(s.HealthyMatchOut(item=item, distance=distance))
    return out[:LIST_LIMIT], len(out)


# ---- Entry point -----------------------------------------------------------------------------


def ask(
    db: Session,
    settings: Settings,
    scope: PlaceFilters,
    user: User | None,
    body: s.AssistantQueryIn,
    client: Any | None = None,
) -> s.AssistantResponse:
    vocab = vocabulary(db, scope)
    q, parser_out = interpret(body.query, vocab, settings, client)
    notes = list(q.notes)
    origin, origin_reason, department = _start(db, settings, scope, user, q, body, notes)
    mode = q.priority or "best_overall"
    if sc.MODES[mode].requires_origin and origin is None:
        notes.append("“Closest” needs a starting point, so the best overall options are shown.")
        mode = "best_overall"
    if q.max_walk_minutes is not None and origin is None:
        notes.append("Choose an area to apply the walking limit; it needs a starting point.")
    if parser_out.fallback_reason is not None:
        notes.append("The AI parser was unavailable, so the built-in rules read your question.")
    if q.is_empty:
        notes.append(
            "No budget, area, dish or preference was recognised, so these are the best "
            "overall options. Try e.g. “TSC er kache 80 takar moddhe khichuri”."
        )
    if q.mentions_today:
        notes.append(
            "Shown: open places with the item marked available. MealMind does not have a live "
            "daily menu, so check at the counter."
        )

    intent: s.Intent = "places"
    recommendations = None
    dish_out: list[s.DishMatchOut] = []
    healthy_out: list[s.HealthyMatchOut] = []
    if q.dish:
        intent = "dish"
        if q.health_tags:
            notes.append("Healthy-food tags are not applied to a dish search.")
        dish_out, total = dishes(db, settings, scope, q, origin)
    elif q.health_tags:
        intent = "healthy"
        healthy_out, total = healthy(db, settings, scope, q, origin)
    else:
        recommendations = rec.recommend(
            db,
            settings,
            user,
            scope.institution_id or 1,
            rec.Params(
                mode=mode,
                origin=origin,
                budget_bdt=q.budget_bdt,
                max_walk_minutes=q.max_walk_minutes if origin is not None else None,
                vegetarian_only=True if q.vegetarian else None,
                limit=PLACES_LIMIT,
            ),
        )
        total = recommendations.eligible

    return s.AssistantResponse(
        intent=intent,
        parser=parser_out,
        interpretation=s.InterpretationOut(
            budget_bdt=q.budget_bdt,
            max_walk_minutes=q.max_walk_minutes,
            origin=rs.OriginOut(source=origin.source, area=origin.area)
            if origin
            else rs.OriginOut(source="none"),
            origin_reason=origin_reason,
            department=department,
            dish=q.dish,
            health_tags=[HealthTag(t) for t in q.health_tags],
            vegetarian_only=bool(q.vegetarian),
            mode=mode,
            chips=[
                s.ChipOut(field=c.field, value=c.value, matched_text=c.matched_text)
                for c in q.chips
            ],
        ),
        notes=notes,
        recommendations=recommendations,
        dishes=dish_out,
        healthy=healthy_out,
        total=total,
    )
