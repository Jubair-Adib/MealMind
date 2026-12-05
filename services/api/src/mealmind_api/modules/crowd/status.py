"""Live crowd status from recent reports (Feature 07). Pure, tested in tests/test_crowd_status.py.

* **Live window.** Only reports from the last ``LIVE_MINUTES`` count. Older reports are never
  shown as the current status; the page may say when the last report was, labelled "not live".
* **Staff first.** A live report from the place's canteen staff (its manager or a MealMind admin)
  decides the status on its own: staff see the queue.
* **Otherwise students.** Each student's latest live report counts once. The level and the
  waiting time are the median of those reports, ties going to the busier/longer side (a cautious
  estimate). Confidence follows the number of students: 1 = low, 2-3 = medium, 4+ = high.
"""

from __future__ import annotations

import statistics
import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Literal

from mealmind_api.db.enums import CrowdLevel, CrowdSource, WaitBand

LIVE_MINUTES = 30
STUDENT_REPORT_INTERVAL_MINUTES = 10  # one report per student and place in this time

LEVELS = list(CrowdLevel)
BANDS = list(WaitBand)
BAND_MINUTES: dict[WaitBand, tuple[int, int | None]] = {
    WaitBand.UNDER_5: (0, 5),
    WaitBand.FROM_5_TO_10: (5, 10),
    WaitBand.FROM_10_TO_20: (10, 20),
    WaitBand.OVER_20: (20, None),
}


@dataclass(frozen=True)
class Report:
    user_id: uuid.UUID
    source: CrowdSource
    level: CrowdLevel
    wait_band: WaitBand
    reported_at: datetime


@dataclass(frozen=True)
class Status:
    live: bool
    level: CrowdLevel | None
    wait_band: WaitBand | None
    source: CrowdSource | None
    reports: int
    confidence: Literal["high", "medium", "low"] | None
    updated_at: datetime | None  # newest report used (live) or the newest report at all
    age_minutes: int | None


def _median_high(values: list[int]) -> int:
    return int(statistics.median_high(values))


def live_status(reports: list[Report], now: datetime) -> Status:
    if not reports:
        return Status(False, None, None, None, 0, None, None, None)
    since = now - timedelta(minutes=LIVE_MINUTES)
    fresh = [r for r in reports if since <= r.reported_at <= now]
    newest_any = max(r.reported_at for r in reports)
    if not fresh:
        age = int((now - newest_any).total_seconds() // 60)
        return Status(False, None, None, None, 0, None, newest_any, age)

    staff = [r for r in fresh if r.source == CrowdSource.STAFF]
    if staff:
        latest = max(staff, key=lambda r: r.reported_at)
        return Status(
            True,
            latest.level,
            latest.wait_band,
            CrowdSource.STAFF,
            1,
            "high",
            latest.reported_at,
            int((now - latest.reported_at).total_seconds() // 60),
        )

    per_student: dict[uuid.UUID, Report] = {}
    for r in sorted(fresh, key=lambda r: r.reported_at):
        per_student[r.user_id] = r  # keep each student's latest
    used = list(per_student.values())
    n = len(used)
    level = LEVELS[_median_high([LEVELS.index(r.level) for r in used])]
    band = BANDS[_median_high([BANDS.index(r.wait_band) for r in used])]
    newest = max(r.reported_at for r in used)
    return Status(
        True,
        level,
        band,
        CrowdSource.STUDENT,
        n,
        "low" if n == 1 else "medium" if n <= 3 else "high",
        newest,
        int((now - newest).total_seconds() // 60),
    )
