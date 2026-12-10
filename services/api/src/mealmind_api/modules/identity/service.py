"""Account, session and email-verification logic (framework-independent)."""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from mealmind_api.core.config import Settings
from mealmind_api.core.errors import AppError, ConflictError, UnauthorizedError
from mealmind_api.db.enums import AccountStatus, UserRole
from mealmind_api.modules.audit.service import record_audit
from mealmind_api.modules.identity import student_email
from mealmind_api.modules.identity.email import EmailMessage, send_email
from mealmind_api.modules.identity.models import EmailVerificationToken, User, UserSession
from mealmind_api.modules.identity.security import (
    burn_password_check,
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
from mealmind_api.modules.institutions.service import active_institution_id
from mealmind_api.modules.organization.models import StudentProfile

INVALID_CREDENTIALS = "Invalid email or password."


class RequestValidationAppError(AppError):
    status_code = 422
    code = "validation_error"


def _field_error(field: str, messages: list[str]) -> RequestValidationAppError:
    return RequestValidationAppError(
        "Request validation failed.",
        details=[{"loc": ["body", field], "msg": m, "type": "value_error"} for m in messages],
    )


def utcnow() -> datetime:
    return datetime.now(UTC)


@dataclass(frozen=True)
class IssuedSession:
    session: UserSession
    token: str
    csrf_token: str


# ---- Registration & login ----------------------------------------------------------------


def register_student(
    db: Session, settings: Settings, *, email: str, password: str, display_name: str
) -> User:
    email = normalize_email(email)
    if not is_valid_email(email):
        raise _field_error("email", ["Enter a valid email address."])
    problems = validate_password(password, email, settings)
    if problems:
        raise _field_error("password", problems)
    name = display_name.strip()
    if not 2 <= len(name) <= 80:
        raise _field_error("display_name", ["Display name must be 2-80 characters."])

    user = User(
        email=email,
        password_hash=hash_password(password, settings),
        role=UserRole.STUDENT,
        institution_id=active_institution_id(db, settings),
    )
    db.add(user)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise ConflictError(
            "An account with this email already exists.", code="email_taken"
        ) from None
    db.add(StudentProfile(user_id=user.id, institution_id=user.institution_id, display_name=name))
    record_audit(db, "auth.register", actor_id=user.id, target_type="user", target_id=user.id)
    db.flush()
    return user


def authenticate(db: Session, settings: Settings, *, email: str, password: str) -> User:
    email = normalize_email(email)
    user = db.execute(select(User).where(User.email == email)).scalar_one_or_none()
    if user is None:
        burn_password_check(password, settings)
        record_audit(db, "auth.login", outcome="failure", details={"reason": "invalid_credentials"})
        db.commit()
        raise UnauthorizedError(INVALID_CREDENTIALS, code="invalid_credentials")
    if not verify_password(user.password_hash, password, settings):
        record_audit(
            db,
            "auth.login",
            outcome="failure",
            target_type="user",
            target_id=user.id,
            details={"reason": "invalid_credentials"},
        )
        db.commit()
        raise UnauthorizedError(INVALID_CREDENTIALS, code="invalid_credentials")
    if user.status != AccountStatus.ACTIVE:
        record_audit(
            db,
            "auth.login",
            outcome="denied",
            target_type="user",
            target_id=user.id,
            details={"reason": f"account_{user.status.value}"},
        )
        db.commit()
        # Same message as bad credentials would leak less, but users need to know why.
        raise UnauthorizedError("This account is not active.", code="account_inactive")
    if password_needs_rehash(user.password_hash, settings):
        user.password_hash = hash_password(password, settings)
    user.last_login_at = utcnow()
    return user


# ---- Sessions ----------------------------------------------------------------------------


def create_session(
    db: Session,
    settings: Settings,
    user: User,
    *,
    user_agent: str | None,
    rotated_from: UserSession | None = None,
) -> IssuedSession:
    now = utcnow()
    token = new_token()
    csrf_token = new_csrf_token(settings)
    expires_at = now + timedelta(hours=settings.session_absolute_timeout_hours)
    session = UserSession(
        user_id=user.id,
        token_hash=hash_token(token),
        csrf_token_hash=hash_token(csrf_token),
        created_at=now,
        last_seen_at=now,
        idle_expires_at=min(
            now + timedelta(minutes=settings.session_idle_timeout_minutes), expires_at
        ),
        expires_at=expires_at,
        rotated_from_id=rotated_from.id if rotated_from else None,
        user_agent=(user_agent or "")[:255] or None,
    )
    db.add(session)
    if rotated_from is not None and rotated_from.revoked_at is None:
        revoke_session(rotated_from, "rotated")
    db.flush()
    return IssuedSession(session=session, token=token, csrf_token=csrf_token)


def resolve_session(db: Session, settings: Settings, token: str) -> tuple[UserSession, User] | None:
    """Return the live session for a cookie token, or None if missing/expired/revoked."""
    if not token or len(token) > 200:
        return None
    session = db.execute(
        select(UserSession).where(UserSession.token_hash == hash_token(token))
    ).scalar_one_or_none()
    if session is None or session.revoked_at is not None:
        return None
    now = utcnow()
    if now >= session.expires_at or now >= session.idle_expires_at:
        return None
    user = db.get(User, session.user_id)
    if user is None or user.status != AccountStatus.ACTIVE:
        return None
    if (now - session.last_seen_at).total_seconds() >= settings.session_touch_interval_seconds:
        session.last_seen_at = now
        session.idle_expires_at = min(
            now + timedelta(minutes=settings.session_idle_timeout_minutes), session.expires_at
        )
        db.commit()
    return session, user


def revoke_session(session: UserSession, reason: str) -> None:
    if session.revoked_at is None:
        session.revoked_at = utcnow()
        session.revoked_reason = reason


def revoke_user_sessions(
    db: Session, user_id: uuid.UUID, reason: str, *, except_session_id: uuid.UUID | None = None
) -> int:
    stmt = (
        update(UserSession)
        .where(UserSession.user_id == user_id, UserSession.revoked_at.is_(None))
        .values(revoked_at=utcnow(), revoked_reason=reason)
        .execution_options(synchronize_session="fetch")
    )
    if except_session_id is not None:
        stmt = stmt.where(UserSession.id != except_session_id)
    result = db.execute(stmt)
    return int(getattr(result, "rowcount", 0) or 0)


def list_active_sessions(db: Session, user_id: uuid.UUID) -> list[UserSession]:
    now = utcnow()
    return list(
        db.execute(
            select(UserSession)
            .where(
                UserSession.user_id == user_id,
                UserSession.revoked_at.is_(None),
                UserSession.expires_at > now,
                UserSession.idle_expires_at > now,
            )
            .order_by(UserSession.last_seen_at.desc())
        ).scalars()
    )


def change_password(
    db: Session,
    settings: Settings,
    *,
    user: User,
    current_session: UserSession,
    current_password: str,
    new_password: str,
    user_agent: str | None,
) -> IssuedSession:
    if not verify_password(user.password_hash, current_password, settings):
        record_audit(db, "auth.password_change", outcome="failure", actor_id=user.id)
        db.commit()
        raise UnauthorizedError("Current password is incorrect.", code="invalid_credentials")
    problems = validate_password(new_password, user.email, settings)
    if problems:
        raise _field_error("new_password", problems)
    user.password_hash = hash_password(new_password, settings)
    user.password_changed_at = utcnow()
    revoke_user_sessions(db, user.id, "password_changed", except_session_id=current_session.id)
    issued = create_session(db, settings, user, user_agent=user_agent, rotated_from=current_session)
    record_audit(db, "auth.password_change", actor_id=user.id)
    return issued


# ---- Email (account) verification --------------------------------------------------------


def send_email_verification(db: Session, settings: Settings, user: User) -> None:
    token = new_token()
    now = utcnow()
    db.add(
        EmailVerificationToken(
            user_id=user.id,
            token_hash=hash_token(token),
            email=user.email,
            created_at=now,
            expires_at=now + timedelta(hours=settings.email_verification_ttl_hours),
        )
    )
    record_audit(db, "auth.email_verification_sent", actor_id=user.id)
    db.flush()
    link = f"{settings.public_web_url.rstrip('/')}/verify-email?token={token}"
    send_email(
        EmailMessage(
            to=user.email,
            subject="Confirm your MealMind email address",
            body=(
                "Confirm this email address for your MealMind account by opening:\n\n"
                f"{link}\n\nThe link expires in {settings.email_verification_ttl_hours} hours. "
                "If this is your University of Dhaka email address, confirming it also marks "
                "your account as a verified DU email. No ID card or document is needed."
            ),
            kind="email_verification",
        ),
        settings,
    )


def confirm_email_verification(db: Session, token: str) -> User:
    invalid = AppError("This verification link is invalid or has expired.", code="invalid_token")
    if not token or len(token) > 200:
        raise invalid
    record = db.execute(
        select(EmailVerificationToken)
        .where(EmailVerificationToken.token_hash == hash_token(token))
        .with_for_update()
    ).scalar_one_or_none()
    now = utcnow()
    if record is None or record.consumed_at is not None or now >= record.expires_at:
        raise invalid
    user = db.get(User, record.user_id)
    if user is None or user.email != record.email:
        raise invalid
    record.consumed_at = now
    if user.email_verified_at is None:
        user.email_verified_at = now
    record_audit(db, "auth.email_verified", actor_id=user.id, target_type="user", target_id=user.id)
    # A confirmed address at an accepted institutional domain verifies the student (ADR 0023).
    student_email.refresh_student_status(db, user, now)
    return user
