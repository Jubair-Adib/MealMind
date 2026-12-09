"""Canteen managers (Feature 02): who may run which canteen, and the manager dashboard.

* Access: admins see every canteen of their institution; a canteen manager sees only the
  canteens assigned to them (anything else is "not found", never "forbidden", so managers
  cannot probe which canteens exist).
* Assignment (admins only): a student or an existing manager of the same institution becomes
  a canteen manager of a canteen; removing their last canteen makes them a student again.
  Every role change ends the account's sessions (as for any role change) and is audit-logged.
  Synthetic accounts never manage real canteens.
* Dashboard: one day's meals sold, estimated revenue (sold times price), leftovers and the place's
  student rating with its review count, plus sales per item.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import date, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from mealmind_api.core.config import Settings
from mealmind_api.core.errors import ConflictError, ForbiddenError, NotFoundError
from mealmind_api.db.enums import AccountStatus, UserRole
from mealmind_api.modules.audit.service import record_audit
from mealmind_api.modules.canteen_demand import schemas as s
from mealmind_api.modules.canteen_demand.models import (
    CanteenManagerAssignment,
    CanteenSalesRecord,
    MealIntention,
)
from mealmind_api.modules.canteen_demand.service import (
    _place_out,
    _stats,
    get_place,
    list_places,
    today_dhaka,
)
from mealmind_api.modules.catalog.models import MenuItem, PlaceRatingSummary
from mealmind_api.modules.identity.models import User
from mealmind_api.modules.identity.service import revoke_user_sessions
from mealmind_api.modules.organization.models import StudentProfile

# ---- Access -----------------------------------------------------------------------------------


def assigned_places(db: Session, user: User) -> set[uuid.UUID] | None:
    """The canteens this account may see: None = all (admins), else the assigned ones."""
    if user.role == UserRole.ADMIN:
        return None
    return set(
        db.execute(
            select(CanteenManagerAssignment.place_id).where(
                CanteenManagerAssignment.user_id == user.id
            )
        ).scalars()
    )


def check_access(db: Session, user: User, place_id: uuid.UUID) -> None:
    allowed = assigned_places(db, user)
    if allowed is not None and place_id not in allowed:
        raise NotFoundError("Food place not found.")


def places_for(db: Session, settings: Settings, user: User) -> list[s.DemandPlaceOut]:
    return list_places(db, settings, user.institution_id, only=assigned_places(db, user))


# ---- Dashboard --------------------------------------------------------------------------------


@dataclass
class _ItemDay:
    name: str
    sold: int = 0
    prepared: int = 0
    leftover: int | None = None
    sold_out: bool = False
    revenue: int | None = None


def dashboard(
    db: Session, settings: Settings, user: User, place_id: uuid.UUID, day: date | None
) -> s.DashboardOut:
    check_access(db, user, place_id)
    place, category = get_place(db, settings, user.institution_id, place_id)
    today = today_dhaka()
    if day is None:
        latest = db.execute(
            select(func.max(CanteenSalesRecord.service_date)).where(
                CanteenSalesRecord.place_id == place.id, CanteenSalesRecord.service_date <= today
            )
        ).scalar_one()
        day = latest or today
    elif day > today:
        raise NotFoundError("No sales can be recorded for a future day yet.")

    rows = db.execute(
        select(CanteenSalesRecord, MenuItem)
        .join(MenuItem, MenuItem.id == CanteenSalesRecord.menu_item_id)
        .where(CanteenSalesRecord.place_id == place.id, CanteenSalesRecord.service_date == day)
    ).all()
    per_item: dict[uuid.UUID, _ItemDay] = {}
    unpriced: set[uuid.UUID] = set()
    leftover_unrecorded = 0
    for rec, item in rows:
        agg = per_item.setdefault(item.id, _ItemDay(item.name))
        agg.sold += rec.sold_qty
        agg.prepared += rec.prepared_qty
        agg.sold_out = agg.sold_out or rec.sold_out
        if rec.leftover_qty is None:
            leftover_unrecorded += 1
        else:
            agg.leftover = (agg.leftover or 0) + rec.leftover_qty
        price = rec.price_bdt if rec.price_bdt is not None else item.current_price_bdt
        if price is None:
            unpriced.add(item.id)
        else:
            agg.revenue = (agg.revenue or 0) + rec.sold_qty * price

    items = [
        s.DashboardItem(
            menu_item_id=item_id,
            item_name=a.name,
            sold=a.sold,
            prepared=a.prepared,
            leftover=a.leftover,
            sold_out=a.sold_out,
            revenue_bdt=a.revenue,
        )
        for item_id, a in per_item.items()
    ]
    items.sort(key=lambda i: (-i.sold, i.item_name.lower()))
    leftovers = [i.leftover for i in items if i.leftover is not None]

    last_week = db.execute(
        select(func.sum(CanteenSalesRecord.sold_qty)).where(
            CanteenSalesRecord.place_id == place.id,
            CanteenSalesRecord.service_date == day - timedelta(days=7),
        )
    ).scalar_one()
    summary = db.get(PlaceRatingSummary, place.id)
    rating_count = summary.review_count if summary else 0
    plans = db.execute(
        select(func.count()).where(
            MealIntention.place_id == place.id,
            MealIntention.service_date == day + timedelta(days=1),
        )
    ).scalar_one()

    return s.DashboardOut(
        place=_place_out(place, category, _stats(db, [place.id]).get(place.id)),
        day=day,
        is_today=day == today,
        has_records=bool(items),
        meals_sold=sum(i.sold for i in items),
        meals_prepared=sum(i.prepared for i in items),
        leftover=sum(leftovers) if leftovers else None,
        leftover_unrecorded=leftover_unrecorded,
        revenue_bdt=sum(i.revenue_bdt or 0 for i in items),
        revenue_unpriced_items=len(unpriced),
        sold_same_day_last_week=int(last_week) if last_week is not None else None,
        rating_average=round(summary.overall_sum / rating_count, 1)
        if summary and rating_count
        else None,
        rating_count=rating_count,
        student_plans_next_day=int(plans),
        synthetic=place.is_synthetic,
        items=items,
    )


# ---- Assignment (admins) ----------------------------------------------------------------------


def list_managers(
    db: Session, settings: Settings, admin: User, place_id: uuid.UUID
) -> list[s.ManagerOut]:
    get_place(db, settings, admin.institution_id, place_id)
    rows = db.execute(
        select(CanteenManagerAssignment, User, StudentProfile.display_name)
        .join(User, User.id == CanteenManagerAssignment.user_id)
        .outerjoin(StudentProfile, StudentProfile.user_id == User.id)
        .where(CanteenManagerAssignment.place_id == place_id)
        .order_by(User.email)
    ).all()
    return [
        s.ManagerOut(
            user_id=user.id,
            email=user.email,
            display_name=name,
            is_synthetic=user.is_synthetic,
            assigned_at=a.created_at,
        )
        for a, user, name in rows
    ]


def assign_manager(
    db: Session, settings: Settings, admin: User, place_id: uuid.UUID, email: str
) -> None:
    place, _ = get_place(db, settings, admin.institution_id, place_id)
    user = db.execute(
        select(User)
        .where(User.email == email.strip().lower(), User.institution_id == admin.institution_id)
        .with_for_update()
    ).scalar_one_or_none()
    if user is None:
        raise NotFoundError("No account with that email in your institution.")
    if user.role not in (UserRole.STUDENT, UserRole.CANTEEN_MANAGER):
        raise ConflictError(
            "Admins and moderators cannot also be canteen managers.", code="role_conflict"
        )
    if user.status != AccountStatus.ACTIVE:
        raise ConflictError("That account is not active.", code="inactive_account")
    if user.is_synthetic and not place.is_synthetic:
        raise ForbiddenError("Synthetic accounts cannot manage real canteens.")
    if db.get(CanteenManagerAssignment, (user.id, place.id)) is not None:
        return
    db.add(
        CanteenManagerAssignment(
            user_id=user.id,
            place_id=place.id,
            institution_id=place.institution_id,
            assigned_by_id=admin.id,
            is_synthetic=user.is_synthetic,
            synthetic_dataset=user.synthetic_dataset,
        )
    )
    if user.role != UserRole.CANTEEN_MANAGER:
        user.role = UserRole.CANTEEN_MANAGER
        revoke_user_sessions(db, user.id, "role_changed")
    record_audit(
        db,
        "canteen_demand.manager_assigned",
        actor_id=admin.id,
        target_type="food_place",
        target_id=place.id,
        details={"user_id": str(user.id)},
    )
    db.flush()


def remove_manager(
    db: Session, settings: Settings, admin: User, place_id: uuid.UUID, user_id: uuid.UUID
) -> None:
    place, _ = get_place(db, settings, admin.institution_id, place_id)
    assignment = db.get(CanteenManagerAssignment, (user_id, place.id))
    if assignment is None:
        raise NotFoundError("That account does not manage this canteen.")
    db.delete(assignment)
    db.flush()
    remaining = db.execute(
        select(func.count()).where(CanteenManagerAssignment.user_id == user_id)
    ).scalar_one()
    user = db.get(User, user_id, with_for_update=True)
    if user is not None and remaining == 0 and user.role == UserRole.CANTEEN_MANAGER:
        user.role = UserRole.STUDENT
        revoke_user_sessions(db, user.id, "role_changed")
    record_audit(
        db,
        "canteen_demand.manager_removed",
        actor_id=admin.id,
        target_type="food_place",
        target_id=place.id,
        details={"user_id": str(user_id), "role_reverted": remaining == 0},
    )
    db.flush()
