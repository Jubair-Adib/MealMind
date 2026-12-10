"""Authentication, sessions, CSRF and rate limiting against real PostgreSQL."""

from __future__ import annotations

import json
import re
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from pathlib import Path

import httpx2 as httpx
import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from mealmind_api.core.config import Settings
from mealmind_api.db.enums import AccountStatus, UserRole
from mealmind_api.modules.identity.models import User, UserSession
from mealmind_api.modules.identity.security import hash_token

from .conftest import PASSWORD, Api, UserFactory

pytestmark = pytest.mark.db


def _register(api: Api, email: str, password: str = PASSWORD, name: str = "Test Student"):  # type: ignore[no-untyped-def]
    return api.post(
        "/auth/register", json={"email": email, "password": password, "display_name": name}
    )


def _set_cookie_headers(response: httpx.Response) -> list[str]:
    return list(response.headers.get_list("set-cookie"))


# ---- Registration ------------------------------------------------------------------------


def test_register_signs_in_with_hardened_cookies(api: Api, db: Session) -> None:
    response = _register(api, "New.Student@Example.com")
    assert response.status_code == 201, response.text
    body = response.json()
    assert body["user"]["email"] == "new.student@example.com"
    assert body["user"]["role"] == "student"
    assert body["user"]["email_verified_at"] is None
    assert body["profile"]["du_verification_status"] == "unverified"
    assert body["profile"]["is_complete"] is False

    cookies = _set_cookie_headers(response)
    session_cookie = next(c for c in cookies if c.startswith("mm_session="))
    csrf_cookie = next(c for c in cookies if c.startswith("mm_csrf="))
    assert "HttpOnly" in session_cookie and "SameSite=lax" in session_cookie
    assert "Path=/" in session_cookie and "Max-Age=" in session_cookie
    assert "HttpOnly" not in csrf_cookie and "SameSite=strict" in csrf_cookie
    assert api.get("/auth/me").status_code == 200

    # Only a hash of the session token is stored.
    token = api.session_token
    assert token is not None
    stored = db.execute(select(UserSession.token_hash)).scalars().all()
    assert hash_token(token) in stored
    assert all(token.encode() != h for h in stored)


def test_duplicate_registration_is_rejected_case_insensitively(
    api: Api, new_api: Callable[[], Api]
) -> None:
    assert _register(api, "dup@example.com").status_code == 201
    other = new_api()
    response = _register(other, "DUP@Example.COM")
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "email_taken"


@pytest.mark.parametrize(
    ("payload", "field"),
    [
        ({"email": "not-an-email", "password": PASSWORD, "display_name": "Ok Name"}, "email"),
        ({"email": "a@example.com", "password": "short", "display_name": "Ok Name"}, "password"),
        ({"email": "a@example.com", "password": PASSWORD, "display_name": "x"}, "display_name"),
    ],
)
def test_registration_validation(api: Api, payload: dict[str, str], field: str) -> None:
    response = api.post("/auth/register", json=payload)
    assert response.status_code == 422
    error = response.json()["error"]
    assert error["code"] == "validation_error"
    assert any(field in d["loc"] for d in error["details"])
    assert payload["password"] not in response.text or len(payload["password"]) < 6


def test_registration_rejects_unknown_fields(api: Api) -> None:
    response = api.post(
        "/auth/register",
        json={
            "email": "x@example.com",
            "password": PASSWORD,
            "display_name": "X Y",
            "role": "admin",
        },
    )
    assert response.status_code == 422


# ---- Login / logout ----------------------------------------------------------------------


def test_login_and_invalid_credentials(api: Api, make_user: UserFactory) -> None:
    user = make_user()
    bad = api.post("/auth/login", json={"email": user.email, "password": "wrong-password-1"})
    unknown = api.post("/auth/login", json={"email": "nobody@example.com", "password": PASSWORD})
    for response in (bad, unknown):
        assert response.status_code == 401
        assert response.json()["error"] == {
            "code": "invalid_credentials",
            "message": "Invalid email or password.",
            "request_id": response.json()["error"]["request_id"],
        }
    ok = api.post("/auth/login", json={"email": user.email.upper(), "password": PASSWORD})
    assert ok.status_code == 200
    assert ok.json()["user"]["id"] == str(user.id)


def test_logout_revokes_session_server_side(
    api: Api, new_api: Callable[[], Api], make_user: UserFactory
) -> None:
    user = make_user()
    api.login(user.email)
    stolen_token = api.session_token
    assert api.post("/auth/logout").status_code == 204
    assert api.get("/auth/me").status_code == 401
    # Replaying the old cookie from another client fails: the session is revoked in the DB.
    attacker = new_api()
    attacker.set_cookie("mm_session", stolen_token or "")
    assert attacker.get("/auth/me").status_code == 401


def test_login_rotates_existing_session(api: Api, make_user: UserFactory, db: Session) -> None:
    user = make_user()
    api.login(user.email)
    first = api.session_token
    api.login(user.email)
    second = api.session_token
    assert first and second and first != second
    old = db.execute(
        select(UserSession).where(UserSession.token_hash == hash_token(first))
    ).scalar_one()
    assert old.revoked_reason == "rotated"
    new = db.execute(
        select(UserSession).where(UserSession.token_hash == hash_token(second))
    ).scalar_one()
    assert new.rotated_from_id == old.id


@pytest.mark.parametrize("field", ["expires_at", "idle_expires_at"])
def test_expired_sessions_are_rejected(
    api: Api, make_user: UserFactory, db: Session, field: str
) -> None:
    user = make_user()
    api.login(user.email)
    session = db.execute(
        select(UserSession).where(UserSession.token_hash == hash_token(api.session_token or ""))
    ).scalar_one()
    past = datetime.now(UTC) - timedelta(seconds=1)
    session.idle_expires_at = past
    if field == "expires_at":
        session.expires_at = past
    session.created_at = past - timedelta(hours=1)
    db.commit()
    assert api.get("/auth/me").status_code == 401


def test_idle_timeout_is_extended_on_activity(
    api: Api, make_user: UserFactory, db: Session
) -> None:
    user = make_user()
    api.login(user.email)
    session = db.execute(
        select(UserSession).where(UserSession.token_hash == hash_token(api.session_token or ""))
    ).scalar_one()
    session.idle_expires_at = datetime.now(UTC) + timedelta(minutes=1)
    db.commit()
    assert api.get("/auth/me").status_code == 200
    db.refresh(session)
    assert session.idle_expires_at > datetime.now(UTC) + timedelta(hours=1)
    assert session.idle_expires_at <= session.expires_at


def test_logout_all_and_single_session_revocation(
    new_api: Callable[[], Api], make_user: UserFactory
) -> None:
    user = make_user()
    laptop, phone, tablet = new_api(), new_api(), new_api()
    for device in (laptop, phone, tablet):
        device.login(user.email)
    sessions = laptop.get("/auth/sessions").json()
    assert len(sessions) == 3 and sum(s["current"] for s in sessions) == 1
    phone_id = next(s["id"] for s in phone.get("/auth/sessions").json() if s["current"])
    assert laptop.delete(f"/auth/sessions/{phone_id}").status_code == 204
    assert phone.get("/auth/me").status_code == 401
    assert laptop.post("/auth/logout-all").status_code == 204
    assert laptop.get("/auth/me").status_code == 401
    assert tablet.get("/auth/me").status_code == 401


def test_cannot_revoke_another_users_session(
    new_api: Callable[[], Api], make_user: UserFactory
) -> None:
    alice, bob = new_api(), new_api()
    alice.login(make_user().email)
    bob.login(make_user().email)
    bob_session = bob.get("/auth/sessions").json()[0]["id"]
    assert alice.delete(f"/auth/sessions/{bob_session}").status_code == 404
    assert bob.get("/auth/me").status_code == 200


def test_suspended_account_is_logged_out_and_cannot_login(
    new_api: Callable[[], Api], make_user: UserFactory
) -> None:
    admin_api, student_api = new_api(), new_api()
    admin_api.login(make_user(UserRole.ADMIN).email)
    student = make_user()
    student_api.login(student.email)
    r = admin_api.patch(
        f"/admin/users/{student.id}", json={"status": "suspended", "reason": "spam reports"}
    )
    assert r.status_code == 200 and r.json()["status"] == "suspended"
    assert student_api.get("/auth/me").status_code == 401
    login = student_api.post("/auth/login", json={"email": student.email, "password": PASSWORD})
    assert login.status_code == 401 and login.json()["error"]["code"] == "account_inactive"


# ---- Password change ---------------------------------------------------------------------


def test_password_change_rotates_and_revokes_other_sessions(
    new_api: Callable[[], Api], make_user: UserFactory
) -> None:
    user = make_user()
    main, other = new_api(), new_api()
    main.login(user.email)
    other.login(user.email)
    old_token = main.session_token

    wrong = main.post(
        "/auth/password",
        json={"current_password": "nope-nope-nope", "new_password": "brand-new-password"},
    )
    assert wrong.status_code == 401
    weak = main.post("/auth/password", json={"current_password": PASSWORD, "new_password": "short"})
    assert weak.status_code == 422

    ok = main.post(
        "/auth/password", json={"current_password": PASSWORD, "new_password": "brand-new-password"}
    )
    assert ok.status_code == 200
    assert main.session_token != old_token
    assert main.get("/auth/me").status_code == 200
    assert other.get("/auth/me").status_code == 401
    fresh = new_api()
    assert (
        fresh.post("/auth/login", json={"email": user.email, "password": PASSWORD}).status_code
        == 401
    )
    fresh.login(user.email, "brand-new-password")


# ---- CSRF --------------------------------------------------------------------------------


def test_csrf_required_for_state_changing_requests(api: Api, make_user: UserFactory) -> None:
    user = make_user()
    body = {"email": user.email, "password": PASSWORD}
    missing = api.post("/auth/login", json=body, csrf=False)
    assert missing.status_code == 403 and missing.json()["error"]["code"] == "csrf_failed"

    token = api.ensure_csrf()
    mismatched = api.post("/auth/login", json=body, headers={"X-CSRF-Token": token + "x"})
    assert mismatched.status_code == 403

    # Attacker-chosen token planted in both cookie and header: signature check fails.
    api.set_cookie("mm_csrf", "attacker.token")
    forged = api.post("/auth/login", json=body, headers={"X-CSRF-Token": "attacker.token"})
    assert forged.status_code == 403


@pytest.mark.parametrize(
    "headers",
    [{"Sec-Fetch-Site": "cross-site"}, {"Origin": "https://evil.example"}],
)
def test_cross_site_requests_rejected(
    api: Api, make_user: UserFactory, headers: dict[str, str]
) -> None:
    user = make_user()
    token = api.ensure_csrf()
    response = api.post(
        "/auth/login",
        json={"email": user.email, "password": PASSWORD},
        headers={"X-CSRF-Token": token, **headers},
    )
    assert response.status_code == 403 and response.json()["error"]["code"] == "csrf_failed"


def test_allowed_origin_is_accepted(api: Api, make_user: UserFactory) -> None:
    user = make_user()
    token = api.ensure_csrf()
    response = api.post(
        "/auth/login",
        json={"email": user.email, "password": PASSWORD},
        headers={
            "X-CSRF-Token": token,
            "Origin": "http://127.0.0.1:3000",
            "Sec-Fetch-Site": "same-origin",
        },
    )
    assert response.status_code == 200


def test_csrf_token_is_bound_to_the_session(api: Api, make_user: UserFactory) -> None:
    user = make_user()
    anonymous_token = api.ensure_csrf()
    api.login(user.email)
    assert api.csrf != anonymous_token
    # A pre-login (or another session's) token is not accepted once signed in.
    api.set_cookie("mm_csrf", anonymous_token)
    stale = api.post("/auth/logout", headers={"X-CSRF-Token": anonymous_token})
    assert stale.status_code == 403
    # Re-issuing rotates the session-bound token.
    for cookie in list(api.client.cookies.jar):
        if cookie.name == "mm_csrf":
            api.client.cookies.delete("mm_csrf", domain=cookie.domain)
    api.get("/auth/csrf")
    assert api.post("/auth/logout").status_code == 204


def test_safe_methods_do_not_need_csrf(api: Api, make_user: UserFactory) -> None:
    api.login(make_user().email)
    assert api.get("/auth/me", csrf=False).status_code == 200


# ---- Rate limiting -----------------------------------------------------------------------


def test_login_rate_limit_per_account(
    api: Api, make_user: UserFactory, auth_settings: Settings
) -> None:
    user = make_user()
    limit = auth_settings.login_attempts_per_account
    for _ in range(limit):
        r = api.post("/auth/login", json={"email": user.email, "password": "wrong-password-x"})
        assert r.status_code == 401
    blocked = api.post("/auth/login", json={"email": user.email, "password": PASSWORD})
    assert blocked.status_code == 429
    assert blocked.json()["error"]["code"] == "rate_limited"
    assert int(blocked.headers["Retry-After"]) >= 1


def test_registration_rate_limit_per_ip(
    new_api: Callable[[], Api], auth_settings: Settings
) -> None:
    statuses = []
    for i in range(auth_settings.registrations_per_ip + 1):
        client = new_api()
        r = client.post(
            "/auth/register",
            json={
                "email": f"burst{i}@example.com",
                "password": PASSWORD,
                "display_name": "Burst User",
            },
        )
        statuses.append(r.status_code)
    assert statuses[-1] == 429
    assert set(statuses[:-1]) == {201}


# ---- Email (account) verification --------------------------------------------------------


def _latest_token(mail_dir: Path) -> str:
    message = json.loads(sorted(mail_dir.glob("*.json"))[-1].read_text())
    match = re.search(r"token=([A-Za-z0-9_\-]+)", message["body"])
    assert match
    return match.group(1)


def test_email_verification_flow(api: Api, mail_dir: Path, db: Session) -> None:
    assert _register(api, "verify-me@example.com").status_code == 201
    token = _latest_token(mail_dir)
    message_files = list(mail_dir.glob("*.json"))
    assert oct(message_files[0].stat().st_mode & 0o777) == "0o600"

    confirmed = api.post("/auth/email-verification/confirm", json={"token": token})
    assert confirmed.status_code == 200 and confirmed.json()["email_verified_at"]
    # A confirmed address outside the accepted student domains never verifies a student.
    assert api.get("/auth/me").json()["profile"]["du_verification_status"] == "unverified"
    again = api.post("/auth/email-verification/confirm", json={"token": token})
    assert again.status_code == 400 and again.json()["error"]["code"] == "invalid_token"
    assert api.post("/auth/email-verification/request").json()["status"] == "already_verified"


def test_expired_or_unknown_email_tokens_rejected(api: Api, mail_dir: Path, db: Session) -> None:
    assert _register(api, "late@example.com").status_code == 201
    token = _latest_token(mail_dir)
    from mealmind_api.modules.identity.models import EmailVerificationToken

    record = db.execute(
        select(EmailVerificationToken).where(EmailVerificationToken.token_hash == hash_token(token))
    ).scalar_one()
    record.created_at = datetime.now(UTC) - timedelta(days=3)
    record.expires_at = datetime.now(UTC) - timedelta(seconds=1)
    db.commit()
    for t in (token, "x" * 43):
        r = api.post("/auth/email-verification/confirm", json={"token": t})
        assert r.status_code == 400
    user = db.execute(select(User).where(User.email == "late@example.com")).scalar_one()
    assert user.email_verified_at is None and user.status == AccountStatus.ACTIVE


def test_resend_reports_where_the_link_went(api: Api, mail_dir: Path) -> None:
    assert _register(api, "resend-me@example.com").status_code == 201
    resent = api.post("/auth/email-verification/request")
    assert resent.status_code == 202
    assert resent.json() == {"status": "sent", "delivery": "dev_outbox"}


def test_mail_server_failure_never_blocks_registration_but_resend_reports_it(
    api: Api, monkeypatch: pytest.MonkeyPatch
) -> None:
    from mealmind_api.modules.identity import email as mail
    from mealmind_api.modules.identity import service as identity_service

    def broken(message: mail.EmailMessage, settings: object) -> None:
        raise mail.EmailDeliveryError("The email could not be sent right now.")

    monkeypatch.setattr(identity_service, "send_email", broken)
    assert _register(api, "smtp-down@example.com").status_code == 201
    resent = api.post("/auth/email-verification/request")
    assert resent.status_code == 503
    assert resent.json()["error"]["code"] == "email_unavailable"
