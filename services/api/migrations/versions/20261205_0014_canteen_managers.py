"""Canteen managers (Feature 02).

* ``users.role`` accepts ``canteen_manager`` (CHECK constraint ``ck_users_user_role``).
* ``canteen_manager_assignments``: which canteens a manager runs (composite keys keep the
  account and the canteen in one institution; provenance follows the account).

Downgrade turns remaining canteen managers back into students before narrowing the CHECK.

Revision ID: 0014
Revises: 0013
Create Date: 2026-12-05 11:06:43.542827+00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

ROLES = ("student", "moderator", "admin")


def _role_check(roles: tuple[str, ...]) -> None:
    op.drop_constraint(op.f("ck_users_user_role"), "users", type_="check")
    values = ", ".join(f"'{r}'" for r in roles)
    op.create_check_constraint(op.f("ck_users_user_role"), "users", f"role IN ({values})")


revision: str = "0014"
down_revision: str | Sequence[str] | None = "0013"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    _role_check((*ROLES, "canteen_manager"))
    op.create_table(
        "canteen_manager_assignments",
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("place_id", sa.Uuid(), nullable=False),
        sa.Column("institution_id", sa.Integer(), server_default=sa.text("1"), nullable=False),
        sa.Column("assigned_by_id", sa.Uuid(), nullable=True),
        sa.Column(
            "created_at",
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
                name="canteen_manager_assignment_synthetic_dataset",
                native_enum=False,
                create_constraint=True,
                length=32,
            ),
            nullable=True,
        ),
        sa.CheckConstraint(
            "is_synthetic = (synthetic_dataset IS NOT NULL)",
            name=op.f("ck_canteen_manager_assignments_synthetic_dataset_consistent"),
        ),
        sa.ForeignKeyConstraint(
            ["assigned_by_id"],
            ["users.id"],
            name=op.f("fk_canteen_manager_assignments_assigned_by_id_users"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["institution_id"],
            ["institutions.id"],
            name=op.f("fk_canteen_manager_assignments_institution_id_institutions"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["place_id", "institution_id"],
            ["food_places.id", "food_places.institution_id"],
            name="fk_canteen_manager_assignments_place_institution",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["user_id", "institution_id"],
            ["users.id", "users.institution_id"],
            name="fk_canteen_manager_assignments_user_institution",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("user_id", "place_id", name=op.f("pk_canteen_manager_assignments")),
    )
    op.create_index(
        op.f("ix_canteen_manager_assignments_institution_id"),
        "canteen_manager_assignments",
        ["institution_id"],
        unique=False,
    )
    op.create_index(
        "ix_canteen_manager_assignments_place",
        "canteen_manager_assignments",
        ["place_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_canteen_manager_assignments_synthetic_dataset"),
        "canteen_manager_assignments",
        ["synthetic_dataset"],
        unique=False,
    )


def downgrade() -> None:
    op.execute("UPDATE users SET role = 'student' WHERE role = 'canteen_manager'")
    _role_check(ROLES)
    op.drop_index(
        op.f("ix_canteen_manager_assignments_synthetic_dataset"),
        table_name="canteen_manager_assignments",
    )
    op.drop_index("ix_canteen_manager_assignments_place", table_name="canteen_manager_assignments")
    op.drop_index(
        op.f("ix_canteen_manager_assignments_institution_id"),
        table_name="canteen_manager_assignments",
    )
    op.drop_table("canteen_manager_assignments")
