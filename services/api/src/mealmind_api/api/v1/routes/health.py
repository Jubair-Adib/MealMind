"""Health endpoints for monitoring and readiness checks."""

from __future__ import annotations

import logging
from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Depends, Response, status

from mealmind_api import __version__
from mealmind_api.core.config import Settings, get_app_settings
from mealmind_api.db.session import DatabaseStatus, check_database
from mealmind_api.schemas.health import HealthChecks, HealthResponse, LivenessResponse

router = APIRouter(prefix="/health", tags=["health"])
logger = logging.getLogger(__name__)


def get_database_status() -> DatabaseStatus:
    return check_database()


@router.get(
    "",
    response_model=HealthResponse,
    summary="Readiness: API, database and PostGIS",
    responses={503: {"model": HealthResponse, "description": "A dependency is unavailable"}},
)
def health(
    response: Response,
    settings: Annotated[Settings, Depends(get_app_settings)],
    db_status: Annotated[DatabaseStatus, Depends(get_database_status)],
) -> HealthResponse:
    checks = HealthChecks(
        database="ok" if db_status.reachable else "unavailable",
        postgis="ok" if db_status.postgis_version else "unavailable",
    )
    healthy = checks.database == "ok" and checks.postgis == "ok"
    if not healthy:
        logger.warning("Health degraded: %s", checks.model_dump())
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    return HealthResponse(
        status="ok" if healthy else "degraded",
        service="mealmind-api",
        version=__version__,
        environment=settings.environment,
        timestamp=datetime.now(UTC),
        checks=checks,
    )


@router.get("/live", response_model=LivenessResponse, summary="Liveness: process is up")
def liveness() -> LivenessResponse:
    return LivenessResponse(status="ok")
