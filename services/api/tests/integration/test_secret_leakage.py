"""Sensitive information must not leak through responses, logs, errors, audit or storage."""

from __future__ import annotations

import json
import logging

import pytest
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from mealmind_api.modules.audit.models import AuditLog

from .conftest import PASSWORD, Api

pytestmark = pytest.mark.db

SECRET_PASSWORD = "Very-Secret-Pass-9137"
FORBIDDEN_KEYS = {"password", "password_hash", "token", "token_hash", "csrf_token_hash"}


def _keys(value: object) -> set[str]:
    if isinstance(value, dict):
        return set(value) | {k for v in value.values() for k in _keys(v)}
    if isinstance(value, list):
        return {k for v in value for k in _keys(v)}
    return set()


def test_no_secrets_in_responses_logs_or_audit(
    api: Api, db: Session, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.DEBUG)
    registered = api.post(
        "/auth/register",
        json={
            "email": "leak@example.com",
            "password": SECRET_PASSWORD,
            "display_name": "Leak Test",
        },
    )
    assert registered.status_code == 201
    token = api.session_token
    assert token
    api.post("/auth/logout")
    failed = api.post(
        "/auth/login", json={"email": "leak@example.com", "password": "wrong-" + SECRET_PASSWORD}
    )
    login = api.post("/auth/login", json={"email": "leak@example.com", "password": SECRET_PASSWORD})
    me = api.get("/auth/me")
    sessions = api.get("/auth/sessions")

    for response in (registered, failed, login, me, sessions):
        assert SECRET_PASSWORD not in response.text
        assert token not in response.text
        assert not (_keys(response.json()) & FORBIDDEN_KEYS) if response.content else True

    logs = "\n".join(r.getMessage() for r in caplog.records)
    assert SECRET_PASSWORD not in logs
    assert token not in logs and (api.session_token or "") not in logs
    assert "leak@example.com" not in logs  # access log records paths only

    audit = db.execute(select(AuditLog)).scalars().all()
    dumped = json.dumps([a.details for a in audit])
    assert SECRET_PASSWORD not in dumped and token not in dumped
    assert {"auth.register", "auth.login", "auth.logout"} <= {a.action for a in audit}

    stored = db.execute(
        text("SELECT password_hash FROM users WHERE email = 'leak@example.com'")
    ).scalar_one()
    assert stored.startswith("$argon2id$") and SECRET_PASSWORD not in stored


def test_validation_errors_do_not_echo_input(api: Api) -> None:
    too_long = "p" * 129 + "-SECRET"
    response = api.post(
        "/auth/register",
        json={"email": "echo@example.com", "password": too_long, "display_name": "Echo"},
    )
    assert response.status_code == 422
    assert too_long not in response.text
    assert "input" not in json.dumps(response.json()["error"]["details"])


def test_server_errors_are_generic(api: Api) -> None:
    response = api.post("/auth/email-verification/confirm", json={"token": "' OR 1=1 --x"})
    assert response.status_code == 400
    assert "SELECT" not in response.text and "sqlalchemy" not in response.text.lower()


def test_openapi_exposes_no_sensitive_fields(api: Api) -> None:
    schemas = api.client.get("/api/v1/openapi.json").json()["components"]["schemas"]
    for name in ("UserOut", "MeResponse", "SessionOut", "AdminUserOut", "ReviewQueueItem"):
        props = set(schemas[name].get("properties", {}))
        assert not props & FORBIDDEN_KEYS, name


def test_unknown_account_and_wrong_password_are_indistinguishable(api: Api) -> None:
    api.post(
        "/auth/register",
        json={"email": "exists@example.com", "password": PASSWORD, "display_name": "Exists"},
    )
    api.post("/auth/logout")
    a = api.post("/auth/login", json={"email": "exists@example.com", "password": "nope-nope-nope"})
    b = api.post("/auth/login", json={"email": "ghost@example.com", "password": "nope-nope-nope"})
    assert a.status_code == b.status_code == 401
    assert a.json()["error"]["message"] == b.json()["error"]["message"]
