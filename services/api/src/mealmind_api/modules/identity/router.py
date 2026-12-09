"""/api/v1/auth — registration, login/logout, sessions, password, email verification."""

from __future__ import annotations

import contextlib
import uuid

from fastapi import APIRouter, Request, Response, status

from mealmind_api.core.errors import NotFoundError
from mealmind_api.modules.audit.service import record_audit
from mealmind_api.modules.identity import service
from mealmind_api.modules.identity.deps import (
    CsrfProtected,
    CurrentAuth,
    DbDep,
    OptionalAuth,
    SettingsDep,
    clear_auth_cookies,
    client_ip,
    set_csrf_cookie,
    set_session_cookies,
    user_agent,
)
from mealmind_api.modules.identity.email import EmailDeliveryError, delivery_mode
from mealmind_api.modules.identity.models import User
from mealmind_api.modules.identity.rate_limit import enforce_rate_limit
from mealmind_api.modules.identity.schemas import (
    CsrfResponse,
    EmailConfirmRequest,
    EmailVerificationRequestResult,
    LoginRequest,
    MeResponse,
    PasswordChangeRequest,
    RegisterRequest,
    SessionOut,
    UserOut,
)
from mealmind_api.modules.identity.security import hash_token, new_csrf_token, normalize_email
from mealmind_api.modules.organization.service import get_profile, to_profile_out
from mealmind_api.schemas.errors import error_responses

router = APIRouter(prefix="/auth", tags=["auth"])

ERRORS = error_responses(401, 403, 422, 429)


def _me(db: DbDep, ctx_user: User) -> MeResponse:
    profile = get_profile(db, ctx_user.id)
    return MeResponse(
        user=UserOut.model_validate(ctx_user),
        profile=to_profile_out(db, profile) if profile else None,
    )


@router.get("/csrf", response_model=CsrfResponse, summary="Issue a CSRF token (cookie + body)")
def get_csrf(
    response: Response, db: DbDep, settings: SettingsDep, ctx: OptionalAuth
) -> CsrfResponse:
    """Issue a signed CSRF token in a readable, SameSite=Strict cookie.

    Anonymous visitors get a token for login/registration. For a signed-in user the
    session-bound token is rotated (only its hash is stored, so it cannot be re-read).
    """
    token = new_csrf_token(settings)
    if ctx is not None:
        ctx.session.csrf_token_hash = hash_token(token)
        db.commit()
        set_csrf_cookie(
            response, settings, token, max_age=settings.session_absolute_timeout_hours * 3600
        )
    else:
        set_csrf_cookie(response, settings, token)
    return CsrfResponse(csrf_token=token)


@router.post(
    "/register",
    response_model=MeResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[CsrfProtected],
    responses={**ERRORS, **error_responses(409)},
    summary="Register a student account (signs the user in)",
)
def register(
    body: RegisterRequest,
    request: Request,
    response: Response,
    db: DbDep,
    settings: SettingsDep,
    ctx: OptionalAuth,
) -> MeResponse:
    enforce_rate_limit(
        db,
        settings,
        scope="register:ip",
        key=client_ip(request, settings),
        limit=settings.registrations_per_ip,
    )
    user = service.register_student(
        db, settings, email=body.email, password=body.password, display_name=body.display_name
    )
    issued = service.create_session(
        db,
        settings,
        user,
        user_agent=user_agent(request),
        rotated_from=ctx.session if ctx else None,
    )
    # A mail-server failure never blocks registration: the student can resend the link from
    # Account > DU verification.
    with contextlib.suppress(EmailDeliveryError):
        service.send_email_verification(db, settings, user)
    db.commit()
    set_session_cookies(
        response, settings, session_token=issued.token, csrf_token=issued.csrf_token
    )
    return _me(db, user)


@router.post(
    "/login",
    response_model=MeResponse,
    dependencies=[CsrfProtected],
    responses=ERRORS,
    summary="Sign in (always issues a new session; any previous one is rotated out)",
)
def login(
    body: LoginRequest,
    request: Request,
    response: Response,
    db: DbDep,
    settings: SettingsDep,
    ctx: OptionalAuth,
) -> MeResponse:
    ip = client_ip(request, settings)
    enforce_rate_limit(db, settings, scope="login:ip", key=ip, limit=settings.login_attempts_per_ip)
    enforce_rate_limit(
        db,
        settings,
        scope="login:account",
        key=normalize_email(body.email),
        limit=settings.login_attempts_per_account,
    )
    user = service.authenticate(db, settings, email=body.email, password=body.password)
    issued = service.create_session(
        db,
        settings,
        user,
        user_agent=user_agent(request),
        rotated_from=ctx.session if ctx else None,
    )
    record_audit(
        db, "auth.login", actor_id=user.id, target_type="session", target_id=issued.session.id
    )
    db.commit()
    set_session_cookies(
        response, settings, session_token=issued.token, csrf_token=issued.csrf_token
    )
    return _me(db, user)


@router.post(
    "/logout",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[CsrfProtected],
    responses=ERRORS,
    summary="Sign out of this session",
)
def logout(response: Response, db: DbDep, settings: SettingsDep, ctx: OptionalAuth) -> Response:
    if ctx is not None:
        service.revoke_session(ctx.session, "logout")
        record_audit(
            db, "auth.logout", actor_id=ctx.user.id, target_type="session", target_id=ctx.session.id
        )
        db.commit()
    response.status_code = status.HTTP_204_NO_CONTENT
    clear_auth_cookies(response, settings)
    return response


@router.post(
    "/logout-all",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[CsrfProtected],
    responses=ERRORS,
    summary="Sign out of every session, including this one",
)
def logout_all(response: Response, db: DbDep, settings: SettingsDep, ctx: CurrentAuth) -> Response:
    count = service.revoke_user_sessions(db, ctx.user.id, "logout_all")
    record_audit(db, "auth.logout_all", actor_id=ctx.user.id, details={"sessions": count})
    db.commit()
    response.status_code = status.HTTP_204_NO_CONTENT
    clear_auth_cookies(response, settings)
    return response


@router.get("/me", response_model=MeResponse, responses=ERRORS, summary="Current user")
def me(db: DbDep, ctx: CurrentAuth) -> MeResponse:
    return _me(db, ctx.user)


@router.get(
    "/sessions", response_model=list[SessionOut], responses=ERRORS, summary="My active sessions"
)
def list_sessions(db: DbDep, ctx: CurrentAuth) -> list[SessionOut]:
    return [
        SessionOut(
            id=s.id,
            created_at=s.created_at,
            last_seen_at=s.last_seen_at,
            expires_at=s.expires_at,
            idle_expires_at=s.idle_expires_at,
            user_agent=s.user_agent,
            current=s.id == ctx.session.id,
        )
        for s in service.list_active_sessions(db, ctx.user.id)
    ]


@router.delete(
    "/sessions/{session_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[CsrfProtected],
    responses={**ERRORS, **error_responses(404)},
    summary="Revoke one of my sessions",
)
def revoke_session(
    session_id: uuid.UUID, response: Response, db: DbDep, settings: SettingsDep, ctx: CurrentAuth
) -> Response:
    target = next(
        (s for s in service.list_active_sessions(db, ctx.user.id) if s.id == session_id), None
    )
    if target is None:  # also covers other users' sessions (no existence leak)
        raise NotFoundError("Session not found.")
    service.revoke_session(target, "user_revoked")
    record_audit(
        db, "auth.session_revoked", actor_id=ctx.user.id, target_type="session", target_id=target.id
    )
    db.commit()
    response.status_code = status.HTTP_204_NO_CONTENT
    if target.id == ctx.session.id:
        clear_auth_cookies(response, settings)
    return response


@router.post(
    "/password",
    response_model=MeResponse,
    dependencies=[CsrfProtected],
    responses=ERRORS,
    summary="Change password (other sessions are revoked; this one is rotated)",
)
def change_password(
    body: PasswordChangeRequest,
    request: Request,
    response: Response,
    db: DbDep,
    settings: SettingsDep,
    ctx: CurrentAuth,
) -> MeResponse:
    enforce_rate_limit(
        db,
        settings,
        scope="password:account",
        key=str(ctx.user.id),
        limit=settings.login_attempts_per_account,
    )
    issued = service.change_password(
        db,
        settings,
        user=ctx.user,
        current_session=ctx.session,
        current_password=body.current_password,
        new_password=body.new_password,
        user_agent=user_agent(request),
    )
    db.commit()
    set_session_cookies(
        response, settings, session_token=issued.token, csrf_token=issued.csrf_token
    )
    return _me(db, ctx.user)


@router.post(
    "/email-verification/request",
    response_model=EmailVerificationRequestResult,
    status_code=status.HTTP_202_ACCEPTED,
    dependencies=[CsrfProtected],
    responses=ERRORS,
    summary="Send (or resend) the email-ownership verification link",
)
def request_email_verification(
    db: DbDep, settings: SettingsDep, ctx: CurrentAuth
) -> EmailVerificationRequestResult:
    if ctx.user.email_verified_at is not None:
        return EmailVerificationRequestResult(status="already_verified")
    enforce_rate_limit(
        db,
        settings,
        scope="email_verification:user",
        key=str(ctx.user.id),
        limit=settings.email_verification_requests_per_user,
    )
    service.send_email_verification(db, settings, ctx.user)
    db.commit()
    return EmailVerificationRequestResult(status="sent", delivery=delivery_mode(settings))


@router.post(
    "/email-verification/confirm",
    response_model=UserOut,
    dependencies=[CsrfProtected],
    responses={**ERRORS, **error_responses(400)},
    summary="Confirm email ownership with the emailed token",
)
def confirm_email_verification(body: EmailConfirmRequest, db: DbDep) -> UserOut:
    user = service.confirm_email_verification(db, body.token)
    db.commit()
    return UserOut.model_validate(user)
