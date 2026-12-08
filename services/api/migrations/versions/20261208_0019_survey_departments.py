"""Add the DU departments named in the student survey but missing from 0009.

Real, public reference data (names only, ``data_source = 'public_record'``), like 0009.
Students in the 2026 DU food survey (docs/SURVEY.md) named two departments that 0009 did not
list, so they could not be chosen on a student profile:

* "Pharmacy" (Faculty of Pharmacy), recorded the way students wrote it.
* "Disaster Science and Climate Resilience" (Faculty of Earth and Environmental Sciences).

The survey's "Ruqayyah Hall" is not added: it is the English name of Rokeya Hall (OpenStreetMap
way 686319396, name "রোকেয়া হল", name:en "Ruqayyah Hall"), which 0009 already lists. It is an
alias in the survey codebook and the assistant parser instead.

Revision ID: 0019
Revises: 0018
Create Date: 2026-12-08 12:00:00+00:00
"""

from collections.abc import Sequence

from alembic import op
from sqlalchemy import text

revision: str = "0019"
down_revision: str | Sequence[str] | None = "0018"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# name, short_name, kind, faculty
UNITS = [
    ("Pharmacy", "PHARM", "department", "Faculty of Pharmacy"),
    ("Disaster Science and Climate Resilience", "DSCR", "department",
     "Faculty of Earth and Environmental Sciences"),
]  # fmt: skip


def upgrade() -> None:
    bind = op.get_bind()
    for name, short, kind, faculty in UNITS:
        # An administrator may already have added the unit by hand: keep that row.
        bind.execute(
            text(
                "INSERT INTO academic_units (institution_id, name, short_name, kind, faculty_name, "
                "data_source, is_synthetic) VALUES (1, :name, :short, :kind, :faculty, "
                "'public_record', false) ON CONFLICT DO NOTHING"
            ),
            {"name": name, "short": short, "kind": kind, "faculty": faculty},
        )


def downgrade() -> None:
    # Fails (FK RESTRICT) if real data now references these rows -- intentionally.
    op.get_bind().execute(
        text(
            "DELETE FROM academic_units WHERE institution_id = 1 AND NOT is_synthetic "
            "AND data_source = 'public_record' AND name = ANY(:n)"
        ),
        {"n": [n for n, *_ in UNITS]},
    )
