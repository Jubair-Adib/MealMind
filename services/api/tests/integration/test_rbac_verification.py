"""Role-based access control, profiles and the DU-student verification workflow."""

from __future__ import annotations

from collections.abc import Callable

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from mealmind_api.db.enums import UserRole
from mealmind_api.modules.audit.models import AuditLog
from mealmind_api.modules.identity.models import User
from mealmind_api.modules.organization.models import StudentProfile

from .conftest import Api, Reference, UserFactory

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
    assert client.get("/admin/verification-requests").status_code == queue
    assert client.get("/admin/users").status_code == users
    forbidden = client.get("/admin/users").json()
    if users == 403:
        assert forbidden["error"]["code"] == "forbidden"


def test_only_admins_decide_verification(
    as_role: Callable[..., Api], make_user: UserFactory, db: Session
) -> None:
    student = make_user(complete_profile=True)
    student_api = as_role(UserRole.STUDENT)
    student_api.login(student.email)
    request_id = student_api.post("/verification/du", json=EVIDENCE).json()["requests"][0]["id"]

    moderator = as_role(UserRole.MODERATOR)
    queue = moderator.get("/admin/verification-requests").json()
    assert any(item["id"] == request_id for item in queue["items"])
    denied = moderator.post(
        f"/admin/verification-requests/{request_id}/approve", json={"decision_note": "Looks fine"}
    )
    assert denied.status_code == 403

    admin = as_role(UserRole.ADMIN)
    approved = admin.post(
        f"/admin/verification-requests/{request_id}/approve",
        json={"decision_note": "DU ID card checked in person"},
    )
    assert approved.status_code == 200 and approved.json()["status"] == "approved"

    profile = db.get(StudentProfile, student.id)
    assert profile is not None
    db.refresh(profile)
    assert profile.du_verification_status.value == "verified"
    assert profile.du_verified_at is not None
    assert str(profile.du_verification_request_id) == request_id
    # DU verification does not mark the email as verified (separate concerns).
    user = db.get(User, student.id)
    assert user is not None and user.email_verified_at is None
    status = student_api.get("/verification/du").json()
    assert status["du_verification_status"] == "verified"
    assert student_api.post("/verification/du", json=EVIDENCE).status_code == 409

    actions = db.execute(select(AuditLog.action).where(AuditLog.target_id == request_id)).scalars()
    assert {"verification.submitted", "verification.approved"} <= set(actions)


def test_reject_then_resubmit(as_role: Callable[..., Api], make_user: UserFactory) -> None:
    student = make_user(complete_profile=True)
    student_api = as_role(UserRole.STUDENT)
    student_api.login(student.email)
    rid = student_api.post("/verification/du", json=EVIDENCE).json()["requests"][0]["id"]
    admin = as_role(UserRole.ADMIN)
    short = admin.post(f"/admin/verification-requests/{rid}/reject", json={"decision_note": "x"})
    assert short.status_code == 422  # a reason is mandatory
    r = admin.post(
        f"/admin/verification-requests/{rid}/reject", json={"decision_note": "Card not presented"}
    )
    assert r.status_code == 200
    assert student_api.get("/verification/du").json()["du_verification_status"] == "rejected"
    again = admin.post(
        f"/admin/verification-requests/{rid}/approve", json={"decision_note": "changed mind"}
    )
    assert again.status_code == 409
    assert student_api.post("/verification/du", json=EVIDENCE).status_code == 201


def test_submission_rules(as_role: Callable[..., Api], make_user: UserFactory) -> None:
    incomplete = as_role(UserRole.STUDENT)
    r = incomplete.post("/verification/du", json=EVIDENCE)
    assert r.status_code == 409 and r.json()["error"]["code"] == "profile_incomplete"

    student = make_user(complete_profile=True)
    api = as_role(UserRole.STUDENT)
    api.login(student.email)
    short = api.post(
        "/verification/du",
        json={"evidence_type": "student_id_card", "evidence_description": "short"},
    )
    assert short.status_code == 422
    first = api.post("/verification/du", json=EVIDENCE)
    assert first.status_code == 201
    assert first.json()["du_verification_status"] == "pending"
    dup = api.post("/verification/du", json=EVIDENCE)
    assert dup.status_code == 409 and dup.json()["error"]["code"] == "request_pending"
    rid = first.json()["requests"][0]["id"]
    withdrawn = api.post(f"/verification/du/{rid}/withdraw")
    assert withdrawn.status_code == 200
    assert withdrawn.json()["du_verification_status"] == "unverified"


def test_admin_cannot_verify_self_and_synthetic_accounts_cannot_be_verified(
    as_role: Callable[..., Api], make_user: UserFactory, db: Session
) -> None:
    admin_user = make_user(UserRole.ADMIN, complete_profile=True)
    admin = as_role(UserRole.ADMIN)
    admin.login(admin_user.email)
    rid = admin.post("/verification/du", json=EVIDENCE).json()["requests"][0]["id"]
    assert (
        admin.post(
            f"/admin/verification-requests/{rid}/approve", json={"decision_note": "self"}
        ).status_code
        == 403
    )

    synthetic = make_user(complete_profile=True, synthetic=True)
    syn_api = as_role(UserRole.STUDENT)
    syn_api.login(synthetic.email)
    blocked = syn_api.post("/verification/du", json=EVIDENCE)
    assert blocked.status_code == 409 and blocked.json()["error"]["code"] == "synthetic_account"


def test_other_users_requests_are_not_visible_or_withdrawable(
    as_role: Callable[..., Api], make_user: UserFactory
) -> None:
    owner = make_user(complete_profile=True)
    owner_api = as_role(UserRole.STUDENT)
    owner_api.login(owner.email)
    rid = owner_api.post("/verification/du", json=EVIDENCE).json()["requests"][0]["id"]
    intruder = as_role(UserRole.STUDENT)
    assert intruder.get("/verification/du").json()["requests"] == []
    assert intruder.post(f"/verification/du/{rid}/withdraw").status_code == 404
    assert intruder.get(f"/verification/du/{rid}/proof").status_code == 403


def test_id_proof_upload_authorization_and_withdraw_cleanup(
    as_role: Callable[..., Api], make_user: UserFactory
) -> None:
    import base64

    png_bytes = b"\x89PNG\r\n\x1a\n" + b"\x00" * 32
    student = make_user(complete_profile=True)
    api = as_role(UserRole.STUDENT)
    api.login(student.email)

    bad = api.post(
        "/verification/du",
        json={
            **EVIDENCE,
            "proof_data_base64": base64.b64encode(b"not-an-image").decode(),
            "proof_filename": "fake.png",
        },
    )
    assert bad.status_code == 422

    ok = api.post(
        "/verification/du",
        json={
            **EVIDENCE,
            "proof_data_base64": base64.b64encode(png_bytes).decode(),
            "proof_filename": "du-id.png",
        },
    )
    assert ok.status_code == 201, ok.text
    req = ok.json()["requests"][0]
    assert req["has_proof"] is True
    assert req["proof_original_name"] == "du-id.png"
    assert req["proof_content_type"] == "image/png"
    rid = req["id"]

    assert api.get(f"/verification/du/{rid}/proof").content == png_bytes
    admin_api = as_role(UserRole.ADMIN)
    assert admin_api.get(f"/verification/du/{rid}/proof").content == png_bytes

    intruder = as_role(UserRole.STUDENT)
    assert intruder.get(f"/verification/du/{rid}/proof").status_code == 403

    assert api.post(f"/verification/du/{rid}/withdraw").status_code == 200
    assert api.get(f"/verification/du/{rid}/proof").status_code == 404


# ---- Profiles ----------------------------------------------------------------------------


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
