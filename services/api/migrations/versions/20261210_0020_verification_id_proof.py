"""Add ID proof attachment columns to student_verification_requests.

Revision ID: 0020
Revises: 0019
Create Date: 2026-12-10 04:45:00+00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0020"
down_revision: str | Sequence[str] | None = "0019"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "student_verification_requests",
        sa.Column("proof_file_key", sa.String(length=255), nullable=True),
    )
    op.add_column(
        "student_verification_requests",
        sa.Column("proof_original_name", sa.String(length=255), nullable=True),
    )
    op.add_column(
        "student_verification_requests",
        sa.Column("proof_content_type", sa.String(length=64), nullable=True),
    )
    op.add_column(
        "student_verification_requests",
        sa.Column("proof_size_bytes", sa.Integer(), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("student_verification_requests", "proof_size_bytes")
    op.drop_column("student_verification_requests", "proof_content_type")
    op.drop_column("student_verification_requests", "proof_original_name")
    op.drop_column("student_verification_requests", "proof_file_key")

