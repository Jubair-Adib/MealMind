"""Universities served by MealMind.

Every campus area, hall, department, account, student profile, verification request and food
place belongs to exactly one institution. Phase 5 activates only the University of Dhaka
(id 1, slug ``du``); further institutions are added as rows, not schema changes.
"""

from __future__ import annotations

from sqlalchemy import Boolean, CheckConstraint, Identity, Integer, String, text
from sqlalchemy.dialects.postgresql import ARRAY
from sqlalchemy.orm import Mapped, mapped_column

from mealmind_api.db.base import Base
from mealmind_api.db.enums import InstitutionVerificationPolicy
from mealmind_api.db.types import TimestampMixin, str_enum

DU_INSTITUTION_ID = 1


_LABEL = "[a-z0-9]([a-z0-9-]*[a-z0-9])?"
_DOMAIN = f"{_LABEL}(\\.{_LABEL})+"
STUDENT_EMAIL_DOMAINS_FORMAT = (
    f"array_to_string(student_email_domains, ',') ~ '^({_DOMAIN}(,{_DOMAIN})*)?$'"
)


class Institution(TimestampMixin, Base):
    __tablename__ = "institutions"
    __table_args__ = (
        CheckConstraint("slug ~ '^[a-z0-9]+(-[a-z0-9]+)*$'", name="slug_format"),
        CheckConstraint("char_length(btrim(name)) >= 3", name="name_min"),
        CheckConstraint("country_code ~ '^[A-Z]{2}$'", name="country_code_format"),
        CheckConstraint(STUDENT_EMAIL_DOMAINS_FORMAT, name="student_email_domains_format"),
        CheckConstraint(
            "cardinality(student_email_domains) <= 20", name="student_email_domains_max"
        ),
    )

    id: Mapped[int] = mapped_column(Integer, Identity(), primary_key=True)
    slug: Mapped[str] = mapped_column(String(32), nullable=False, unique=True)
    name: Mapped[str] = mapped_column(String(200), nullable=False, unique=True)
    short_name: Mapped[str] = mapped_column(String(32), nullable=False, unique=True)
    country_code: Mapped[str] = mapped_column(String(2), nullable=False)
    timezone: Mapped[str] = mapped_column(String(64), nullable=False)
    is_active: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default=text("true")
    )
    # Each institution can later get its own student-verification procedure.
    verification_policy: Mapped[InstitutionVerificationPolicy] = mapped_column(
        str_enum(InstitutionVerificationPolicy, "institution_verification_policy"),
        nullable=False,
    )
    verification_note: Mapped[str | None] = mapped_column(String(500))
    # Accepted student email domains, lowercase; an address qualifies when its domain is one of
    # these or a subdomain of one (University of Dhaka: du.ac.bd). Empty = nobody qualifies.
    student_email_domains: Mapped[list[str]] = mapped_column(
        ARRAY(String(253)), nullable=False, default=list, server_default=text("'{}'::varchar[]")
    )
