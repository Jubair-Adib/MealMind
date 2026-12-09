"""Live crowd and waiting time (Feature 07).

Who reports: a place's canteen manager or a MealMind admin (counted as staff, which decides the
status on its own) and any signed-in active account (counted as a student report). Anti-spam:
one student report per account and place every ``STUDENT_REPORT_INTERVAL_MINUTES``, plus a
per-account hourly cap. Synthetic accounts cannot report on real places. Provenance follows
the reporting account (as for meal plans), so real reports on demo places block a demo reset.
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from mealmind_api.core.config import Settings
from mealmind_api.core.errors import ForbiddenError, RateLimitedError
from mealmind_api.db.enums import AccountStatus, CrowdLevel, CrowdSource, UserRole
from mealmind_api.modules.audit.service import record_audit
from mealmind_api.modules.canteen_demand.managers import assigned_places
from mealmind_api.modules.canteen_demand.service import DHAKA
from mealmind_api.modules.catalog.models import CampusArea, FoodPlace, PlaceCategory
from mealmind_api.modules.catalog.service import PlaceFilters, _datasets, is_public
from mealmind_api.modules.crowd import schemas as s
from mealmind_api.modules.crowd.models import CrowdReport
from mealmind_api.modules.crowd.status import (
    BAND_MINUTES,
    LEVELS,
    LIVE_MINUTES,
    STUDENT_REPORT_INTERVAL_MINUTES,
    Report,
    Status,
    live_status,
)
from mealmind_api.modules.identity.models import User
from mealmind_api.modules.identity.rate_limit import consume

HOURLY_REPORT_CAP = 20
LIST_LOOKBACK = timedelta(hours=12)  # place page: recent reports kept for context


def _start_of_dhaka_day(now: datetime) -> datetime:
    """Midnight in Asia/Dhaka for ``now``, as UTC: the list's "earlier today" cutoff."""
    local = now.astimezone(DHAKA)
    return local.replace(hour=0, minute=0, second=0, microsecond=0).astimezone(UTC)


def status_out(st: Status) -> s.CrowdStatusOut:
    low, high = BAND_MINUTES[st.wait_band] if st.wait_band else (None, None)
    return s.CrowdStatusOut(
        live=st.live,
        level=st.level,
        wait_band=st.wait_band,
        wait_min_minutes=low,
        wait_max_minutes=high,
        source=st.source,
        reports=st.reports,
        confidence=st.confidence,
        updated_at=st.updated_at,
        age_minutes=st.age_minutes,
        live_minutes=LIVE_MINUTES,
    )


def _reports(
    db: Session, place_ids: list[uuid.UUID], since: datetime
) -> dict[uuid.UUID, list[Report]]:
    out: dict[uuid.UUID, list[Report]] = {p: [] for p in place_ids}
    if not place_ids:
        return out
    rows = db.execute(
        select(
            CrowdReport.place_id,
            CrowdReport.user_id,
            CrowdReport.source,
            CrowdReport.level,
            CrowdReport.wait_band,
            CrowdReport.reported_at,
        ).where(CrowdReport.place_id.in_(place_ids), CrowdReport.reported_at >= since)
    ).all()
    for place_id, user_id, source, level, band, at in rows:
        out[place_id].append(Report(user_id, source, level, band, at))
    return out


def place_status(db: Session, place: FoodPlace, now: datetime | None = None) -> Status:
    now = now or datetime.now(UTC)
    reports = _reports(db, [place.id], now - LIST_LOOKBACK)[place.id]
    if not reports:  # older than the lookback: still say when the last report was
        last = db.execute(
            select(CrowdReport.reported_at)
            .where(CrowdReport.place_id == place.id)
            .order_by(CrowdReport.reported_at.desc())
            .limit(1)
        ).scalar_one_or_none()
        if last is not None:
            return Status(
                False, None, None, None, 0, None, last, int((now - last).total_seconds() // 60)
            )
    return live_status(reports, now)


def crowd_list(db: Session, scope: PlaceFilters, now: datetime | None = None) -> s.CrowdListOut:
    now = now or datetime.now(UTC)
    since = _start_of_dhaka_day(now)
    stmt = (
        select(FoodPlace, PlaceCategory.name, CampusArea.name)
        .join(PlaceCategory, PlaceCategory.id == FoodPlace.category_id)
        .outerjoin(CampusArea, CampusArea.id == FoodPlace.campus_area_id)
        .where(
            is_public(),
            FoodPlace.id.in_(select(CrowdReport.place_id).where(CrowdReport.reported_at >= since)),
        )
    )
    if scope.institution_id is not None:
        stmt = stmt.where(FoodPlace.institution_id == scope.institution_id)
    if scope.datasets is not None:
        stmt = stmt.where(_datasets(FoodPlace.synthetic_dataset, scope.datasets))
    rows = db.execute(stmt).all()
    reports = _reports(db, [p.id for p, _, _ in rows], since)
    live: list[tuple[tuple[int, int, str], s.CrowdPlaceOut]] = []
    stale: list[tuple[datetime, s.CrowdPlaceOut]] = []
    for place, category, area in rows:
        st = live_status(reports[place.id], now)
        out = s.CrowdPlaceOut(
            id=place.id,
            slug=place.slug,
            name=place.name,
            category_name=category,
            area_name=area,
            synthetic_dataset=place.synthetic_dataset,
            status=status_out(st),
        )
        if st.live and st.level and st.wait_band:
            live.append(
                ((LEVELS.index(st.level), list(BAND_MINUTES).index(st.wait_band), place.name), out)
            )
        elif st.updated_at:
            stale.append((st.updated_at, out))
    live.sort(key=lambda t: t[0])
    stale.sort(key=lambda t: t[0], reverse=True)
    return s.CrowdListOut(
        live=[o for _, o in live],
        not_live=[o for _, o in stale],
        live_minutes=LIVE_MINUTES,
        generated_at=now,
    )


# ---- Reporting --------------------------------------------------------------------------------


def _is_staff(db: Session, user: User, place: FoodPlace) -> bool:
    if user.role not in (UserRole.ADMIN, UserRole.CANTEEN_MANAGER):
        return False
    if user.institution_id != place.institution_id:
        return False
    allowed = assigned_places(db, user)
    return allowed is None or place.id in allowed


def _last_report(db: Session, user: User, place: FoodPlace) -> datetime | None:
    return db.execute(
        select(CrowdReport.reported_at)
        .where(CrowdReport.user_id == user.id, CrowdReport.place_id == place.id)
        .order_by(CrowdReport.reported_at.desc())
        .limit(1)
    ).scalar_one_or_none()


def you(
    db: Session,
    settings: Settings,
    user: User,
    place: FoodPlace,
    now: datetime | None = None,
) -> s.YouOut:
    now = now or datetime.now(UTC)
    if user.status != AccountStatus.ACTIVE:
        return s.YouOut(
            can_report=False, reason="Your account is not active.", source=None, next_report_at=None
        )
    if user.is_synthetic and not place.is_synthetic:
        return s.YouOut(
            can_report=False,
            reason="Synthetic accounts cannot report on real places.",
            source=None,
            next_report_at=None,
        )
    if _is_staff(db, user, place):
        return s.YouOut(can_report=True, reason=None, source=CrowdSource.STAFF, next_report_at=None)
    # Student reports: same rule as reviews, so throwaway accounts cannot move a shared crowd
    # level (staff reports rely on their admin-assigned role instead).
    if settings.review_requires_verified_email and user.email_verified_at is None:
        return s.YouOut(
            can_report=False,
            reason="Confirm your email address to report how busy a place is.",
            source=CrowdSource.STUDENT,
            next_report_at=None,
        )
    last = _last_report(db, user, place)
    nxt = last + timedelta(minutes=STUDENT_REPORT_INTERVAL_MINUTES) if last else None
    if nxt and nxt > now:
        return s.YouOut(
            can_report=False,
            reason="You reported here recently.",
            source=CrowdSource.STUDENT,
            next_report_at=nxt,
        )
    return s.YouOut(can_report=True, reason=None, source=CrowdSource.STUDENT, next_report_at=None)


def report(
    db: Session, settings: Settings, user: User, place: FoodPlace, data: s.CrowdReportIn
) -> CrowdReport:
    now = datetime.now(UTC)
    me = you(db, settings, user, place, now)
    if not me.can_report:
        if me.next_report_at:
            wait = max(1, int((me.next_report_at - now).total_seconds()))
            raise RateLimitedError(
                f"You can report this place again in {(wait + 59) // 60} min.",
                headers={"Retry-After": str(wait)},
            )
        raise ForbiddenError(me.reason or "You cannot report this place.")
    hits, start, window = consume(
        db, settings, scope="crowd_report", key=str(user.id), window_seconds=3600, now=now
    )
    if hits > HOURLY_REPORT_CAP:
        retry = max(1, int((start + timedelta(seconds=window) - now).total_seconds()))
        raise RateLimitedError(
            "Too many crowd reports this hour. Please try again later.",
            headers={"Retry-After": str(retry)},
        )
    row = CrowdReport(
        place_id=place.id,
        user_id=user.id,
        institution_id=place.institution_id,
        source=me.source or CrowdSource.STUDENT,
        level=data.level,
        wait_band=data.wait_band,
        reported_at=now,
        is_synthetic=user.is_synthetic,
        synthetic_dataset=user.synthetic_dataset,
    )
    db.add(row)
    db.flush()
    if row.source == CrowdSource.STAFF:
        record_audit(
            db,
            "crowd.staff_update",
            actor_id=user.id,
            target_type="food_place",
            target_id=place.id,
            details={"level": data.level.value, "wait_band": data.wait_band.value},
        )
    return row


__all__ = ["CrowdLevel", "crowd_list", "place_status", "report", "status_out", "you"]
