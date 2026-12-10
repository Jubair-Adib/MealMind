from __future__ import annotations

import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from mealmind_api.db.enums import AccountStatus, DuVerificationStatus, Residency, UserRole
from mealmind_api.modules.identity.security import MAX_PASSWORD_LENGTH
from mealmind_api.schemas.common import StrictModel

Password = Field(min_length=1, max_length=MAX_PASSWORD_LENGTH)


class RegisterRequest(StrictModel):
    email: str = Field(min_length=3, max_length=254, examples=["student@example.com"])
    password: str = Password
    display_name: str = Field(min_length=2, max_length=80)


class LoginRequest(StrictModel):
    email: str = Field(min_length=3, max_length=254)
    password: str = Password


class PasswordChangeRequest(StrictModel):
    current_password: str = Password
    new_password: str = Password


class EmailConfirmRequest(StrictModel):
    token: str = Field(min_length=10, max_length=200)


class CsrfResponse(BaseModel):
    csrf_token: str


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    email: str
    role: UserRole
    status: AccountStatus
    email_verified_at: datetime | None
    is_synthetic: bool
    created_at: datetime


class ReferenceOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    short_name: str | None
    is_synthetic: bool


class ProfileOut(BaseModel):
    display_name: str
    academic_unit: ReferenceOut | None
    residential_hall: ReferenceOut | None
    residency: Residency | None
    admission_session: str | None
    du_verification_status: DuVerificationStatus = Field(
        description="verified = confirmed email address at an accepted student domain (ADR 0023)"
    )
    du_verified_at: datetime | None
    student_email_domain_accepted: bool = Field(
        description="Whether the account's current email is at an accepted student domain."
    )
    is_complete: bool


class MeResponse(BaseModel):
    user: UserOut
    profile: ProfileOut | None


class SessionOut(BaseModel):
    id: uuid.UUID
    created_at: datetime
    last_seen_at: datetime
    expires_at: datetime
    idle_expires_at: datetime
    user_agent: str | None
    current: bool


class EmailVerificationRequestResult(BaseModel):
    status: str = Field(examples=["sent", "already_verified"])
    # Where the link went: a real email, the development outbox (.tmp/mail/, no email is
    # sent), or nowhere because email is not set up on this server.
    delivery: Literal["email", "dev_outbox", "disabled"] | None = None
