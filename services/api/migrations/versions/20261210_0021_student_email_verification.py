"""Student verification by institutional email (replaces document review).

A student is verified when they have confirmed ownership of an email address at one of their
institution's student email domains (``institutions.student_email_domains``; University of
Dhaka: ``du.ac.bd`` and its subdomains). No document, request or administrator approval is
involved. ADR 0023.

Backward compatible, no data is deleted:
- ``student_verification_requests`` (including the 0020 ID-proof columns) and
  ``student_profiles.du_verification_request_id`` stay as legacy, read by nothing. Dropping
  them is a separate, explicitly approved migration.
- Profile statuses are recalculated with the new rule; ``pending`` and ``rejected`` become
  ``unverified``. Review badges (``reviews.author_du_status``) are recalculated the same way
  so no review claims a verification the new rule does not support.

Revision ID: 0021
Revises: 0020
Create Date: 2026-12-10 12:00:00+00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0021"
down_revision: str | Sequence[str] | None = "0020"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

DU_DOMAINS = ("du.ac.bd",)
DOMAIN_LIST_FORMAT = (
    "array_to_string(student_email_domains, ',') ~ "
    "'^([a-z0-9]([a-z0-9-]*[a-z0-9])?(\\.[a-z0-9]([a-z0-9-]*[a-z0-9])?)+"
    "(,[a-z0-9]([a-z0-9-]*[a-z0-9])?(\\.[a-z0-9]([a-z0-9-]*[a-z0-9])?)+)*)?$'"
)
# An address qualifies when its domain is a listed domain or a subdomain of one.
ELIGIBLE = """
    u.email_verified_at IS NOT NULL
    AND NOT u.is_synthetic
    AND i.verification_policy = 'institutional_email'
    AND EXISTS (
        SELECT 1 FROM unnest(i.student_email_domains) AS d(domain)
        WHERE split_part(u.email, '@', 2) = d.domain
           OR split_part(u.email, '@', 2) LIKE '%.' || d.domain
    )
"""


def upgrade() -> None:
    # ---- Institutions: accepted student email domains + new policy ----
    op.add_column(
        "institutions",
        sa.Column(
            "student_email_domains",
            postgresql.ARRAY(sa.String(length=253)),
            server_default=sa.text("'{}'::varchar[]"),
            nullable=False,
        ),
    )
    op.create_check_constraint(
        op.f("ck_institutions_student_email_domains_format"), "institutions", DOMAIN_LIST_FORMAT
    )
    op.create_check_constraint(
        op.f("ck_institutions_student_email_domains_max"),
        "institutions",
        "cardinality(student_email_domains) <= 20",
    )
    op.drop_constraint(
        op.f("ck_institutions_institution_verification_policy"), "institutions", type_="check"
    )
    op.execute(
        "UPDATE institutions SET verification_policy = 'institutional_email', "
        "verification_note = 'Confirmed ownership of an email address at a listed student "
        "email domain. This shows the address belongs to the institution; it is not proof of "
        "current enrolment.'"
    )
    op.execute(
        sa.text("UPDATE institutions SET student_email_domains = :d WHERE slug = 'du'").bindparams(
            sa.bindparam("d", list(DU_DOMAINS), type_=postgresql.ARRAY(sa.String(253)))
        )
    )
    op.create_check_constraint(
        op.f("ck_institutions_institution_verification_policy"),
        "institutions",
        "verification_policy IN ('institutional_email')",
    )

    # ---- Student profiles: verified = confirmed email at an accepted domain ----
    op.add_column(
        "student_profiles", sa.Column("du_verified_email", sa.String(length=254), nullable=True)
    )
    op.drop_constraint(
        op.f("ck_student_profiles_du_verified_requires_evidence"), "student_profiles", type_="check"
    )
    op.drop_constraint(
        op.f("ck_student_profiles_du_verification_status"), "student_profiles", type_="check"
    )
    op.execute(
        "UPDATE student_profiles SET du_verification_status = 'unverified', "
        "du_verified_at = NULL, du_verified_email = NULL"
    )
    op.execute(
        f"""
        UPDATE student_profiles p
           SET du_verification_status = 'verified',
               du_verified_at = u.email_verified_at,
               du_verified_email = u.email
          FROM users u JOIN institutions i ON i.id = u.institution_id
         WHERE u.id = p.user_id AND {ELIGIBLE}
        """
    )
    op.create_check_constraint(
        op.f("ck_student_profiles_du_verification_status"),
        "student_profiles",
        "du_verification_status IN ('unverified', 'verified')",
    )
    op.create_check_constraint(
        op.f("ck_student_profiles_du_verified_requires_email"),
        "student_profiles",
        "(du_verification_status = 'verified') = "
        "(du_verified_at IS NOT NULL AND du_verified_email IS NOT NULL)",
    )

    # ---- Review badges follow the same rule ----
    op.drop_constraint(op.f("ck_reviews_review_author_du_status"), "reviews", type_="check")
    op.execute(
        """
        UPDATE reviews r SET author_du_status = 'unverified'
         WHERE r.author_du_status <> 'verified'
            OR NOT EXISTS (
                SELECT 1 FROM student_profiles p
                 WHERE p.user_id = r.author_id AND p.du_verification_status = 'verified'
            )
        """
    )
    op.create_check_constraint(
        op.f("ck_reviews_review_author_du_status"),
        "reviews",
        "author_du_status IN ('unverified', 'verified')",
    )


def downgrade() -> None:
    # Statuses granted by email cannot be expressed in the old schema (which required a
    # reviewed request), so they return to 'unverified'. Legacy request rows were never touched.
    op.drop_constraint(op.f("ck_reviews_review_author_du_status"), "reviews", type_="check")
    op.create_check_constraint(
        op.f("ck_reviews_review_author_du_status"),
        "reviews",
        "author_du_status IN ('unverified', 'pending', 'verified', 'rejected')",
    )

    op.drop_constraint(
        op.f("ck_student_profiles_du_verified_requires_email"), "student_profiles", type_="check"
    )
    op.drop_constraint(
        op.f("ck_student_profiles_du_verification_status"), "student_profiles", type_="check"
    )
    op.execute(
        "UPDATE student_profiles SET du_verification_status = 'unverified', "
        "du_verified_at = NULL WHERE du_verification_request_id IS NULL"
    )
    op.execute(
        "UPDATE reviews r SET author_du_status = 'unverified' WHERE NOT EXISTS ("
        "SELECT 1 FROM student_profiles p WHERE p.user_id = r.author_id "
        "AND p.du_verification_status = 'verified')"
    )
    op.create_check_constraint(
        op.f("ck_student_profiles_du_verification_status"),
        "student_profiles",
        "du_verification_status IN ('unverified', 'pending', 'verified', 'rejected')",
    )
    op.create_check_constraint(
        op.f("ck_student_profiles_du_verified_requires_evidence"),
        "student_profiles",
        "(du_verification_status = 'verified') = "
        "(du_verified_at IS NOT NULL AND du_verification_request_id IS NOT NULL)",
    )
    op.drop_column("student_profiles", "du_verified_email")

    op.drop_constraint(
        op.f("ck_institutions_institution_verification_policy"), "institutions", type_="check"
    )
    op.execute(
        "UPDATE institutions SET verification_policy = 'admin_document_review', "
        "verification_note = 'An administrator checks student evidence (e.g. ID card shown in "
        "person).'"
    )
    op.create_check_constraint(
        op.f("ck_institutions_institution_verification_policy"),
        "institutions",
        "verification_policy IN ('admin_document_review')",
    )
    op.drop_constraint(
        op.f("ck_institutions_student_email_domains_max"), "institutions", type_="check"
    )
    op.drop_constraint(
        op.f("ck_institutions_student_email_domains_format"), "institutions", type_="check"
    )
    op.drop_column("institutions", "student_email_domains")
