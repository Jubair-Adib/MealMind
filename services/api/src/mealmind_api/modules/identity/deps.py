"""FastAPI dependencies: current session, RBAC, CSRF, cookies and client IP."""

from __future__ import annotations

import hmac
from collections.abc import Callable
from dataclasses import dataclass
from typing import Annotated, Literal, cast

from fastapi import Depends, Request, Response
from sqlalchemy.orm import Session

from mealmind_api.core.config import Settings, get_app_settings
from mealmind_api.core.errors import CsrfError, ForbiddenError, UnauthorizedError
from mealmind_api.db.enums import UserRole
from mealmind_api.db.session import get_db
from mealmind_api.modules.identity.models import User, UserSession
from mealmind_api.modules.identity.security import (
    constant_time_equals,
    csrf_token_signature_valid,
    hash_token,
)
from mealmind_api.modules.identity.service import resolve_session

SAFE_METHODS = frozenset({"GET", "HEAD", "OPTIONS"})
CSRF_HEADER = "X-CSRF-Token"
_UNSET = object()

DbDep = Annotated[Session, Depends(get_db)]
SettingsDep = Annotated[Settings, Depends(get_app_settings)]


@dataclass(frozen=True)
class AuthContext:
    user: User
    session: UserSession


# ---- Cookies -----------------------------------------------------------------------------


def set_session_cookies(
    response: Response, settings: Settings, *, session_token: str, csrf_token: str
) -> None:
    max_age = settings.session_absolute_timeout_hours * 3600
    response.set_cookie(
        settings.session_cookie_name,
        session_token,
        max_age=max_age,
        path="/",
        secure=settings.secure_cookies,
        httponly=True,
        samesite="lax",
    )
    set_csrf_cookie(response, settings, csrf_token, max_age=max_age)


def set_csrf_cookie(
    response: Response, settings: Settings, csrf_token: str, *, max_age: int | None = None
) -> None:
    # Readable by same-origin JavaScript (double-submit); never sent cross-site.
    response.set_cookie(
        settings.csrf_cookie_name,
        csrf_token,
        max_age=max_age,
        path="/",
        secure=settings.secure_cookies,
        httponly=False,
        samesite="strict",
    )


def clear_auth_cookies(response: Response, settings: Settings) -> None:
    cookies: tuple[tuple[str, bool, Literal["lax", "strict"]], ...] = (
        (settings.session_cookie_name, True, "lax"),
        (settings.csrf_cookie_name, False, "strict"),
    )
    for name, httponly, samesite in cookies:
        response.delete_cookie(
            name, path="/", secure=settings.secure_cookies, httponly=httponly, samesite=samesite
        )


# ---- Client metadata ---------------------------------------------------------------------


def client_ip(request: Request, settings: Settings) -> str:
    """Peer IP; X-Forwarded-For is honoured only from trusted proxies (the Next.js server).

    The right-most entry is the address the trusted proxy itself saw.
    """
    peer = request.client.host if request.client else "unknown"
    forwarded = request.headers.get("x-forwarded-for")
    if forwarded and peer in settings.trusted_proxy_ips:
        hops = [h.strip() for h in forwarded.split(",") if h.strip()]
        if hops:
            return hops[-1]
    return peer


def user_agent(request: Request) -> str | None:
    return request.headers.get("user-agent")


# ---- Authentication & authorization ------------------------------------------------------


def get_optional_auth(request: Request, db: DbDep, settings: SettingsDep) -> AuthContext | None:
    cached = getattr(request.state, "auth", _UNSET)  # resolved once per request
    if cached is not _UNSET:
        return cast("AuthContext | None", cached)
    token = request.cookies.get(settings.session_cookie_name)
    resolved = resolve_session(db, settings, token) if token else None
    ctx = AuthContext(user=resolved[1], session=resolved[0]) if resolved else None
    request.state.auth = ctx
    return ctx


OptionalAuth = Annotated[AuthContext | None, Depends(get_optional_auth)]


def require_auth(ctx: OptionalAuth) -> AuthContext:
    if ctx is None:
        raise UnauthorizedError("Authentication required.")
    return ctx


CurrentAuth = Annotated[AuthContext, Depends(require_auth)]


def require_roles(*roles: UserRole) -> Callable[[AuthContext], AuthContext]:
    allowed = frozenset(roles)

    def dependency(ctx: CurrentAuth) -> AuthContext:
        if ctx.user.role not in allowed:
            raise ForbiddenError("You do not have permission to perform this action.")
        return ctx

    return dependency


AdminAuth = Annotated[AuthContext, Depends(require_roles(UserRole.ADMIN))]
StaffAuth = Annotated[AuthContext, Depends(require_roles(UserRole.MODERATOR, UserRole.ADMIN))]
# Canteen demand: admins (every canteen) and canteen managers (only their assigned canteens).
CanteenAuth = Annotated[
    AuthContext, Depends(require_roles(UserRole.ADMIN, UserRole.CANTEEN_MANAGER))
]


# ---- CSRF --------------------------------------------------------------------------------


def csrf_protect(request: Request, settings: SettingsDep, ctx: OptionalAuth) -> None:
    """Required on every state-changing endpoint.

    1. Fetch-metadata / Origin: reject cross-site requests outright.
    2. Signed double-submit: header token == cookie token, with a valid HMAC signature.
    3. With a session: the token must be the one bound to that session (stored hashed).
    """
    if request.method in SAFE_METHODS:
        return
    if request.headers.get("sec-fetch-site") == "cross-site":
        raise CsrfError("Cross-site request rejected.")
    origin = request.headers.get("origin")
    if origin is not None and origin not in settings.cors_origins:
        raise CsrfError("Request origin is not allowed.")
    header = request.headers.get(CSRF_HEADER)
    cookie = request.cookies.get(settings.csrf_cookie_name)
    if (
        not header
        or not cookie
        or not constant_time_equals(header, cookie)
        or not csrf_token_signature_valid(header, settings)
    ):
        raise CsrfError("Missing or invalid CSRF token. Reload the page and try again.")
    if ctx is not None and not hmac.compare_digest(hash_token(header), ctx.session.csrf_token_hash):
        raise CsrfError("CSRF token does not match the current session.")


CsrfProtected = Depends(csrf_protect)
