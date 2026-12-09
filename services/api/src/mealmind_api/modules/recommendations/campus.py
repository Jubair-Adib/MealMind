"""Hall and department based picks (Feature 08, FR-19). Rules: cohorts.py, ADR 0019.

Every section ranks only places that pass the student's hard filters, with the usual weighted
score, then adds popularity as one extra factor. Walking limits are hard filters here, measured
from the section's anchor: the student's chosen start (department and hall popularity, trending)
or their department's campus area ("near your department", hidden gems).
"""

from __future__ import annotations

import dataclasses
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from mealmind_api.core.config import Settings
from mealmind_api.db.enums import Residency, ReviewStatus
from mealmind_api.modules.catalog import schemas as cs
from mealmind_api.modules.catalog.models import CampusArea
from mealmind_api.modules.catalog.service import lat_of, lon_of
from mealmind_api.modules.engagement.models import Review
from mealmind_api.modules.geo.distance import haversine_m
from mealmind_api.modules.identity.models import User
from mealmind_api.modules.organization.models import (
    AcademicUnit,
    ResidentialHall,
    StudentProfile,
)
from mealmind_api.modules.recommendations import cohorts as c
from mealmind_api.modules.recommendations import schemas as s
from mealmind_api.modules.recommendations import scoring as sc
from mealmind_api.modules.recommendations.service import (
    Origin,
    Params,
    Snapshot,
    _context,
    _item,
    _visible,
    build_request,
    preferences_out,
    snapshot,
)

MODE = sc.MODES["best_overall"]


def _likes(db: Session, user: User, snap: Snapshot, datasets: tuple[str, ...]) -> list[c.Like]:
    slug_of = {m.id: slug for slug, m in snap.meta.items()}
    rows = db.execute(
        select(
            Review.place_id,
            Review.author_id,
            StudentProfile.academic_unit_id,
            StudentProfile.residential_hall_id,
            Review.created_at,
        )
        .join(User, User.id == Review.author_id)
        .outerjoin(StudentProfile, StudentProfile.user_id == Review.author_id)
        .where(
            Review.status == ReviewStatus.PUBLISHED,
            Review.rating_overall >= c.LIKED_MIN_OVERALL,
            Review.author_id != user.id,
            Review.place_id.in_(list(slug_of)),
            User.institution_id == user.institution_id,
            _visible(User.synthetic_dataset, datasets),
        )
    ).all()
    return [c.Like(slug_of[p], a, u, h, at) for p, a, u, h, at in rows]


def _department_area(
    db: Session, unit_id: int, institution_id: int, datasets: tuple[str, ...]
) -> Origin | None:
    row = db.execute(
        select(CampusArea, lat_of(CampusArea.centroid), lon_of(CampusArea.centroid))
        .where(
            CampusArea.academic_unit_id == unit_id,
            CampusArea.institution_id == institution_id,
            CampusArea.centroid.is_not(None),
            _visible(CampusArea.synthetic_dataset, datasets),
        )
        .order_by(CampusArea.name)
        .limit(1)
    ).first()
    if row is None:
        return None
    area, lat, lon = row
    out = cs.AreaOut(slug=area.slug, name=area.name, kind=area.kind)
    return Origin(float(lat), float(lon), "area", out, area.id)


def _rank(snap: Snapshot, req: sc.Request, origin: Origin | None) -> list[sc.Scored]:
    if origin is not None:
        req = dataclasses.replace(req, has_origin=True, strict_walk_limit=True)
        distances = {
            f.key: haversine_m(origin.latitude, origin.longitude, f.latitude, f.longitude)
            if f.latitude is not None and f.longitude is not None
            else None
            for f in snap.features
        }
    else:
        req = dataclasses.replace(req, has_origin=False, strict_walk_limit=False)
        distances = {}
    return sc.rank(list(snap.features), req, MODE, snap.priors, distances).items


def _picks(
    picks: list[c.Pick], snap: Snapshot, settings: Settings, signal: str
) -> list[s.CampusPickOut]:
    out = []
    for i, p in enumerate(picks, 1):
        out.append(
            s.CampusPickOut(
                item=_item(i, p.scored, snap.meta[p.scored.place.key], settings),
                final_score=round(p.final, 4),
                popularity=round(p.popularity, 4),
                students=p.count,
                signal=signal.format(
                    n=p.count,
                    mean=p.extra.get("mean", ""),
                    reviews=p.extra.get("reviews", ""),
                ),
            )
        )
    return out


def _section(
    key: s.CampusSectionKey,
    title: str,
    rule: str,
    picks: list[s.CampusPickOut],
    anchor: Origin | None,
    status: s.CampusSectionStatus | None = None,
) -> s.CampusSectionOut:
    return s.CampusSectionOut(
        key=key,
        title=title,
        rule=rule,
        status=status or ("ok" if picks else "empty"),
        anchor=anchor.area if anchor else None,
        picks=picks,
    )


def campus_picks(
    db: Session,
    settings: Settings,
    user: User,
    institution_id: int,
    params: Params,
    now: datetime | None = None,
) -> s.CampusPicksResponse:
    now = now or datetime.now(UTC)
    datasets = settings.visible_synthetic_datasets
    profile = db.get(StudentProfile, user.id)
    unit = (
        db.get(AcademicUnit, profile.academic_unit_id)
        if profile and profile.academic_unit_id
        else None
    )
    hall = (
        db.get(ResidentialHall, profile.residential_hall_id)
        if profile and profile.residential_hall_id
        else None
    )
    prefs = preferences_out(db, user)
    req, source = build_request(settings, prefs, params)
    snap = snapshot(db, institution_id, datasets)
    likes = _likes(db, user, snap, datasets)
    origin = params.origin
    walk = f"within {req.max_walk_minutes} min walk (estimate)"
    min_n = c.MIN_STUDENTS
    near_you = _rank(snap, req, origin)
    sections: list[s.CampusSectionOut] = []

    dept_popular: list[c.Pick] = []
    hall_popular: list[c.Pick] = []
    unit_label = (unit.short_name or unit.name) if unit else None
    if unit is None:
        sections.append(
            _section(
                "department_popular",
                "Popular in your department",
                "Add your department to your profile to see this.",
                [],
                None,
                "needs_department",
            )
        )
    else:
        dept_popular = c.popular(near_you, c.count_likes(likes, unit_id=unit.id))
        sections.append(
            _section(
                "department_popular",
                f"Popular among {unit_label} students",
                f"Rated 4★ or more by at least {min_n} {unit_label} students"
                + (f", {walk} of your start" if origin else "")
                + ", within your budget.",
                _picks(dept_popular, snap, settings, f"{{n}} {unit_label} students rated it 4★+"),
                origin,
            )
        )

    if hall is None:
        sections.append(
            _section(
                "hall_popular",
                "Popular in your hall",
                "Add your hall to your profile to see this.",
                [],
                None,
                "needs_hall",
            )
        )
    else:
        people = "residents" if profile and profile.residency == Residency.RESIDENT else "students"
        hall_label = hall.short_name or hall.name
        hall_popular = c.popular(near_you, c.count_likes(likes, hall_id=hall.id))
        sections.append(
            _section(
                "hall_popular",
                f"Popular among {hall.name} {people}",
                f"Rated 4★ or more by at least {min_n} students of {hall.name}"
                + (f", {walk} of your start" if origin else "")
                + ", within your budget.",
                _picks(
                    hall_popular,
                    snap,
                    settings,
                    f"{{n}} {hall_label} students rated it 4★+",
                ),
                origin,
            )
        )

    dept_area = _department_area(db, unit.id, institution_id, datasets) if unit else None
    if unit is None or dept_area is None or dept_area.area is None:
        status: s.CampusSectionStatus = "needs_department" if unit is None else "no_department_area"
        why = (
            "Add your department to your profile to see this."
            if unit is None
            else "Your department's location is not on the map yet, so nearby places cannot be "
            "worked out. Staff can add it as a campus area."
        )
        sections.append(
            _section("near_department", "Popular near your department", why, [], None, status)
        )
        sections.append(
            _section("hidden_gems", "Hidden gems near your department", why, [], None, status)
        )
    else:
        near_dept = _rank(snap, req, dept_area)
        near_popular = c.popular(near_dept, c.count_likes(likes))
        name = dept_area.area.name
        sections.append(
            _section(
                "near_department",
                f"Popular near {name}",
                f"Rated 4★ or more by at least {min_n} students, {walk} of {name}, within your "
                "budget.",
                _picks(near_popular, snap, settings, "{n} students rated it 4★+"),
                dept_area,
            )
        )
        sections.append(
            _section(
                "hidden_gems",
                "Hidden gems near your department",
                f"At least {c.GEM_MIN_REVIEWS} reviews averaging {c.GEM_MIN_MEAN}/5 or more, but "
                f"no more reviews than most places and not popular yet, {walk} of {name}, within "
                "your budget.",
                _picks(
                    c.hidden_gems(
                        near_dept,
                        (f.overall.count for f in snap.features),
                        {p.scored.place.key for p in [*dept_popular, *hall_popular, *near_popular]},
                    ),
                    snap,
                    settings,
                    "{mean}/5 from only {reviews} reviews",
                ),
                dept_area,
            )
        )

    if origin is None:
        sections.append(
            _section(
                "trending_near_you",
                "Trending near you",
                "Choose your location or an area to see what is trending near you.",
                [],
                None,
                "needs_location",
            )
        )
    else:
        where = origin.area.name if origin.area else "you"
        sections.append(
            _section(
                "trending_near_you",
                f"Trending near {where}",
                f"At least {min_n} students rated it 4★ or more in the last {c.TRENDING_DAYS} "
                f"days, more than usual, {walk}, within your budget.",
                _picks(
                    c.trending(near_you, likes, now),
                    snap,
                    settings,
                    f"{{n}} students rated it 4★+ in the last {c.TRENDING_DAYS} days",
                ),
                origin,
            )
        )

    notes = [
        "Popularity counts published reviews of 4★ or more by other students; your own reviews "
        f"and private activity are never used. A group needs at least {min_n} students before "
        "a place counts as popular with it.",
        f"Popularity is an extra factor ({round(c.POPULARITY_WEIGHT * 100)} %) on top of your "
        "usual match score, applied only to places within your budget and walking limit.",
    ]
    if origin is None:
        notes.append(
            "No starting point chosen: department and hall picks are not limited by distance."
        )
    return s.CampusPicksResponse(
        department=unit.name if unit else None,
        hall=hall.name if hall else None,
        context=_context(req, MODE, origin, source, sc.mode_weights(MODE, req.weights)),
        popularity_weight=c.POPULARITY_WEIGHT,
        min_students=min_n,
        sections=sections,
        notes=notes,
    )
