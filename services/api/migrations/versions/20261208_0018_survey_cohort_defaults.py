"""Survey-derived cohort defaults for preference profiles (docs/SURVEY.md §6).

Server defaults of ``user_preference_profiles`` follow the DU student survey (51 respondents):
weights price 0.173, distance 0.189, quality 0.177, hygiene 0.185, environment 0.143,
rating 0.133 and budget flexibility 25 %. Existing rows are not changed: profiles that use the
cohort defaults read them from the code at request time, and a stored flexibility may be a
student's own choice.

Revision ID: 0018
Revises: 0017
Create Date: 2026-12-08 08:00:00+00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0018"
down_revision: str | Sequence[str] | None = "0017"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# factor -> (previous default, survey default)
WEIGHTS = {
    "price": ("0.200", "0.173"),
    "distance": ("0.200", "0.189"),
    "quality": ("0.220", "0.177"),
    "hygiene": ("0.190", "0.185"),
    "environment": ("0.090", "0.143"),
    "rating": ("0.100", "0.133"),
}
FLEXIBILITY = ("20", "25")


def _apply(index: int) -> None:
    for name, values in WEIGHTS.items():
        op.alter_column(
            "user_preference_profiles",
            f"weight_{name}",
            server_default=sa.text(f"'{values[index]}'"),
        )
    op.alter_column(
        "user_preference_profiles", "budget_flexibility_pct", server_default=FLEXIBILITY[index]
    )


def upgrade() -> None:
    _apply(1)


def downgrade() -> None:
    _apply(0)
