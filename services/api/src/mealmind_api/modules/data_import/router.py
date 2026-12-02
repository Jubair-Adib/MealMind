"""/api/v1/admin/imports — CSV preview, transactional commit, batch history, templates."""

from __future__ import annotations

import re
import uuid
from typing import Annotated

from fastapi import APIRouter, Query, Response
from pydantic import Field

from mealmind_api.core.errors import NotFoundError
from mealmind_api.db.enums import ImportKind
from mealmind_api.modules.data_import import service
from mealmind_api.modules.data_import.models import ImportBatch
from mealmind_api.modules.data_import.spec import SPECS, template_csv
from mealmind_api.modules.identity.deps import AdminAuth, CsrfProtected, DbDep, SettingsDep
from mealmind_api.schemas.common import Page, StrictModel
from mealmind_api.schemas.errors import error_responses

router = APIRouter(prefix="/admin/imports", tags=["admin imports"])
ERRORS = error_responses(401, 403, 404, 422)


class ImportRequest(StrictModel):
    kind: ImportKind
    filename: Annotated[str, Field(min_length=1, max_length=255, pattern=r"^[\w .()-]+\.csv$")]
    # Hard schema cap; the configurable IMPORT_MAX_BYTES limit is enforced when parsing.
    content: Annotated[str, Field(min_length=1, max_length=10_000_000)]


def _csv_response(body: str, filename: str) -> Response:
    safe = re.sub(r"[^\w.-]", "_", filename)[:100] or "import.csv"
    return Response(
        content=body,
        media_type="text/csv; charset=utf-8",
        headers={
            "Content-Disposition": f'attachment; filename="{safe}"',
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "no-store",
        },
    )


@router.post(
    "/preview",
    response_model=service.ImportReport,
    dependencies=[CsrfProtected],
    responses=ERRORS,
    summary="Validate a CSV and show the planned changes (no writes)",
)
def preview(
    body: ImportRequest, db: DbDep, settings: SettingsDep, ctx: AdminAuth
) -> service.ImportReport:
    return service.preview_import(db, settings, ctx.user, body.kind, body.filename, body.content)


@router.post(
    "/commit",
    response_model=service.ImportReport,
    dependencies=[CsrfProtected],
    responses=ERRORS,
    summary="Import a CSV in one transaction (all rows or none); identical files are no-ops",
)
def commit(
    body: ImportRequest, db: DbDep, settings: SettingsDep, ctx: AdminAuth
) -> service.ImportReport:
    try:
        report = service.commit_import(
            db, settings, ctx.user, body.kind, body.filename, body.content
        )
        db.commit()
    except Exception:
        db.rollback()
        raise
    return report


@router.get(
    "",
    response_model=Page[service.ImportBatchOut],
    responses=ERRORS,
    summary="Committed import batches (newest first)",
)
def batches(
    db: DbDep,
    _ctx: AdminAuth,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> Page[service.ImportBatchOut]:
    items, total = service.list_batches(db, limit=limit, offset=offset)
    return Page[service.ImportBatchOut](items=items, total=total, limit=limit, offset=offset)


@router.get(
    "/templates/{kind}",
    responses=ERRORS,
    response_class=Response,
    summary="Download the CSV header template for a dataset kind",
)
def template(kind: ImportKind, _ctx: AdminAuth) -> Response:
    return _csv_response(template_csv(kind), SPECS[kind].template)


@router.get(
    "/{batch_id}/raw",
    responses=ERRORS,
    response_class=Response,
    summary="Download the original file of a committed batch (verbatim)",
)
def raw(batch_id: uuid.UUID, db: DbDep, _ctx: AdminAuth) -> Response:
    batch = db.get(ImportBatch, batch_id)
    if batch is None:
        raise NotFoundError("Import batch not found.")
    return _csv_response(batch.raw_content, batch.filename)
