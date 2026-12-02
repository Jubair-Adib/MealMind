from __future__ import annotations

import pytest
from pydantic import ValidationError
from starlette.requests import Request

from mealmind_api.core.config import Settings
from mealmind_api.modules.identity.deps import client_ip
from mealmind_api.modules.identity.security import (
    csrf_token_signature_valid,
    hash_password,
    hash_token,
    is_valid_email,
    new_csrf_token,
    new_token,
    normalize_email,
    password_needs_rehash,
    validate_password,
    verify_password,
)


@pytest.fixture
def cheap() -> Settings:
    return Settings(_env_file=None, environment="test", password_hash_profile="test_cheap")


def test_passwords_use_argon2id_and_verify(cheap: Settings) -> None:
    hashed = hash_password("correct horse battery", cheap)
    assert hashed.startswith("$argon2id$")
    assert "correct horse" not in hashed
    assert verify_password(hashed, "correct horse battery", cheap)
    assert not verify_password(hashed, "wrong password!!", cheap)
    assert not verify_password("not-a-hash", "whatever", cheap)


def test_production_profile_is_rfc9106_argon2id() -> None:
    settings = Settings(_env_file=None, environment="test")
    hashed = hash_password("a long enough password", settings)
    assert hashed.startswith("$argon2id$v=19$m=65536,t=3,p=4$")
    assert not password_needs_rehash(hashed, settings)
    # A cheap test hash is flagged for rehash under the real profile.
    cheap_hash = hash_password(
        "a long enough password",
        Settings(_env_file=None, environment="test", password_hash_profile="test_cheap"),
    )
    assert password_needs_rehash(cheap_hash, settings)


@pytest.mark.parametrize(
    ("password", "ok"),
    [("short", False), ("x" * 10, True), (" " * 12, False), ("y" * 129, False)],
)
def test_password_policy(cheap: Settings, password: str, ok: bool) -> None:
    assert (validate_password(password, "a@b.example", cheap) == []) is ok


def test_password_must_not_equal_email(cheap: Settings) -> None:
    assert validate_password("someone@example.com", "SomeOne@example.com", cheap)


@pytest.mark.parametrize(
    "email",
    ["student@gmail.com", "x.y+tag@du.ac.bd", "a@mail.example.org", "u@cse.du.ac.bd"],
)
def test_any_email_domain_is_accepted(email: str) -> None:
    # No DU email-domain requirement is invented.
    assert is_valid_email(normalize_email(email))


@pytest.mark.parametrize("email", ["no-at-sign", "a@", "@b.com", "a b@c.com", "a@b", "a@-b.com"])
def test_invalid_emails_rejected(email: str) -> None:
    assert not is_valid_email(email)


def test_normalize_email() -> None:
    assert normalize_email("  Student@Example.COM ") == "student@example.com"


def test_tokens_are_random_and_hashed() -> None:
    a, b = new_token(), new_token()
    assert a != b and len(a) >= 43
    assert hash_token(a) != hash_token(b) and len(hash_token(a)) == 32


def test_csrf_tokens_are_signed(cheap: Settings) -> None:
    token = new_csrf_token(cheap)
    assert csrf_token_signature_valid(token, cheap)
    nonce, _, sig = token.partition(".")
    assert not csrf_token_signature_valid(f"{nonce}.{'0' * len(sig)}", cheap)
    assert not csrf_token_signature_valid(f"forged.{sig}", cheap)
    assert not csrf_token_signature_valid("unsigned-token", cheap)
    other_key = Settings(_env_file=None, environment="test", auth_secret_key="k" * 40)
    assert not csrf_token_signature_valid(token, other_key)


def test_cookie_names_and_flags_follow_environment() -> None:
    dev = Settings(_env_file=None, environment="development")
    assert not dev.secure_cookies and dev.session_cookie_name == "mm_session"
    prod = Settings(
        _env_file=None, environment="production", auth_secret_key="s" * 40, email_backend="disabled"
    )
    assert prod.secure_cookies
    assert prod.session_cookie_name == "__Host-mm_session"
    assert prod.csrf_cookie_name == "__Host-mm_csrf"


@pytest.mark.parametrize(
    "overrides",
    [
        {},  # no secret key
        {"auth_secret_key": "s" * 40, "cookie_secure": False, "email_backend": "disabled"},
        {
            "auth_secret_key": "s" * 40,
            "password_hash_profile": "test_cheap",
            "email_backend": "disabled",
        },
        {"auth_secret_key": "s" * 40},  # dev_outbox email backend
    ],
)
def test_unsafe_production_settings_rejected(overrides: dict[str, object]) -> None:
    with pytest.raises(ValidationError):
        Settings(_env_file=None, environment="production", **overrides)  # type: ignore[arg-type]


def _request(peer: str, xff: str | None) -> Request:
    headers = [(b"x-forwarded-for", xff.encode())] if xff else []
    return Request({"type": "http", "client": (peer, 1234), "headers": headers})


def test_client_ip_trusts_forwarded_for_only_from_trusted_proxy(cheap: Settings) -> None:
    assert client_ip(_request("127.0.0.1", "1.1.1.1, 2.2.2.2"), cheap) == "2.2.2.2"
    assert client_ip(_request("203.0.113.9", "1.1.1.1"), cheap) == "203.0.113.9"
    assert client_ip(_request("127.0.0.1", None), cheap) == "127.0.0.1"
