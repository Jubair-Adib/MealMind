"""Shared column types and mixins for ORM models."""

from __future__ import annotations

import enum
import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import DateTime, Enum, ForeignKey, Integer, Uuid, func, text
from sqlalchemy.dialects.postgresql.base import ischema_names
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.types import UserDefinedType

from mealmind_api.db.enums import SyntheticDataset

WGS84_SRID = 4326


class GeographyPoint(UserDefinedType[Any]):
    """PostGIS ``geography(Point,4326)``: WGS84 lon/lat; ST_Distance returns meters.

    Implemented without GeoAlchemy2 (no extra dependency). Values are written/read with
    explicit PostGIS SQL (e.g. ``ST_SetSRID(ST_MakePoint(lon, lat), 4326)::geography``)
    in the services that need them (Phase 3+).
    """

    cache_ok = True

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        # Reflection passes the type modifiers (e.g. "Point", 4326); the spec is fixed.
        super().__init__()

    def get_col_spec(self, **kw: Any) -> str:
        return f"geography(Point,{WGS84_SRID})"


# Let reflection (Alembic autogenerate) recognise the column type.
ischema_names["geography"] = GeographyPoint


def str_enum[E: enum.Enum](enum_cls: type[E], name: str, length: int = 32) -> Enum:
    """Portable enum: VARCHAR + named CHECK constraint (easy to extend via migrations)."""
    return Enum(
        enum_cls,
        name=name,
        native_enum=False,
        create_constraint=True,
        length=length,
        validate_strings=True,
        values_callable=lambda members: [member.value for member in members],
    )


def institution_fk() -> Mapped[int]:
    """Owning institution. The server default (1 = University of Dhaka) exists only for the
    single-institution period; services always set it explicitly."""
    return mapped_column(
        Integer,
        ForeignKey("institutions.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
        server_default=text("1"),
    )


def synthetic_dataset_column(table: str) -> Mapped[SyntheticDataset | None]:
    """Which synthetic dataset a row belongs to (NULL = real data)."""
    return mapped_column(str_enum(SyntheticDataset, f"{table}_synthetic_dataset"), index=True)


# Synthetic rows always name their dataset; real rows never do.
SYNTHETIC_DATASET_CHECK = "is_synthetic = (synthetic_dataset IS NOT NULL)"


def uuid_pk() -> Mapped[uuid.UUID]:
    return mapped_column(
        Uuid, primary_key=True, default=uuid.uuid4, server_default=text("gen_random_uuid()")
    )


class CreatedAtMixin:
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class TimestampMixin(CreatedAtMixin):
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )
