"""Dataset CSV tools (nothing is written to the database).

    uv run python -m mealmind_api.modules.data_import validate --kind food_places path/to/file.csv
    uv run python -m mealmind_api.modules.data_import osm-food-places [--from-json saved.json]
    uv run python -m mealmind_api.modules.data_import import --kind food_places FILE \
        --admin-email ADMIN [--commit]

`validate` checks headers, types, ranges, cross-field rules and in-file duplicates. References
to existing records (place_ref, categories, areas) are checked by the admin import preview.
`osm-food-places` drafts a food_places.csv from OpenStreetMap for human review (see `osm.py`).
`import` runs the same preview/commit as Admin > Imports, as the given administrator (preview
only unless --commit; all-or-nothing and recorded in the import history and audit log).
Exit status: 0 = no errors, 1 = errors found, 2 = usage problem.
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
from pathlib import Path

from sqlalchemy import func, select, text

from mealmind_api.core.config import get_settings
from mealmind_api.db.enums import ImportKind
from mealmind_api.db.session import get_sessionmaker
from mealmind_api.modules.data_import import osm
from mealmind_api.modules.data_import.parsing import parse_file

REPO_ROOT = Path(__file__).resolve().parents[6]
OSM_RAW_DIR = REPO_ROOT / "data" / "raw" / "osm"
OSM_OUT_DIR = REPO_ROOT / "data" / "processed" / "osm"


def _real_areas() -> list[osm.Area]:
    """Real (non-synthetic) campus areas with a point, for the configured institution."""
    settings = get_settings()
    with get_sessionmaker()() as db:
        rows = db.execute(
            text(
                "SELECT a.slug, ST_Y(a.centroid::geometry), ST_X(a.centroid::geometry) "
                "FROM campus_areas a JOIN institutions i ON i.id = a.institution_id "
                "WHERE i.slug = :slug AND NOT a.is_synthetic AND a.centroid IS NOT NULL "
                "ORDER BY a.slug"
            ),
            {"slug": settings.institution_slug},
        ).all()
    return [osm.Area(slug, float(lat), float(lon)) for slug, lat, lon in rows]


def _osm_food_places(from_json: Path | None) -> int:
    if from_json is not None:
        data = json.loads(from_json.read_text(encoding="utf-8"))
    else:
        try:
            data = osm.fetch(osm.overpass_query())
        except (OSError, ValueError) as exc:  # URLError/HTTPError are OSErrors; bad JSON
            print(
                f"OpenStreetMap request failed ({exc}). The Overpass server may be busy: "
                "try again in a few minutes.",
                file=sys.stderr,
            )
            return 1
    draft = osm.to_rows(data, _real_areas())
    rows = draft.rows
    date = str(data.get("osm3s", {}).get("timestamp_osm_base", ""))[:10] or "undated"
    if from_json is None:
        OSM_RAW_DIR.mkdir(parents=True, exist_ok=True)
        raw = OSM_RAW_DIR / f"overpass_food_places_{date}.json"
        raw.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
        print(f"Saved the Overpass response to {raw.relative_to(REPO_ROOT)} (git-ignored).")
    OSM_OUT_DIR.mkdir(parents=True, exist_ok=True)
    out = OSM_OUT_DIR / f"food_places_osm_{date}.csv"
    content = osm.to_csv(rows)
    out.write_text(content, encoding="utf-8")
    settings = get_settings()
    parsed = parse_file(
        ImportKind.FOOD_PLACES,
        content,
        max_bytes=settings.import_max_bytes,
        max_rows=settings.import_max_rows,
    )
    by_category: dict[str, int] = {}
    for row in rows:
        by_category[row["category"]] = by_category.get(row["category"], 0) + 1
    print(
        f"Wrote {len(rows)} draft rows to {out.relative_to(REPO_ROOT)} (git-ignored): "
        + ", ".join(f"{k} {v}" for k, v in sorted(by_category.items()))
        + f". Validation: {len(parsed.errors)} error(s)."
    )
    for reason, count in draft.skipped.items():
        print(f"  skipped {count}: {reason}")
    if draft.not_du:
        print("  not DU halls (add an alias in osm.HALL_ALIASES if one is a DU hall):")
        for name in draft.not_du:
            print(f"    - {name}")
    print(
        "Review every row (publish=no, verified=no) before uploading it in Admin > Import. "
        f"Map data {osm.ODBL}."
    )
    return 1 if parsed.errors else 0


def _osm_apply_review(draft: Path, decisions_path: Path, default: str) -> int:
    with draft.open(encoding="utf-8", newline="") as fh:
        rows = list(csv.DictReader(fh))
    decisions = osm.read_decisions(decisions_path.read_text(encoding="utf-8"))
    unknown = sorted(set(decisions) - {r["place_ref"] for r in rows})
    if unknown:
        print(f"Decisions for refs not in the draft: {', '.join(unknown)}", file=sys.stderr)
        return 1
    reviewed = osm.apply_review(rows, decisions, default)
    out = draft.with_name(draft.stem + "_reviewed.csv")
    content = osm.to_csv(reviewed)
    out.write_text(content, encoding="utf-8")
    settings = get_settings()
    parsed = parse_file(
        ImportKind.FOOD_PLACES,
        content,
        max_bytes=settings.import_max_bytes,
        max_rows=settings.import_max_rows,
    )
    published = sum(r["publish"] == "yes" for r in reviewed)
    print(
        f"Wrote {out.name}: {len(reviewed)} rows ({published} to publish, "
        f"{len(reviewed) - published} unpublished), {len(rows) - len(reviewed)} excluded. "
        f"Validation: {len(parsed.errors)} error(s)."
    )
    return 1 if parsed.errors else 0


def _import(kind: ImportKind, path: Path, admin_email: str, commit: bool) -> int:
    import mealmind_api.db.models  # noqa: F401  (register every mapped table)
    from mealmind_api.core.errors import AppError
    from mealmind_api.db.enums import UserRole
    from mealmind_api.modules.data_import import service
    from mealmind_api.modules.identity.models import User

    if not path.is_file():
        print(f"File not found: {path}", file=sys.stderr)
        return 2
    settings = get_settings()
    content = path.read_text(encoding="utf-8")
    with get_sessionmaker()() as db:
        admin = db.execute(
            select(User).where(
                func.lower(User.email) == admin_email.lower(), User.role == UserRole.ADMIN
            )
        ).scalar_one_or_none()
        if admin is None:
            print(f"No administrator account with email {admin_email}.", file=sys.stderr)
            return 2
        try:
            if commit:
                report = service.commit_import(db, settings, admin, kind, path.name, content)
                db.commit()
            else:
                report = service.preview_import(db, settings, admin, kind, path.name, content)
        except AppError as exc:
            db.rollback()
            print(f"Import rejected: {exc}", file=sys.stderr)
            return 1
    if report.already_imported:
        state = "this exact file was already imported; nothing changed"
    elif report.committed:
        state = "imported"
    else:
        state = "preview only (add --commit / commit=1 to import)"
    print(f"{path.name}: {state}. Counts: {report.counts}")
    return 0 if report.valid else 1


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m mealmind_api.modules.data_import")
    sub = parser.add_subparsers(dest="command", required=True)
    validate = sub.add_parser("validate", help="Validate a CSV file against its template")
    validate.add_argument("--kind", required=True, choices=[k.value for k in ImportKind])
    validate.add_argument("file", type=Path)
    osm_cmd = sub.add_parser(
        "osm-food-places", help="Draft food_places.csv from OpenStreetMap for human review"
    )
    osm_cmd.add_argument(
        "--from-json", type=Path, help="Use a saved Overpass response instead of fetching"
    )
    review = sub.add_parser(
        "osm-apply-review", help="Apply a reviewer's decisions to an OSM draft (writes a new CSV)"
    )
    review.add_argument("draft", type=Path)
    review.add_argument("decisions", type=Path, help="CSV: place_ref,decision,area,note")
    review.add_argument("--default", default="keep_unpublished", choices=osm.REVIEW_DECISIONS)
    imp = sub.add_parser("import", help="Preview or commit a CSV import as an administrator")
    imp.add_argument("--kind", required=True, choices=[k.value for k in ImportKind])
    imp.add_argument("file", type=Path)
    imp.add_argument("--admin-email", required=True)
    imp.add_argument("--commit", action="store_true")
    args = parser.parse_args(argv)

    if args.command == "import":
        return _import(ImportKind(args.kind), args.file, args.admin_email, args.commit)
    if args.command == "osm-food-places":
        return _osm_food_places(args.from_json)
    if args.command == "osm-apply-review":
        return _osm_apply_review(args.draft, args.decisions, args.default)

    if not args.file.is_file():
        print(f"File not found: {args.file}", file=sys.stderr)
        return 2
    settings = get_settings()
    try:
        content = args.file.read_text(encoding="utf-8")
    except UnicodeDecodeError:
        print("The file is not UTF-8. Export it as 'CSV UTF-8'.", file=sys.stderr)
        return 1
    parsed = parse_file(
        ImportKind(args.kind),
        content,
        max_bytes=settings.import_max_bytes,
        max_rows=settings.import_max_rows,
    )
    for issue in parsed.issues:
        where = f"row {issue.row}" if issue.row else "file"
        column = f" [{issue.column}]" if issue.column else ""
        print(f"{issue.severity.upper():7} {where}{column}: {issue.message}")
    errors = len(parsed.errors)
    print(
        f"\n{args.file.name}: {len(parsed.rows)} data rows, {errors} error(s), "
        f"{len(parsed.issues) - errors} warning(s); sha256 {parsed.sha256[:12]}…"
        + (" [synthetic]" if parsed.is_synthetic else "")
    )
    return 1 if errors else 0


if __name__ == "__main__":
    raise SystemExit(main())
