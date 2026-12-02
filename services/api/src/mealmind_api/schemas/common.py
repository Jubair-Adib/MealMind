from __future__ import annotations

from pydantic import BaseModel, ConfigDict


class Page[T](BaseModel):
    """Offset pagination envelope used by every list endpoint."""

    items: list[T]
    total: int
    limit: int
    offset: int


class StrictModel(BaseModel):
    """Request bodies reject unknown fields (no silent mass assignment)."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=False)
