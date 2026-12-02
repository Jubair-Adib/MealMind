"""Alembic environment for MealMind.

- Reads DATABASE_URL from application settings (never from alembic.ini).
- Uses the shared declarative metadata for autogenerate.
- Ignores PostGIS-managed objects (spatial_ref_sys, tiger/topology schemas).
"""

from __future__ import annotations

from logging.config import fileConfig
from typing import Any

from alembic import context
from sqlalchemy import create_engine, pool

import mealmind_api.db.models  # noqa: F401  (registers every model on Base.metadata)
from mealmind_api.core.config import get_settings
from mealmind_api.db.base import Base
from mealmind_api.db.types import GeographyPoint

config = context.config
if config.config_file_name is not None:
    fileConfig(config.config_file_name, disable_existing_loggers=False)

target_metadata = Base.metadata
POSTGIS_MANAGED_TABLES = frozenset({"spatial_ref_sys"})


def _database_url() -> str:
    override = config.attributes.get("database_url")
    if isinstance(override, str):
        return override
    return get_settings().database_url.get_secret_value()


def _only_tables() -> frozenset[str] | None:
    """`alembic revision --autogenerate -x only_tables=a,b` limits a revision to some tables."""
    raw = context.get_x_argument(as_dictionary=True).get("only_tables")
    return frozenset(t.strip() for t in raw.split(",") if t.strip()) if raw else None


def include_object(
    obj: Any, name: str | None, type_: str, reflected: bool, compare_to: Any
) -> bool:
    if type_ == "table" and reflected and name in POSTGIS_MANAGED_TABLES:
        return False
    only = _only_tables()
    if only is not None:
        table = name if type_ == "table" else getattr(getattr(obj, "table", None), "name", None)
        return table in only
    return True


def render_item(type_: str, obj: Any, autogen_context: Any) -> str | bool:
    """Render GeographyPoint with an explicit import in generated migrations."""
    if type_ == "type" and isinstance(obj, GeographyPoint):
        autogen_context.imports.add("from mealmind_api.db.types import GeographyPoint")
        return "GeographyPoint()"
    return False


def compare_type(
    ctx: Any, inspected_column: Any, metadata_column: Any, inspected_type: Any, metadata_type: Any
) -> bool | None:
    # geography(Point,4326) is reflected as GeographyPoint; nothing else to compare.
    if isinstance(metadata_type, GeographyPoint):
        return not isinstance(inspected_type, GeographyPoint)
    return None  # default comparison


def run_migrations_offline() -> None:
    context.configure(
        url=_database_url(),
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        include_object=include_object,
        compare_type=compare_type,
        render_item=render_item,
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    connectable = create_engine(_database_url(), poolclass=pool.NullPool)
    with connectable.connect() as connection:
        context.configure(
            connection=connection,
            target_metadata=target_metadata,
            include_object=include_object,
            compare_type=compare_type,
            render_item=render_item,
        )
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
