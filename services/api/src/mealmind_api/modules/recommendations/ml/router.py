"""Admin endpoints for learned-ranker management (research dashboard, activation, rollback)."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Path, Response

from mealmind_api.modules.identity.deps import AdminAuth, CsrfProtected, DbDep, SettingsDep
from mealmind_api.modules.recommendations import schemas as s
from mealmind_api.modules.recommendations.ml import admin
from mealmind_api.schemas.errors import error_responses

router = APIRouter(prefix="/admin/ml", tags=["admin: learned ranking"])
Version = Annotated[str, Path(min_length=3, max_length=64, pattern=r"^[a-z0-9][a-z0-9-]{2,63}$")]


@router.get(
    "/models",
    response_model=s.ModelListOut,
    responses=error_responses(401, 403),
    summary="Model versions, the active one, serving status and activation history",
)
def list_models(
    response: Response, db: DbDep, settings: SettingsDep, ctx: AdminAuth
) -> s.ModelListOut:
    response.headers["Cache-Control"] = "private, no-store"
    return admin.list_models(db, settings, ctx.user.institution_id)


@router.get(
    "/models/{version}",
    response_model=s.ModelDetailOut,
    responses=error_responses(401, 403, 404),
    summary="Full synthetic-data evaluation, features and configuration of one version",
)
def model_detail(
    version: Version, response: Response, db: DbDep, settings: SettingsDep, ctx: AdminAuth
) -> s.ModelDetailOut:
    response.headers["Cache-Control"] = "private, no-store"
    return admin.model_detail(settings, db, ctx.user.institution_id, version)


@router.post(
    "/activation",
    response_model=s.ModelListOut,
    responses=error_responses(401, 403, 404, 422),
    dependencies=[CsrfProtected],
    summary="Activate a verified model version for your institution (null = weighted only)",
)
def set_activation(
    body: s.ActivationInput, db: DbDep, settings: SettingsDep, ctx: AdminAuth
) -> s.ModelListOut:
    admin.activate(
        db,
        settings,
        institution_id=ctx.user.institution_id,
        version=body.model_version,
        reason=body.reason,
        actor_id=ctx.user.id,
    )
    db.commit()
    return admin.list_models(db, settings, ctx.user.institution_id)


@router.post(
    "/rollback",
    response_model=s.ModelListOut,
    responses=error_responses(401, 403, 409, 422),
    dependencies=[CsrfProtected],
    summary="Re-activate the previously active model version",
)
def rollback(
    body: s.RollbackInput, db: DbDep, settings: SettingsDep, ctx: AdminAuth
) -> s.ModelListOut:
    admin.rollback(
        db,
        settings,
        institution_id=ctx.user.institution_id,
        reason=body.reason,
        actor_id=ctx.user.id,
    )
    db.commit()
    return admin.list_models(db, settings, ctx.user.institution_id)
