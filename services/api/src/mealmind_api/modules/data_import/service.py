"""Dataset import: database-level validation, preview and transactional, idempotent commit.

Idempotency is two-level:
* the whole file — a file whose SHA-256 was already committed is not imported again;
* each row — rows are matched on their stable `*_ref` key and become create / update /
  unchanged, so re-importing an edited file only applies the differences.
Price observations are append-only and field observations are immutable.
"""

from __future__ import annotations

import uuid
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from mealmind_api.core.config import Settings
from mealmind_api.core.errors import AppError
from mealmind_api.db.enums import (
    DataSource,
    ImportKind,
    LocationMethod,
    RecordVerificationStatus,
    SyntheticDataset,
)
from mealmind_api.modules.audit.service import record_audit
from mealmind_api.modules.catalog import service as catalog
from mealmind_api.modules.catalog.models import (
    CampusArea,
    FieldObservation,
    FoodPlace,
    MealCategory,
    MenuItem,
    MenuItemPriceHistory,
    PlaceCategory,
)
from mealmind_api.modules.data_import.models import ImportBatch
from mealmind_api.modules.data_import.parsing import (
    MAX_REPORTED_ISSUES,
    Issue,
    ParsedFile,
    parse_file,
)
from mealmind_api.modules.data_import.spec import SPECS
from mealmind_api.modules.identity.models import User
from mealmind_api.modules.organization.models import AcademicUnit, ResidentialHall

Action = Literal["create", "update", "unchanged", "error"]
Apply = Callable[[uuid.UUID], None]
MAX_REPORTED_ROWS = 1000


class ImportIssueOut(BaseModel):
    row: int | None
    column: str | None
    message: str
    severity: Literal["error", "warning"]


class ImportRowOut(BaseModel):
    line: int
    key: str
    action: Action


class ImportReport(BaseModel):
    kind: ImportKind
    filename: str
    sha256: str
    row_count: int
    valid: bool
    committed: bool
    already_imported: bool
    is_synthetic: bool
    batch_id: uuid.UUID | None
    counts: dict[str, int]
    issues: list[ImportIssueOut]
    issues_truncated: bool
    rows: list[ImportRowOut]
    rows_truncated: bool


class ImportRejectedError(AppError):
    status_code = 422
    code = "import_invalid"


@dataclass
class RowPlan:
    line: int
    key: str
    action: Action
    apply: Apply | None = None


# ---- helpers -----------------------------------------------------------------------------


def _source(value: str) -> DataSource:
    return DataSource(value)


def _in_bounds(settings: Settings, lat: float | None, lon: float | None) -> bool:
    if lat is None or lon is None:
        return True
    return (
        settings.geo_lat_min <= lat <= settings.geo_lat_max
        and settings.geo_lon_min <= lon <= settings.geo_lon_max
    )


def _bounds_issue(settings: Settings, line: int) -> Issue:
    return Issue(
        line,
        "latitude",
        f"Coordinates outside the Dhaka service area (lat {settings.geo_lat_min}-"
        f"{settings.geo_lat_max}, lon {settings.geo_lon_min}-{settings.geo_lon_max}); "
        "check for swapped latitude/longitude.",
    )


def _coords(db: Session, column: Any, id_column: Any) -> dict[Any, tuple[float, float]]:
    rows = db.execute(
        select(id_column, catalog.lat_of(column), catalog.lon_of(column)).where(column.is_not(None))
    ).all()
    return {r[0]: (round(r[1], 7), round(r[2], 7)) for r in rows}


def _provenance(v: dict[str, Any]) -> dict[str, Any]:
    """Geographic provenance columns; cleared together with the coordinates."""
    has_coords = v.get("latitude") is not None
    method = v.get("coordinate_method")
    return {
        "location_method": LocationMethod(method) if has_coords and method else None,
        "location_accuracy_m": v.get("coordinate_accuracy_m") if has_coords else None,
        "location_observed_at": v.get("collected_at") if has_coords else None,
    }


def _changed(obj: Any, desired: dict[str, Any]) -> bool:
    return any(getattr(obj, k) != v for k, v in desired.items())


def _set(obj: Any, desired: dict[str, Any]) -> None:
    for k, v in desired.items():
        setattr(obj, k, v)


def _dataset(synthetic: bool) -> SyntheticDataset | None:
    """Imported synthetic rows are dev fixtures; the demo dataset is generated, never imported."""
    return SyntheticDataset.DEV_FIXTURE if synthetic else None


# ---- planners ----------------------------------------------------------------------------


def _plan_areas(
    db: Session, settings: Settings, parsed: ParsedFile, admin: User
) -> tuple[list[RowPlan], list[Issue]]:
    issues: list[Issue] = []
    plans: list[RowPlan] = []
    # Imports only ever touch the importing administrator's institution.
    areas = {
        a.slug: a
        for a in db.execute(
            select(CampusArea).where(CampusArea.institution_id == admin.institution_id)
        ).scalars()
    }
    names = {a.name.casefold(): a.slug for a in areas.values()}
    coords = _coords(db, CampusArea.centroid, CampusArea.slug)
    units = {
        u.short_name: u.id
        for u in db.execute(
            select(AcademicUnit).where(AcademicUnit.institution_id == admin.institution_id)
        ).scalars()
        if u.short_name
    }
    halls = {
        h.short_name: h.id
        for h in db.execute(
            select(ResidentialHall).where(ResidentialHall.institution_id == admin.institution_id)
        ).scalars()
        if h.short_name
    }
    for row in parsed.rows:
        v, line, slug = row.values, row.line, str(row.values.get("area_slug") or "")
        problems: list[Issue] = []
        unit_id = units.get(v["academic_unit"]) if v.get("academic_unit") else None
        hall_id = halls.get(v["residential_hall"]) if v.get("residential_hall") else None
        if v.get("academic_unit") and unit_id is None:
            problems.append(Issue(line, "academic_unit", "Unknown academic unit short name."))
        if v.get("residential_hall") and hall_id is None:
            problems.append(Issue(line, "residential_hall", "Unknown residential hall short name."))
        if not _in_bounds(settings, v.get("latitude"), v.get("longitude")):
            problems.append(_bounds_issue(settings, line))
        if v.get("name") and names.get(str(v["name"]).casefold(), slug) != slug:
            problems.append(Issue(line, "name", "Another area already uses this name."))
        if problems or not row.ok:
            issues += problems
            plans.append(RowPlan(line, slug, "error"))
            continue
        desired = {
            "name": v["name"],
            "kind": v["kind"],
            "description": v.get("description"),
            "academic_unit_id": unit_id,
            "residential_hall_id": hall_id,
            "data_source": _source(v["data_source"]),
            "is_synthetic": v["data_source"] == DataSource.SYNTHETIC_SEED.value,
            "synthetic_dataset": _dataset(v["data_source"] == DataSource.SYNTHETIC_SEED.value),
            "institution_id": admin.institution_id,
            **_provenance(v),
        }
        lat: float | None = v.get("latitude")
        lon: float | None = v.get("longitude")
        target_coords = (lat, lon) if lat is not None and lon is not None else None
        existing = areas.get(slug)
        if existing is None:

            def create(
                _batch: uuid.UUID,
                slug: str = slug,
                d: dict[str, Any] = desired,
                c: tuple[float, float] | None = target_coords,
            ) -> None:
                area = CampusArea(slug=slug, **d)
                if c:
                    area.centroid = catalog.point(*c)
                db.add(area)
                db.flush()

            plans.append(RowPlan(line, slug, "create", create))
        elif _changed(existing, desired) or coords.get(slug) != target_coords:

            def update(
                _batch: uuid.UUID,
                area: CampusArea = existing,
                d: dict[str, Any] = desired,
                c: tuple[float, float] | None = target_coords,
            ) -> None:
                _set(area, d)
                area.centroid = catalog.point(*c) if c else None
                db.flush()

            plans.append(RowPlan(line, slug, "update", update))
        else:
            plans.append(RowPlan(line, slug, "unchanged"))
    return plans, issues


def _plan_places(
    db: Session, settings: Settings, parsed: ParsedFile, admin: User
) -> tuple[list[RowPlan], list[Issue]]:
    issues: list[Issue] = []
    plans: list[RowPlan] = []
    categories = {c.slug: c.id for c in db.execute(select(PlaceCategory)).scalars()}
    areas = {
        a.slug: a.id
        for a in db.execute(
            select(CampusArea).where(CampusArea.institution_id == admin.institution_id)
        ).scalars()
    }
    places = list(
        db.execute(
            select(FoodPlace).where(FoodPlace.institution_id == admin.institution_id)
        ).scalars()
    )
    by_ref = {p.external_ref: p for p in places if p.external_ref}
    by_name = {(p.name.casefold(), p.campus_area_id): p for p in places}
    coords = _coords(db, FoodPlace.location, FoodPlace.id)
    for row in parsed.rows:
        v, line, ref = row.values, row.line, str(row.values.get("place_ref") or "")
        problems: list[Issue] = []
        category_id = categories.get(v.get("category") or "")
        area_id = areas.get(v["area"]) if v.get("area") else None
        if v.get("category") and category_id is None:
            problems.append(Issue(line, "category", f"Unknown category '{v['category']}'."))
        if v.get("area") and area_id is None:
            problems.append(
                Issue(line, "area", f"Unknown area '{v['area']}' (import areas first).")
            )
        if not _in_bounds(settings, v.get("latitude"), v.get("longitude")):
            problems.append(_bounds_issue(settings, line))
        existing = by_ref.get(ref) if ref else None
        if existing is not None and existing.archived_at is not None:
            problems.append(Issue(line, "place_ref", "This place is archived; restore it first."))
        if existing is None and v.get("name"):
            duplicate = by_name.get((str(v["name"]).casefold(), area_id))
            if duplicate is not None:
                problems.append(
                    Issue(
                        line,
                        "name",
                        f"Possible duplicate of existing place '{duplicate.name}' (slug "
                        f"{duplicate.slug}, ref {duplicate.external_ref or 'none'}). "
                        "If it is the same "
                        "place, set its external reference to this place_ref and re-import.",
                    )
                )
        if problems or not row.ok:
            issues += problems
            plans.append(RowPlan(line, ref, "error"))
            continue
        source = _source(v["data_source"])
        desired = {
            "name": v["name"],
            "category_id": category_id,
            "campus_area_id": area_id,
            "address_text": v.get("address"),
            "opening_hours_note": v.get("opening_hours"),
            "contact_phone": v.get("contact_phone"),
            "status": v["operational_status"],
            "description": v.get("description"),
            "data_source": source,
            "source_note": v.get("source_note"),
            "is_synthetic": source == DataSource.SYNTHETIC_SEED,
            "synthetic_dataset": _dataset(source == DataSource.SYNTHETIC_SEED),
            "institution_id": admin.institution_id,
            **_provenance(v),
        }
        lat: float | None = v.get("latitude")
        lon: float | None = v.get("longitude")
        target_coords = (lat, lon) if lat is not None and lon is not None else None
        collected: datetime = v["collected_at"]
        wants_verify = bool(v["verified"])
        wants_publish = bool(v["publish"])

        def finish(
            place: FoodPlace,
            batch: uuid.UUID,
            c: tuple[float, float] | None,
            verify: bool,
            publish: bool,
            collected: datetime,
        ) -> None:
            place.location = catalog.point(*c) if c else None
            place.import_batch_id = batch
            if publish and place.published_at is None:
                place.published_at = catalog.now()
            # verified=no never un-verifies: absence of a check is not evidence against.
            if verify and (place.last_verified_at is None or place.last_verified_at < collected):
                place.verification_status = RecordVerificationStatus.VERIFIED
                place.last_verified_at = collected
                place.last_verified_by_id = admin.id
            place.updated_at = catalog.now()
            db.flush()

        if existing is None:

            def create(
                batch: uuid.UUID,
                ref: str = ref,
                d: dict[str, Any] = desired,
                c: tuple[float, float] | None = target_coords,
                verify: bool = wants_verify,
                publish: bool = wants_publish,
                collected: datetime = collected,
            ) -> None:
                place = FoodPlace(
                    external_ref=ref,
                    slug=catalog.unique_slug(db, catalog.slugify(d["name"])),
                    created_by_id=admin.id,
                    **d,
                )
                db.add(place)
                db.flush()
                finish(place, batch, c, verify, publish, collected)

            plans.append(RowPlan(line, ref, "create", create))
            continue
        needs_verify = wants_verify and (
            existing.last_verified_at is None or existing.last_verified_at < collected
        )
        needs_publish = wants_publish and existing.published_at is None
        if (
            _changed(existing, desired)
            or coords.get(existing.id) != target_coords
            or needs_verify
            or needs_publish
        ):

            def update(
                batch: uuid.UUID,
                place: FoodPlace = existing,
                d: dict[str, Any] = desired,
                c: tuple[float, float] | None = target_coords,
                verify: bool = wants_verify,
                publish: bool = wants_publish,
                collected: datetime = collected,
            ) -> None:
                _set(place, d)
                finish(place, batch, c, verify, publish, collected)

            plans.append(RowPlan(line, ref, "update", update))
        else:
            plans.append(RowPlan(line, ref, "unchanged"))
    return plans, issues


def _plan_menu(
    db: Session, settings: Settings, parsed: ParsedFile, admin: User
) -> tuple[list[RowPlan], list[Issue]]:
    issues: list[Issue] = []
    plans: list[RowPlan] = []
    places = {
        p.external_ref: p
        for p in db.execute(
            select(FoodPlace).where(
                FoodPlace.external_ref.is_not(None),
                FoodPlace.institution_id == admin.institution_id,
            )
        ).scalars()
    }
    meal = {m.slug: m.id for m in db.execute(select(MealCategory)).scalars()}
    items = list(db.execute(select(MenuItem)).scalars())
    by_key = {(i.place_id, i.external_ref): i for i in items if i.external_ref}
    by_name = {(i.place_id, i.name.casefold()): i for i in items}
    new_names: dict[tuple[uuid.UUID, str], int] = {}
    for row in parsed.rows:
        v, line = row.values, row.line
        key = f"{v.get('place_ref')}/{v.get('item_ref')}"
        problems: list[Issue] = []
        place = places.get(v.get("place_ref") or "")
        if row.ok and place is None:
            problems.append(
                Issue(line, "place_ref", "Unknown place_ref (import food places first).")
            )
        elif place is not None and place.archived_at is not None:
            problems.append(Issue(line, "place_ref", "The place is archived; restore it first."))
        meal_id = meal.get(v["meal_category"]) if v.get("meal_category") else None
        if v.get("meal_category") and meal_id is None:
            problems.append(
                Issue(line, "meal_category", f"Unknown meal category '{v['meal_category']}'.")
            )
        existing = by_key.get((place.id, v["item_ref"])) if place and v.get("item_ref") else None
        if place is not None and existing is None and v.get("item_name"):
            name_key = (place.id, str(v["item_name"]).casefold())
            clash = by_name.get(name_key)
            if clash is not None:
                problems.append(
                    Issue(
                        line,
                        "item_name",
                        f"The place already has '{clash.name}' "
                        f"(ref {clash.external_ref or 'none'}); "
                        "use the same item_ref to update it.",
                    )
                )
            elif name_key in new_names:
                problems.append(
                    Issue(
                        line,
                        "item_name",
                        f"Same item name already added in row {new_names[name_key]}.",
                    )
                )
            else:
                new_names[name_key] = line
        if problems or not row.ok or place is None:
            issues += problems
            plans.append(RowPlan(line, key, "error"))
            continue
        source = _source(v["data_source"])
        desired = {
            "name": v["item_name"],
            "meal_category_id": meal_id,
            "description": v.get("description"),
            "is_available": v["available"],
            "is_vegetarian": v.get("is_vegetarian"),
            "dietary_notes": v.get("dietary_notes"),
            "dietary_info_source": _source(v["dietary_source"])
            if v.get("dietary_source")
            else None,
            "data_source": source,
            "is_synthetic": source == DataSource.SYNTHETIC_SEED,
        }
        price, observed = v.get("price_bdt"), v.get("price_observed_at")
        # A price seen in person by the team counts as verified; other sources stay unverified.
        verified = source == DataSource.FIELD_SURVEY
        new_price = price is not None and (
            existing is None
            or db.execute(
                select(MenuItemPriceHistory.id).where(
                    MenuItemPriceHistory.menu_item_id == existing.id,
                    MenuItemPriceHistory.observed_at == observed,
                    MenuItemPriceHistory.price_bdt == price,
                )
            ).first()
            is None
        )

        def add_price(
            item: MenuItem,
            batch: uuid.UUID,
            price: int | None = price,
            observed: datetime | None = observed,
            source: DataSource = source,
            verified: bool = verified,
        ) -> None:
            if price is not None and observed is not None:
                catalog.record_price(
                    db,
                    item,
                    price_bdt=price,
                    observed_at=observed,
                    data_source=source,
                    verified=verified,
                    verified_by=admin.id if verified else None,
                    reported_by=admin.id,
                    import_batch_id=batch,
                )

        if existing is None:

            def create(
                batch: uuid.UUID,
                place: FoodPlace = place,
                ref: str = v["item_ref"],
                d: dict[str, Any] = desired,
                price_fn: Callable[[MenuItem, uuid.UUID], None] = add_price,
            ) -> None:
                item = MenuItem(place_id=place.id, external_ref=ref, import_batch_id=batch, **d)
                db.add(item)
                db.flush()
                price_fn(item, batch)

            plans.append(RowPlan(line, key, "create", create))
        elif _changed(existing, desired) or new_price:

            def update(
                batch: uuid.UUID,
                item: MenuItem = existing,
                d: dict[str, Any] = desired,
                price_fn: Callable[[MenuItem, uuid.UUID], None] = add_price,
            ) -> None:
                _set(item, d)
                item.import_batch_id = batch
                item.updated_at = catalog.now()
                db.flush()
                price_fn(item, batch)

            plans.append(RowPlan(line, key, "update", update))
        else:
            plans.append(RowPlan(line, key, "unchanged"))
    return plans, issues


_OBS_FIELDS = (
    "observed_at",
    "collector_code",
    "hygiene_rating",
    "environment_rating",
    "handwashing_available",
    "drinking_water_visible",
    "seating_available",
    "shaded_or_indoor",
    "notes",
)


def _plan_observations(
    db: Session, settings: Settings, parsed: ParsedFile, admin: User
) -> tuple[list[RowPlan], list[Issue]]:
    issues: list[Issue] = []
    plans: list[RowPlan] = []
    places = {
        p.external_ref: p
        for p in db.execute(
            select(FoodPlace).where(
                FoodPlace.external_ref.is_not(None),
                FoodPlace.institution_id == admin.institution_id,
            )
        ).scalars()
    }
    existing = {
        o.external_ref: o
        for o in db.execute(
            select(FieldObservation).where(FieldObservation.external_ref.is_not(None))
        ).scalars()
    }
    for row in parsed.rows:
        v, line, ref = row.values, row.line, str(row.values.get("observation_ref") or "")
        problems: list[Issue] = []
        place = places.get(v.get("place_ref") or "")
        if row.ok and place is None:
            problems.append(
                Issue(line, "place_ref", "Unknown place_ref (import food places first).")
            )
        current = existing.get(ref) if ref else None
        source = _source(v["data_source"]) if v.get("data_source") else None
        desired = {name: v.get(name) for name in _OBS_FIELDS}
        if (
            current is not None
            and row.ok
            and (
                _changed(current, desired)
                or (place is not None and current.place_id != place.id)
                or current.data_source != source
            )
        ):
            problems.append(
                Issue(
                    line,
                    "observation_ref",
                    "Observations are immutable; use a new observation_ref.",
                )
            )
        if problems or not row.ok or place is None or source is None:
            issues += problems
            plans.append(RowPlan(line, ref, "error"))
            continue
        if current is not None:
            plans.append(RowPlan(line, ref, "unchanged"))
            continue

        def create(
            batch: uuid.UUID,
            place: FoodPlace = place,
            ref: str = ref,
            d: dict[str, Any] = desired,
            source: DataSource = source,
        ) -> None:
            db.add(
                FieldObservation(
                    place_id=place.id,
                    external_ref=ref,
                    recorded_by_id=admin.id,
                    data_source=source,
                    is_synthetic=source == DataSource.SYNTHETIC_SEED,
                    import_batch_id=batch,
                    **d,
                )
            )
            db.flush()

        plans.append(RowPlan(line, ref, "create", create))
    return plans, issues


PLANNERS = {
    ImportKind.CAMPUS_AREAS: _plan_areas,
    ImportKind.FOOD_PLACES: _plan_places,
    ImportKind.MENU_ITEMS: _plan_menu,
    ImportKind.FIELD_OBSERVATIONS: _plan_observations,
}


# ---- entry points ------------------------------------------------------------------------


def _report(
    parsed: ParsedFile,
    filename: str,
    plans: list[RowPlan],
    issues: list[Issue],
    *,
    committed: bool,
    already_imported: bool,
    batch_id: uuid.UUID | None,
) -> ImportReport:
    all_issues = sorted(parsed.issues + issues, key=lambda i: (i.row or 0, i.column or ""))
    counts = {
        a: sum(1 for p in plans if p.action == a)
        for a in ("create", "update", "unchanged", "error")
    }
    return ImportReport(
        kind=parsed.kind,
        filename=filename,
        sha256=parsed.sha256,
        row_count=len(parsed.rows),
        valid=not any(i.severity == "error" for i in all_issues),
        committed=committed,
        already_imported=already_imported,
        is_synthetic=parsed.is_synthetic,
        batch_id=batch_id,
        counts=counts,
        issues=[ImportIssueOut(**i.__dict__) for i in all_issues[:MAX_REPORTED_ISSUES]],
        issues_truncated=len(all_issues) > MAX_REPORTED_ISSUES,
        rows=[
            ImportRowOut(line=p.line, key=p.key, action=p.action) for p in plans[:MAX_REPORTED_ROWS]
        ],
        rows_truncated=len(plans) > MAX_REPORTED_ROWS,
    )


def _analyse(
    db: Session, settings: Settings, admin: User, kind: ImportKind, content: str
) -> tuple[ParsedFile, list[RowPlan], list[Issue], ImportBatch | None]:
    parsed = parse_file(
        kind, content, max_bytes=settings.import_max_bytes, max_rows=settings.import_max_rows
    )
    previous = db.execute(
        select(ImportBatch).where(ImportBatch.content_sha256 == parsed.sha256)
    ).scalar_one_or_none()
    if not parsed.rows or previous is not None:
        return parsed, [], [], previous
    plans, issues = PLANNERS[kind](db, settings, parsed, admin)
    return parsed, plans, issues, None


def preview_import(
    db: Session, settings: Settings, admin: User, kind: ImportKind, filename: str, content: str
) -> ImportReport:
    """Validate and plan without writing anything."""
    parsed, plans, issues, previous = _analyse(db, settings, admin, kind, content)
    return _report(
        parsed,
        filename,
        plans,
        issues,
        committed=False,
        already_imported=previous is not None,
        batch_id=previous.id if previous else None,
    )


def commit_import(
    db: Session, settings: Settings, admin: User, kind: ImportKind, filename: str, content: str
) -> ImportReport:
    """All-or-nothing import. The caller commits the transaction (or rolls back on error)."""
    parsed, plans, issues, previous = _analyse(db, settings, admin, kind, content)
    if previous is not None:
        return _report(
            parsed,
            filename,
            plans,
            issues,
            committed=False,
            already_imported=True,
            batch_id=previous.id,
        )
    report = _report(
        parsed, filename, plans, issues, committed=False, already_imported=False, batch_id=None
    )
    if not report.valid or not plans:
        raise ImportRejectedError(
            "The file has errors; nothing was imported. Fix the listed rows and try again.",
            details=report.model_dump(mode="json"),
        )
    batch = ImportBatch(
        kind=kind,
        filename=filename,
        content_sha256=parsed.sha256,
        raw_content=content,
        row_count=0,
        created_count=0,
        updated_count=0,
        unchanged_count=0,
        summary={},
        imported_by_id=admin.id,
    )
    db.add(batch)
    db.flush()
    for plan in plans:
        if plan.apply is not None:
            plan.apply(batch.id)
    batch.row_count = len(plans)
    batch.created_count = report.counts["create"]
    batch.updated_count = report.counts["update"]
    batch.unchanged_count = report.counts["unchanged"]
    batch.summary = {
        "counts": report.counts,
        "is_synthetic": parsed.is_synthetic,
        "spec_columns": list(SPECS[kind].column_names),
    }
    record_audit(
        db,
        "import.committed",
        actor_id=admin.id,
        target_type="import_batch",
        target_id=batch.id,
        details={
            "kind": kind.value,
            "rows": len(plans),
            "counts": report.counts,
            "sha256": parsed.sha256,
        },
    )
    db.flush()
    return report.model_copy(update={"committed": True, "batch_id": batch.id})


class ImportBatchOut(BaseModel):
    id: uuid.UUID
    kind: ImportKind
    filename: str
    sha256: str
    row_count: int
    created_count: int
    updated_count: int
    unchanged_count: int
    is_synthetic: bool
    imported_by_email: str | None
    committed_at: datetime


def list_batches(db: Session, *, limit: int, offset: int) -> tuple[list[ImportBatchOut], int]:
    total = db.execute(select(func.count()).select_from(ImportBatch)).scalar_one()
    rows = db.execute(
        select(ImportBatch, User.email)
        .outerjoin(User, User.id == ImportBatch.imported_by_id)
        .order_by(ImportBatch.committed_at.desc(), ImportBatch.id)
        .limit(limit)
        .offset(offset)
    ).all()
    return [
        ImportBatchOut(
            id=b.id,
            kind=b.kind,
            filename=b.filename,
            sha256=b.content_sha256,
            row_count=b.row_count,
            created_count=b.created_count,
            updated_count=b.updated_count,
            unchanged_count=b.unchanged_count,
            is_synthetic=bool(b.summary.get("is_synthetic")),
            imported_by_email=email,
            committed_at=b.committed_at,
        )
        for b, email in rows
    ], int(total)
