"""Live crowd status rules (pure)."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta

from mealmind_api.db.enums import CrowdLevel, CrowdSource, WaitBand
from mealmind_api.modules.crowd.status import LIVE_MINUTES, Report, live_status

NOW = datetime(2026, 12, 5, 7, 0, tzinfo=UTC)
L, M, B = CrowdLevel.LOW, CrowdLevel.MODERATE, CrowdLevel.BUSY
W5, W10, W20, W99 = list(WaitBand)


def rep(
    minutes_ago: int,
    level: CrowdLevel,
    band: WaitBand,
    source: CrowdSource = CrowdSource.STUDENT,
    user: uuid.UUID | None = None,
) -> Report:
    return Report(user or uuid.uuid4(), source, level, band, NOW - timedelta(minutes=minutes_ago))


def test_no_reports_and_old_reports_are_not_live() -> None:
    assert live_status([], NOW).live is False
    old = live_status([rep(LIVE_MINUTES + 1, B, W99), rep(120, L, W5)], NOW)
    assert (old.live, old.level, old.wait_band) == (False, None, None)
    assert old.age_minutes == LIVE_MINUTES + 1  # "last report 31 min ago, not live"


def test_staff_report_decides_alone() -> None:
    s = live_status(
        [
            rep(2, B, W99),
            rep(3, B, W99),
            rep(20, L, W5, CrowdSource.STAFF),
            rep(25, M, W10, CrowdSource.STAFF),
        ],
        NOW,
    )
    assert (s.live, s.source, s.level, s.wait_band, s.confidence) == (
        True,
        CrowdSource.STAFF,
        L,
        W5,
        "high",
    )
    assert s.age_minutes == 20


def test_students_median_with_cautious_ties_and_one_vote_each() -> None:
    a = uuid.uuid4()
    s = live_status(
        [
            rep(25, B, W99, user=a),  # replaced by a's newer report
            rep(5, L, W5, user=a),
            rep(8, M, W10),
            rep(10, B, W20),
            rep(12, M, W20),
        ],
        NOW,
    )
    assert s.source == CrowdSource.STUDENT and s.reports == 4 and s.confidence == "high"
    # levels L, M, B, M -> median_high M; bands W5, W10, W20, W20 -> W20.
    assert (s.level, s.wait_band) == (M, W20)
    assert s.age_minutes == 5

    two = live_status([rep(1, L, W5), rep(2, B, W20)], NOW)
    assert (two.level, two.wait_band, two.confidence) == (B, W20, "medium")
    one = live_status([rep(1, L, W5)], NOW)
    assert one.confidence == "low"


def test_list_cutoff_is_midnight_in_dhaka() -> None:
    from mealmind_api.modules.crowd.service import _start_of_dhaka_day

    # 08:00 in Dhaka (02:00 UTC): "earlier today" starts at 00:00 Dhaka = 18:00 UTC the day before.
    now = datetime(2026, 12, 9, 2, 0, tzinfo=UTC)
    assert _start_of_dhaka_day(now) == datetime(2026, 12, 8, 18, 0, tzinfo=UTC)
    # 23:30 in Dhaka (17:30 UTC) is still the same Dhaka day.
    late = datetime(2026, 12, 9, 17, 30, tzinfo=UTC)
    assert _start_of_dhaka_day(late) == datetime(2026, 12, 8, 18, 0, tzinfo=UTC)
