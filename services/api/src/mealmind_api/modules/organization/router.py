"""/api/v1/profile and /api/v1/reference — student profile and university reference data."""

from __future__ import annotations

from fastapi import APIRouter
from pydantic import BaseModel, ConfigDict, Field

from mealmind_api.core.errors import NotFoundError
from mealmind_api.db.enums import AcademicUnitKind, DataSource, Residency
from mealmind_api.modules.audit.service import record_audit
from mealmind_api.modules.identity.deps import CsrfProtected, CurrentAuth, DbDep, SettingsDep
from mealmind_api.modules.identity.schemas import ProfileOut
from mealmind_api.modules.institutions.service import active_institution_id
from mealmind_api.modules.organization import service
from mealmind_api.schemas.common import StrictModel
from mealmind_api.schemas.errors import error_responses

profile_router = APIRouter(prefix="/profile", tags=["profile"])
reference_router = APIRouter(prefix="/reference", tags=["reference"])

ERRORS = error_responses(401, 403, 404, 422)


class ProfileUpdateRequest(StrictModel):
    display_name: str = Field(min_length=2, max_length=80)
    academic_unit_id: int | None = Field(default=None, ge=1)
    residential_hall_id: int | None = Field(default=None, ge=1)
    residency: Residency | None = None
    admission_session: str | None = Field(
        default=None, pattern=r"^[0-9]{4}-[0-9]{2}$", examples=["2022-23"]
    )


class AcademicUnitOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    short_name: str | None
    kind: AcademicUnitKind
    faculty_name: str | None
    data_source: DataSource
    is_synthetic: bool


class ResidentialHallOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    short_name: str | None
    data_source: DataSource
    is_synthetic: bool


@profile_router.get("", response_model=ProfileOut, responses=ERRORS, summary="My student profile")
def get_my_profile(db: DbDep, ctx: CurrentAuth) -> ProfileOut:
    profile = service.get_profile(db, ctx.user.id)
    if profile is None:
        raise NotFoundError("Profile not found.")
    return service.to_profile_out(db, profile)


@profile_router.put(
    "",
    response_model=ProfileOut,
    dependencies=[CsrfProtected],
    responses=ERRORS,
    summary="Create/update my student profile (DU-verification status is not editable)",
)
def update_my_profile(body: ProfileUpdateRequest, db: DbDep, ctx: CurrentAuth) -> ProfileOut:
    profile = service.get_profile(db, ctx.user.id)
    if profile is None:
        raise NotFoundError("Profile not found.")
    service.update_profile(
        db,
        profile,
        display_name=body.display_name,
        academic_unit_id=body.academic_unit_id,
        residential_hall_id=body.residential_hall_id,
        residency=body.residency,
        admission_session=body.admission_session,
    )
    record_audit(
        db, "profile.updated", actor_id=ctx.user.id, target_type="user", target_id=ctx.user.id
    )
    db.commit()
    return service.to_profile_out(db, profile)


@reference_router.get(
    "/academic-units", response_model=list[AcademicUnitOut], summary="Departments and institutes"
)
def academic_units(db: DbDep, settings: SettingsDep) -> list[AcademicUnitOut]:
    units = service.list_academic_units(
        db, active_institution_id(db, settings), settings.visible_synthetic_datasets
    )
    return [AcademicUnitOut.model_validate(u) for u in units]


@reference_router.get(
    "/residential-halls", response_model=list[ResidentialHallOut], summary="Residential halls"
)
def residential_halls(db: DbDep, settings: SettingsDep) -> list[ResidentialHallOut]:
    halls = service.list_halls(
        db, active_institution_id(db, settings), settings.visible_synthetic_datasets
    )
    return [ResidentialHallOut.model_validate(h) for h in halls]
