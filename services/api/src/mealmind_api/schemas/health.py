from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel

ComponentStatus = Literal["ok", "unavailable"]


class HealthChecks(BaseModel):
    database: ComponentStatus
    postgis: ComponentStatus


class HealthResponse(BaseModel):
    status: Literal["ok", "degraded"]
    service: str
    version: str
    environment: str
    timestamp: datetime
    checks: HealthChecks


class LivenessResponse(BaseModel):
    status: Literal["ok"]
