"""Crowd monitor API shapes (Feature 07)."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict

from mealmind_api.db.enums import CrowdLevel, CrowdSource, WaitBand


class CrowdReportIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    level: CrowdLevel
    wait_band: WaitBand


class CrowdStatusOut(BaseModel):
    live: bool
    level: CrowdLevel | None
    wait_band: WaitBand | None
    wait_min_minutes: int | None
    wait_max_minutes: int | None  # None = open-ended ("over 20 min")
    source: CrowdSource | None
    reports: int
    confidence: Literal["high", "medium", "low"] | None
    updated_at: datetime | None
    age_minutes: int | None
    live_minutes: int


class CrowdPlaceOut(BaseModel):
    id: uuid.UUID
    slug: str
    name: str
    category_name: str
    area_name: str | None
    synthetic_dataset: str | None
    status: CrowdStatusOut


class CrowdListOut(BaseModel):
    live: list[CrowdPlaceOut]  # quietest first
    not_live: list[CrowdPlaceOut]  # reported today, but nothing in the live window
    live_minutes: int
    generated_at: datetime


class YouOut(BaseModel):
    can_report: bool
    reason: str | None
    source: CrowdSource | None  # how the report would be counted
    next_report_at: datetime | None


class PlaceCrowdOut(BaseModel):
    status: CrowdStatusOut
    you: YouOut | None  # None when signed out
