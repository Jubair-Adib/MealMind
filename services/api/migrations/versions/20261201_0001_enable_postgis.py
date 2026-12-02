"""Baseline: ensure the PostGIS extension exists.

Infrastructure only; creates no product tables. Spatial data will use
WGS84 (EPSG:4326) at ingestion, with distances computed in meters
(geography type or a suitable projected CRS) in later migrations.

Revision ID: 0001
Revises:
Create Date: 2026-12-01
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0001"
down_revision: str | Sequence[str] | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS postgis")


def downgrade() -> None:
    # Intentionally a no-op: the PostGIS image may have installed the extension
    # (and dependent extensions such as postgis_topology) before this migration
    # ran, so dropping it here could break objects this migration did not create.
    pass
