"""Live crowd and waiting time (Feature 07) against real PostgreSQL."""

from __future__ import annotations

from collections.abc import Callable
from datetime import timedelta
from typing import Any

import pytest
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from mealmind_api.db.enums import UserRole
from mealmind_api.modules.audit.models import AuditLog
from mealmind_api.modules.crowd.models import CrowdReport

from .conftest import Api, UserFactory
from .test_canteen_demand import canteen
from .test_canteen_managers import BASE

pytestmark = pytest.mark.db


def age_reports(db: Session, place_id: str, minutes: int) -> None:
    db.execute(
        update(CrowdReport)
        .where(CrowdReport.place_id == place_id)
        .values(reported_at=CrowdReport.reported_at - timedelta(minutes=minutes))
    )
    db.commit()


def listed(api: Api, slug: str) -> tuple[str, dict[str, Any]] | None:
    body = api.get("/crowd").json()
    for key in ("live", "not_live"):
        for p in body[key]:
            if p["slug"] == slug:
                return key, p["status"]
    return None


def test_students_report_and_old_reports_are_not_live(
    new_api: Callable[[], Api], make_user: UserFactory, db: Session
) -> None:
    admin = new_api()
    admin.login(make_user(UserRole.ADMIN).email)
    place = canteen(admin, items=1)
    slug = place["slug"]
    url = f"/places/{slug}/crowd-reports"

    anon = new_api()
    first = anon.get(f"/places/{slug}/crowd").json()
    assert first["status"]["live"] is False and first["status"]["updated_at"] is None
    assert first["you"] is None
    assert anon.post(url, json={"level": "busy", "wait_band": "over_20"}).status_code in (401, 403)

    students = []
    for level, band in (("low", "under_5"), ("busy", "10_to_20"), ("moderate", "10_to_20")):
        s = new_api()
        s.login(make_user(verified=True).email)
        assert s.get(f"/places/{slug}/crowd").json()["you"]["can_report"] is True
        r = s.post(url, json={"level": level, "wait_band": band})
        assert r.status_code == 201, r.text
        students.append(s)

    st = r.json()["status"]
    assert (st["live"], st["level"], st["wait_band"], st["source"], st["reports"]) == (
        True,
        "moderate",
        "10_to_20",
        "student",
        3,
    )
    assert (st["wait_min_minutes"], st["wait_max_minutes"], st["confidence"]) == (10, 20, "medium")
    assert r.json()["you"]["can_report"] is False and r.json()["you"]["next_report_at"]

    # One report per student per place every 10 minutes.
    again = students[0].post(url, json={"level": "busy", "wait_band": "over_20"})
    assert again.status_code == 429 and "again in" in again.json()["error"]["message"]
    assert students[0].post(url, json={"level": "full", "wait_band": "x"}).status_code == 422

    assert listed(anon, slug) == ("live", st)

    # 31 minutes later nothing is live; the place moves to "not live" with the last time.
    age_reports(db, place["id"], 31)
    old = anon.get(f"/places/{slug}/crowd").json()["status"]
    assert (old["live"], old["level"], old["wait_band"]) == (False, None, None)
    assert old["age_minutes"] >= 31 and old["updated_at"]
    kind, _ = listed(anon, slug) or ("", {})
    assert kind == "not_live"
    assert students[0].post(url, json={"level": "low", "wait_band": "under_5"}).status_code == 201


def test_manager_update_decides_and_synthetic_accounts_cannot_report(
    new_api: Callable[[], Api], make_user: UserFactory, db: Session
) -> None:
    admin = new_api()
    admin.login(make_user(UserRole.ADMIN).email)
    place = canteen(admin, items=1)
    manager = make_user()
    assert (
        admin.post(f"{BASE}/{place['id']}/managers", json={"email": manager.email}).status_code
        == 200
    )
    url = f"/places/{place['slug']}/crowd-reports"

    student = new_api()
    student.login(make_user(verified=True).email)
    student.post(url, json={"level": "busy", "wait_band": "over_20"})

    staff = new_api()
    staff.login(manager.email)
    assert staff.get(f"/places/{place['slug']}/crowd").json()["you"]["source"] == "staff"
    r = staff.post(url, json={"level": "low", "wait_band": "under_5"})
    assert r.status_code == 201, r.text
    st = r.json()["status"]
    assert (st["level"], st["source"], st["confidence"]) == ("low", "staff", "high")
    # Staff can correct right away (no student cooldown), and it is audit-logged.
    assert staff.post(url, json={"level": "moderate", "wait_band": "5_to_10"}).status_code == 201
    assert (
        len(
            db.execute(
                select(AuditLog).where(
                    AuditLog.action == "crowd.staff_update", AuditLog.target_id == place["id"]
                )
            ).all()
        )
        == 2
    )

    fake = new_api()
    fake.login(make_user(synthetic=True).email)
    assert fake.get(f"/places/{place['slug']}/crowd").json()["you"]["can_report"] is False
    assert fake.post(url, json={"level": "low", "wait_band": "under_5"}).status_code == 403
    rows = db.execute(select(CrowdReport).where(CrowdReport.place_id == place["id"])).scalars()
    assert all(not r.is_synthetic for r in rows)


def test_unknown_place_is_404(api: Api) -> None:
    assert api.get("/places/no-such-place/crowd").status_code == 404


def test_unconfirmed_students_cannot_report_but_staff_can(
    new_api: Callable[[], Api], make_user: UserFactory
) -> None:
    admin = new_api()
    admin.login(make_user(UserRole.ADMIN).email)
    place = canteen(admin, items=1)
    url = f"/places/{place['slug']}/crowd-reports"
    student = new_api()
    student.login(make_user().email)  # email not confirmed
    you = student.get(f"/places/{place['slug']}/crowd").json()["you"]
    assert you["can_report"] is False and "Confirm your email" in you["reason"]
    assert student.post(url, json={"level": "busy", "wait_band": "over_20"}).status_code == 403
    # Admins (staff) report on their role, without the student email rule.
    staff = admin.post(url, json={"level": "low", "wait_band": "under_5"})
    assert staff.status_code == 201, staff.text
    assert staff.json()["status"]["source"] == "staff"
