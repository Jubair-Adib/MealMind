"""/api/v1/admin/users — account administration (admin only)."""

from __future__ import annotations

import uuid
from datetime import datetime

from fastapi import APIRouter, Query
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import delete, func, select

from mealmind_api.core.errors import ConflictError, NotFoundError
from mealmind_api.db.enums import AccountStatus, DuVerificationStatus, UserRole
from mealmind_api.modules.audit.service import record_audit
from mealmind_api.modules.identity.deps import AdminAuth, CsrfProtected, DbDep
from mealmind_api.modules.identity.models import User
from mealmind_api.modules.identity.service import revoke_user_sessions
from mealmind_api.modules.organization.models import StudentProfile
from mealmind_api.schemas.common import Page, StrictModel
from mealmind_api.schemas.errors import error_responses

router = APIRouter(prefix="/admin/users", tags=["admin"])
ERRORS = error_responses(401, 403, 404, 409)


class AdminUserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    email: str
    role: UserRole
    status: AccountStatus
    email_verified_at: datetime | None
    is_synthetic: bool
    created_at: datetime
    last_login_at: datetime | None
    display_name: str | None = None
    du_verification_status: DuVerificationStatus | None = None


class AdminUserUpdate(StrictModel):
    role: UserRole | None = None
    status: AccountStatus | None = None
    reason: str = Field(min_length=3, max_length=500)


def _out(user: User, profile: StudentProfile | None) -> AdminUserOut:
    out = AdminUserOut.model_validate(user)
    if profile is not None:
        out.display_name = profile.display_name
        out.du_verification_status = profile.du_verification_status
    return out


@router.get("", response_model=Page[AdminUserOut], responses=ERRORS, summary="List accounts")
def list_users(
    db: DbDep,
    _ctx: AdminAuth,
    q: str | None = Query(default=None, max_length=254, description="Email prefix"),
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
) -> Page[AdminUserOut]:
    stmt = select(User, StudentProfile).outerjoin(StudentProfile, StudentProfile.user_id == User.id)
    count = select(func.count()).select_from(User)
    if q:
        pattern = q.strip().lower().replace("\\", "\\\\").replace("%", r"\%").replace("_", r"\_")
        stmt = stmt.where(User.email.like(f"{pattern}%", escape="\\"))
        count = count.where(User.email.like(f"{pattern}%", escape="\\"))
    rows = db.execute(stmt.order_by(User.created_at.desc(), User.id).limit(limit).offset(offset))
    return Page[AdminUserOut](
        items=[_out(u, p) for u, p in rows.all()],
        total=db.execute(count).scalar_one(),
        limit=limit,
        offset=offset,
    )


@router.patch(
    "/{user_id}",
    response_model=AdminUserOut,
    dependencies=[CsrfProtected],
    responses=ERRORS,
    summary="Change a user's role or account status",
)
def update_user(
    user_id: uuid.UUID, body: AdminUserUpdate, db: DbDep, ctx: AdminAuth
) -> AdminUserOut:
    user = db.get(User, user_id, with_for_update=True)
    if user is None:
        raise NotFoundError("User not found.")
    if user.id == ctx.user.id:
        raise ConflictError("You cannot change your own role or status.", code="self_change")
    changes: dict[str, str] = {}
    if body.role is not None and body.role != user.role:
        changes["role"] = f"{user.role.value}->{body.role.value}"
        if user.role == UserRole.CANTEEN_MANAGER:
            # Leaving the manager role ends every canteen assignment, so a later promotion
            # never silently restores access to old canteens' sales data.
            from mealmind_api.modules.canteen_demand.models import CanteenManagerAssignment

            mine = CanteenManagerAssignment.user_id == user.id
            removed = db.scalar(
                select(func.count()).select_from(CanteenManagerAssignment).where(mine)
            )
            db.execute(delete(CanteenManagerAssignment).where(mine))
            changes["canteen_assignments_removed"] = str(removed or 0)
        user.role = body.role
        revoke_user_sessions(db, user.id, "role_changed")
    if body.status is not None and body.status != user.status:
        changes["status"] = f"{user.status.value}->{body.status.value}"
        user.status = body.status
        if body.status != AccountStatus.ACTIVE:
            revoke_user_sessions(db, user.id, "account_suspended")
    record_audit(
        db,
        "admin.user_updated",
        actor_id=ctx.user.id,
        target_type="user",
        target_id=user.id,
        details={"changes": changes, "reason": body.reason},
    )
    db.commit()
    return _out(user, db.get(StudentProfile, user.id))
