"""Student status from institutional email (ADR 0023).

A student account is VERIFIED when it has confirmed ownership of an email address at one of
its institution's student email domains (``Institution.student_email_domains``). There is no
document, request or administrator approval. This module is the only writer of the status:
clients cannot set it, and synthetic accounts never receive it.

It shows that the address belongs to the institution; it is not proof of current enrolment.
"""

from __future__ import annotations

from collections.abc import Iterable
from datetime import UTC, datetime

from sqlalchemy.orm import Session

from mealmind_api.db.enums import DuVerificationStatus, InstitutionVerificationPolicy
from mealmind_api.modules.audit.service import record_audit
from mealmind_api.modules.identity.models import User
from mealmind_api.modules.institutions.models import Institution
from mealmind_api.modules.organization.models import StudentProfile


def email_domain(email: str) -> str:
    """The lowercase domain part of a (normalised) email address."""
    _, _, domain = email.strip().rpartition("@")
    return domain.lower().rstrip(".")


def domain_is_accepted(email: str, domains: Iterable[str]) -> bool:
    """True when the address's domain is an accepted domain or a subdomain of one.

    ``cse.du.ac.bd`` matches ``du.ac.bd``; ``evildu.ac.bd`` and ``du.ac.bd.example.com`` do not.
    """
    domain = email_domain(email)
    if not domain:
        return False
    return any(domain == d or domain.endswith("." + d) for d in (x.lower() for x in domains))


def accepted_domains(db: Session, institution_id: int) -> list[str]:
    institution = db.get(Institution, institution_id)
    if institution is None or institution.verification_policy != (
        InstitutionVerificationPolicy.INSTITUTIONAL_EMAIL
    ):
        return []
    return list(institution.student_email_domains)


def is_eligible(db: Session, user: User) -> bool:
    """Whether this account qualifies as a verified student right now."""
    return (
        user.email_verified_at is not None
        and not user.is_synthetic
        and domain_is_accepted(user.email, accepted_domains(db, user.institution_id))
    )


def refresh_student_status(db: Session, user: User, now: datetime | None = None) -> bool:
    """Recompute and store the account's student status; returns whether it is VERIFIED.

    Call after the email is confirmed and after any change of the email address: a status
    granted for another address is withdrawn.
    """
    profile = db.get(StudentProfile, user.id)
    if profile is None:
        return False
    eligible = is_eligible(db, user)
    if eligible:
        if (
            profile.du_verification_status != DuVerificationStatus.VERIFIED
            or profile.du_verified_email != user.email
        ):
            profile.du_verification_status = DuVerificationStatus.VERIFIED
            profile.du_verified_at = now or datetime.now(UTC)
            profile.du_verified_email = user.email
            record_audit(
                db,
                "verification.student_email_verified",
                actor_id=user.id,
                target_type="user",
                target_id=user.id,
                details={"domain": email_domain(user.email)},
            )
    elif profile.du_verification_status == DuVerificationStatus.VERIFIED:
        profile.du_verification_status = DuVerificationStatus.UNVERIFIED
        profile.du_verified_at = None
        profile.du_verified_email = None
        record_audit(
            db,
            "verification.student_email_withdrawn",
            actor_id=user.id,
            target_type="user",
            target_id=user.id,
        )
    return eligible


def current_status(profile: StudentProfile | None, user: User) -> DuVerificationStatus:
    """The status to act on: VERIFIED only while it belongs to the account's current email."""
    if (
        profile is not None
        and not user.is_synthetic
        and profile.du_verification_status == DuVerificationStatus.VERIFIED
        and profile.du_verified_email == user.email
    ):
        return DuVerificationStatus.VERIFIED
    return DuVerificationStatus.UNVERIFIED
