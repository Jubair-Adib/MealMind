"""Role-based access control, profiles and student verification by institutional email."""

from __future__ import annotations

import json
import re
import uuid
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from mealmind_api.db.enums import UserRole
from mealmind_api.modules.audit.models import AuditLog
from mealmind_api.modules.identity import student_email
from mealmind_api.modules.identity.models import EmailVerificationToken, User
from mealmind_api.modules.identity.security import hash_token
from mealmind_api.modules.organization.models import StudentProfile

from .conftest import PASSWORD, Api, Reference, UserFactory

pytestmark = pytest.mark.db

EVIDENCE = {
    "evidence_type": "student_id_card",
    "evidence_description": "I will show my DU ID card at the help desk.",
}


@pytest.fixture
def as_role(new_api: Callable[[], Api], make_user: UserFactory) -> Callable[..., Api]:
    def factory(role: UserRole, **kwargs: object) -> Api:
        client = new_api()
        client.login(make_user(role, **kwargs).email)
        return client

    return factory


# ---- RBAC --------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("role", "queue", "users"),
    [
        (None, 401, 401),
        (UserRole.STUDENT, 403, 403),
        (UserRole.MODERATOR, 200, 403),
        (UserRole.ADMIN, 200, 200),
    ],
)
def test_role_matrix(
    role: UserRole | None,
    queue: int,
    users: int,
    new_api: Callable[[], Api],
    as_role: Callable[..., Api],
) -> None:
    client = new_api() if role is None else as_role(role)
    assert client.get("/moderation/reviews").status_code == queue
    assert client.get("/admin/users").status_code == users
    forbidden = client.get("/admin/users").json()
    if users == 403:
        assert forbidden["error"]["code"] == "forbidden"


# ---- Student verification by institutional email (ADR 0023) ---------------------------------


def _register(api: Api, email: str) -> None:
    r = api.post(
        "/auth/register",
        json={"email": email, "password": PASSWORD, "display_name": "Email Student"},
    )
    assert r.status_code == 201, r.text


def _latest_token(mail_dir: Path) -> str:
    message = json.loads(sorted(mail_dir.glob("*.json"))[-1].read_text())
    match = re.search(r"token=([A-Za-z0-9_\-]+)", message["body"])
    assert match
    return match.group(1)


def _profile(api: Api) -> dict[str, Any]:
    profile: dict[str, Any] = api.get("/auth/me").json()["profile"]
    return profile


def test_document_verification_endpoints_are_gone(as_role: Callable[..., Api]) -> None:
    student = as_role(UserRole.STUDENT)
    admin = as_role(UserRole.ADMIN)
    assert student.get("/verification/du").status_code == 404
    assert student.post("/verification/du", json=EVIDENCE).status_code == 404
    assert admin.get("/admin/verification-requests").status_code == 404


def test_accepted_domain_confirmation_verifies_without_any_document(
    api: Api, mail_dir: Path, db: Session
) -> None:
    _register(api, "Rahim.Student@CSE.du.ac.bd")
    before = _profile(api)
    assert before["du_verification_status"] == "unverified"
    assert before["student_email_domain_accepted"] is True
    message = json.loads(sorted(mail_dir.glob("*.json"))[-1].read_text())
    assert "No ID card or document is needed" in message["body"]

    token = _latest_token(mail_dir)
    confirmed = api.post("/auth/email-verification/confirm", json={"token": token})
    assert confirmed.status_code == 200, confirmed.text
    after = _profile(api)
    assert after["du_verification_status"] == "verified" and after["du_verified_at"]
    user = db.execute(select(User).where(User.email == "rahim.student@cse.du.ac.bd")).scalar_one()
    profile = db.get(StudentProfile, user.id)
    assert profile is not None and profile.du_verified_email == "rahim.student@cse.du.ac.bd"
    actions = db.execute(select(AuditLog.action).where(AuditLog.actor_user_id == user.id)).scalars()
    assert "verification.student_email_verified" in set(actions)
    # The same token cannot be used twice, and resending is not needed any more.
    again = api.post("/auth/email-verification/confirm", json={"token": _latest_token(mail_dir)})
    assert again.status_code == 400
    assert api.post("/auth/email-verification/request").json()["status"] == "already_verified"


@pytest.mark.parametrize(
    "email",
    ["someone@gmail.com", "fake@evildu.ac.bd", "trick@du.ac.bd.example.com", "x@du.ac.bdx"],
)
def test_other_domains_can_register_but_never_become_verified(
    api: Api, mail_dir: Path, email: str
) -> None:
    _register(api, email)
    assert _profile(api)["student_email_domain_accepted"] is False
    assert (
        api.post(
            "/auth/email-verification/confirm", json={"token": _latest_token(mail_dir)}
        ).status_code
        == 200
    )
    profile = _profile(api)
    assert profile["du_verification_status"] == "unverified" and profile["du_verified_at"] is None


def test_wrong_or_expired_token_leaves_the_student_unverified(
    api: Api, mail_dir: Path, db: Session
) -> None:
    _register(api, "late.student@du.ac.bd")
    assert api.post("/auth/email-verification/confirm", json={"token": "x" * 43}).status_code == 400
    token = _latest_token(mail_dir)
    record = db.execute(
        select(EmailVerificationToken).where(EmailVerificationToken.token_hash == hash_token(token))
    ).scalar_one()
    record.created_at = datetime.now(UTC) - timedelta(days=3)
    record.expires_at = datetime.now(UTC) - timedelta(seconds=1)
    db.commit()
    assert api.post("/auth/email-verification/confirm", json={"token": token}).status_code == 400
    assert _profile(api)["du_verification_status"] == "unverified"


def test_duplicate_registration_and_resend_limit(
    api: Api, new_api: Callable[[], Api], mail_dir: Path
) -> None:
    _register(api, "twice@du.ac.bd")
    other = new_api()
    dup = other.post(
        "/auth/register",
        json={"email": "TWICE@du.ac.bd", "password": PASSWORD, "display_name": "Copy Cat"},
    )
    assert dup.status_code == 409 and dup.json()["error"]["code"] == "email_taken"
    statuses = [api.post("/auth/email-verification/request").status_code for _ in range(6)]
    assert statuses[0] == 202 and 429 in statuses  # 5 requests per user and window


def test_changed_email_withdraws_the_status(api: Api, mail_dir: Path, db: Session) -> None:
    _register(api, "mover@du.ac.bd")
    api.post("/auth/email-verification/confirm", json={"token": _latest_token(mail_dir)})
    user = db.execute(select(User).where(User.email == "mover@du.ac.bd")).scalar_one()
    assert _profile(api)["du_verification_status"] == "verified"
    # Any future email change: the status was granted for the old address only.
    user.email = "mover@gmail.com"
    db.commit()
    assert _profile(api)["du_verification_status"] == "unverified"  # bound to the address
    assert student_email.refresh_student_status(db, user) is False
    db.commit()
    profile = db.get(StudentProfile, user.id)
    assert profile is not None and profile.du_verified_email is None


def test_synthetic_accounts_are_never_verified(db: Session, make_user: UserFactory) -> None:
    user = make_user(synthetic=True, email=f"bot-{uuid.uuid4().hex[:6]}@du.ac.bd")
    user.email_verified_at = datetime.now(UTC)
    assert student_email.refresh_student_status(db, user) is False


def test_nobody_can_set_the_status_directly(
    as_role: Callable[..., Api], make_user: UserFactory
) -> None:
    student = as_role(UserRole.STUDENT)
    target = make_user()
    admin = as_role(UserRole.ADMIN)
    bad = admin.patch(
        f"/admin/users/{target.id}",
        json={"du_verification_status": "verified", "reason": "trying"},
    )
    assert bad.status_code == 422
    sneaky = student.put(
        "/profile", json={"display_name": "Sneaky", "du_verification_status": "verified"}
    )
    assert sneaky.status_code == 422
    assert _profile(student)["du_verification_status"] == "unverified"


def test_profile_update(as_role: Callable[..., Api], reference: Reference) -> None:
    api = as_role(UserRole.STUDENT)
    payload = {
        "display_name": "Nadia",
        "academic_unit_id": reference.unit.id,
        "residential_hall_id": reference.hall.id,
        "residency": "resident",
        "admission_session": "2023-24",
    }
    r = api.put("/profile", json=payload)
    assert r.status_code == 200, r.text
    assert r.json()["is_complete"] is True
    assert r.json()["academic_unit"]["id"] == reference.unit.id

    # Students cannot set their own verification status (unknown fields are rejected).
    sneaky = api.put("/profile", json={**payload, "du_verification_status": "verified"})
    assert sneaky.status_code == 422
    bad_session = api.put("/profile", json={**payload, "admission_session": "22-23"})
    assert bad_session.status_code == 422
    no_hall = api.put("/profile", json={**payload, "residential_hall_id": None})
    assert no_hall.status_code == 400 and no_hall.json()["error"]["code"] == "hall_required"
    missing_unit = api.put("/profile", json={**payload, "academic_unit_id": 999999})
    assert missing_unit.status_code == 404


def test_reference_lists_flag_synthetic_rows(api: Api, reference: Reference) -> None:
    units = api.get("/reference/academic-units").json()
    row = next(u for u in units if u["id"] == reference.unit.id)
    assert row["is_synthetic"] is True and row["data_source"] == "synthetic_seed"
    assert any(h["id"] == reference.hall.id for h in api.get("/reference/residential-halls").json())


# ---- Admin user management ---------------------------------------------------------------


def test_role_change_revokes_sessions_and_self_change_is_blocked(
    new_api: Callable[[], Api], make_user: UserFactory
) -> None:
    admin_user = make_user(UserRole.ADMIN)
    admin = new_api()
    admin.login(admin_user.email)
    target = make_user()
    target_api = new_api()
    target_api.login(target.email)
    r = admin.patch(f"/admin/users/{target.id}", json={"role": "moderator", "reason": "promoted"})
    assert r.status_code == 200 and r.json()["role"] == "moderator"
    assert target_api.get("/auth/me").status_code == 401  # must sign in again
    me = admin.patch(f"/admin/users/{admin_user.id}", json={"role": "student", "reason": "oops"})
    assert me.status_code == 409
    listed = admin.get("/admin/users", params={"q": target.email[:8], "limit": 5}).json()
    assert listed["limit"] == 5 and any(u["id"] == str(target.id) for u in listed["items"])
