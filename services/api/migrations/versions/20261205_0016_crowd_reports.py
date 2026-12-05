"""Crowd and waiting-time reports (Feature 07, live crowd monitor).

``crowd_reports``: who reported how busy a place is and how long the wait is, and when.
Only recent reports count as live (service rule); composite keys keep the account and the place
in one institution; provenance follows the account.

Revision ID: 0016
Revises: 0015
Create Date: 2026-12-05 13:19:34.327049+00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0016"
down_revision: str | Sequence[str] | None = "0015"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "crowd_reports",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=True), nullable=False),
        sa.Column("place_id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("institution_id", sa.Integer(), server_default=sa.text("1"), nullable=False),
        sa.Column(
            "source",
            sa.Enum(
                "staff",
                "student",
                name="crowd_report_source",
                native_enum=False,
                create_constraint=True,
                length=32,
            ),
            nullable=False,
        ),
        sa.Column(
            "level",
            sa.Enum(
                "low",
                "moderate",
                "busy",
                name="crowd_report_level",
                native_enum=False,
                create_constraint=True,
                length=32,
            ),
            nullable=False,
        ),
        sa.Column(
            "wait_band",
            sa.Enum(
                "under_5",
                "5_to_10",
                "10_to_20",
                "over_20",
                name="crowd_report_wait_band",
                native_enum=False,
                create_constraint=True,
                length=32,
            ),
            nullable=False,
        ),
        sa.Column(
            "reported_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("is_synthetic", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column(
            "synthetic_dataset",
            sa.Enum(
                "dev_fixture",
                "demo",
                name="crowd_report_synthetic_dataset",
                native_enum=False,
                create_constraint=True,
                length=32,
            ),
            nullable=True,
        ),
        sa.CheckConstraint(
            "is_synthetic = (synthetic_dataset IS NOT NULL)",
            name=op.f("ck_crowd_reports_synthetic_dataset_consistent"),
        ),
        sa.ForeignKeyConstraint(
            ["institution_id"],
            ["institutions.id"],
            name=op.f("fk_crowd_reports_institution_id_institutions"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["place_id", "institution_id"],
            ["food_places.id", "food_places.institution_id"],
            name="fk_crowd_reports_place_institution",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["user_id", "institution_id"],
            ["users.id", "users.institution_id"],
            name="fk_crowd_reports_user_institution",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_crowd_reports")),
    )
    op.create_index(
        op.f("ix_crowd_reports_institution_id"), "crowd_reports", ["institution_id"], unique=False
    )
    op.create_index(
        "ix_crowd_reports_place_reported",
        "crowd_reports",
        ["place_id", "reported_at"],
        unique=False,
    )
    op.create_index(
        op.f("ix_crowd_reports_synthetic_dataset"),
        "crowd_reports",
        ["synthetic_dataset"],
        unique=False,
    )
    op.create_index(
        "ix_crowd_reports_user_reported", "crowd_reports", ["user_id", "reported_at"], unique=False
    )


def downgrade() -> None:
    op.drop_index("ix_crowd_reports_user_reported", table_name="crowd_reports")
    op.drop_index(op.f("ix_crowd_reports_synthetic_dataset"), table_name="crowd_reports")
    op.drop_index("ix_crowd_reports_place_reported", table_name="crowd_reports")
    op.drop_index(op.f("ix_crowd_reports_institution_id"), table_name="crowd_reports")
    op.drop_table("crowd_reports")
