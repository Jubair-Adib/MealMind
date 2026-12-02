"""Active-institution resolution and synthetic-dataset visibility helpers."""

from __future__ import annotations

from typing import Any

from sqlalchemy import ColumnElement, or_, select
from sqlalchemy.orm import Session

from mealmind_api.core.config import Settings
from mealmind_api.core.errors import AppError
from mealmind_api.modules.institutions.models import Institution

_CACHE: dict[str, int] = {}


class InstitutionUnavailableError(AppError):
    status_code = 503
    code = "institution_unavailable"


def active_institution_id(db: Session, settings: Settings) -> int:
    """Id of the institution this deployment serves (cached per process; ids never change)."""
    slug = settings.institution_slug
    cached = _CACHE.get(slug)
    if cached is not None:
        return cached
    row = db.execute(
        select(Institution.id).where(Institution.slug == slug, Institution.is_active)
    ).scalar_one_or_none()
    if row is None:
        raise InstitutionUnavailableError(f"Institution '{slug}' is not configured or not active.")
    _CACHE[slug] = row
    return row


def get_active_institution(db: Session, settings: Settings) -> Institution:
    institution = db.get(Institution, active_institution_id(db, settings))
    if institution is None:  # pragma: no cover - id came from the same table
        raise InstitutionUnavailableError("Institution disappeared.")
    return institution


def dataset_visible(column: Any, allowed: tuple[str, ...]) -> ColumnElement[bool]:
    """SQL condition: real rows (NULL dataset) plus the allowed synthetic datasets.

    Pass ``settings.visible_synthetic_datasets`` for anything shown to the public.
    """
    return or_(column.is_(None), column.in_(allowed)) if allowed else column.is_(None)
