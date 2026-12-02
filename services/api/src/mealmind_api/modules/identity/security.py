"""Security primitives: Argon2id password hashing, opaque tokens, CSRF tokens, validation.

Pure functions (no database access) so they are unit-testable in isolation.
"""

from __future__ import annotations

import hashlib
import hmac
import re
import secrets
from functools import lru_cache

from argon2 import PasswordHasher, Type, profiles
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError

from mealmind_api.core.config import Settings

TOKEN_BYTES = 32  # 256-bit session / verification / CSRF secrets
MAX_PASSWORD_LENGTH = 128  # bounds Argon2 work per request
_EMAIL_RE = re.compile(
    r"^[^@\s]{1,64}@[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?(?:\.[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?)+$"
)
_PROCESS_AUTH_KEY = secrets.token_bytes(32)


# ---- Passwords ---------------------------------------------------------------------------


@lru_cache(maxsize=2)
def _hasher(profile: str) -> PasswordHasher:
    params = profiles.CHEAPEST if profile == "test_cheap" else profiles.RFC_9106_LOW_MEMORY
    assert params.type is Type.ID  # noqa: S101 - both profiles are Argon2id
    return PasswordHasher.from_parameters(params)


def hash_password(password: str, settings: Settings) -> str:
    return _hasher(settings.password_hash_profile).hash(password)


def verify_password(password_hash: str, password: str, settings: Settings) -> bool:
    try:
        return _hasher(settings.password_hash_profile).verify(password_hash, password)
    except (VerifyMismatchError, VerificationError, InvalidHashError):
        return False


def password_needs_rehash(password_hash: str, settings: Settings) -> bool:
    try:
        return _hasher(settings.password_hash_profile).check_needs_rehash(password_hash)
    except InvalidHashError:
        return True


@lru_cache(maxsize=2)
def _dummy_hash(profile: str) -> str:
    return _hasher(profile).hash(secrets.token_urlsafe(16))


def burn_password_check(password: str, settings: Settings) -> None:
    """Spend the same Argon2 work for unknown accounts (limits user enumeration by timing)."""
    verify_password(_dummy_hash(settings.password_hash_profile), password, settings)


def validate_password(password: str, email: str, settings: Settings) -> list[str]:
    """NIST SP 800-63B style: length-based, no composition rules. Returns problems."""
    problems: list[str] = []
    if len(password) < settings.password_min_length:
        problems.append(f"Password must be at least {settings.password_min_length} characters.")
    if len(password) > MAX_PASSWORD_LENGTH:
        problems.append(f"Password must be at most {MAX_PASSWORD_LENGTH} characters.")
    if not password.strip():
        problems.append("Password must not be only whitespace.")
    if password.strip().lower() == email.strip().lower():
        problems.append("Password must not be your email address.")
    return problems


# ---- Email -------------------------------------------------------------------------------


def normalize_email(raw: str) -> str:
    return raw.strip().lower()


def is_valid_email(email: str) -> bool:
    """Syntactic check only. Any email domain is accepted (no DU-domain requirement)."""
    return len(email) <= 254 and _EMAIL_RE.fullmatch(email) is not None


# ---- Opaque tokens -----------------------------------------------------------------------


def new_token() -> str:
    return secrets.token_urlsafe(TOKEN_BYTES)


def hash_token(token: str) -> bytes:
    """SHA-256 of a high-entropy random token (a slow hash is unnecessary for 256-bit secrets)."""
    return hashlib.sha256(token.encode("utf-8")).digest()


def auth_key(settings: Settings) -> bytes:
    if settings.auth_secret_key is not None:
        return settings.auth_secret_key.get_secret_value().encode("utf-8")
    return _PROCESS_AUTH_KEY  # development/test only (enforced by Settings validation)


def keyed_digest(value: str, settings: Settings) -> str:
    """HMAC-SHA256 hex digest, e.g. for rate-limit keys (no raw IP/email stored)."""
    return hmac.new(auth_key(settings), value.encode("utf-8"), hashlib.sha256).hexdigest()


# ---- CSRF tokens -------------------------------------------------------------------------


def new_csrf_token(settings: Settings) -> str:
    """`<nonce>.<hmac(nonce)>` — signed so injected/forged cookies are rejected."""
    nonce = secrets.token_urlsafe(TOKEN_BYTES)
    return f"{nonce}.{keyed_digest('csrf:' + nonce, settings)}"


def csrf_token_signature_valid(token: str, settings: Settings) -> bool:
    nonce, sep, signature = token.partition(".")
    if not sep or not nonce or len(token) > 200:
        return False
    return hmac.compare_digest(signature, keyed_digest("csrf:" + nonce, settings))


def constant_time_equals(a: str, b: str) -> bool:
    return hmac.compare_digest(a.encode("utf-8"), b.encode("utf-8"))
