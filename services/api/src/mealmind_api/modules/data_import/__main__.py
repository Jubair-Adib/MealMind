"""Offline structural validation of a dataset CSV (no database, nothing written).

    uv run python -m mealmind_api.modules.data_import validate --kind food_places path/to/file.csv

Checks headers, types, ranges, cross-field rules and in-file duplicates. References to
existing records (place_ref, categories, areas) are checked by the admin import preview.
Exit status: 0 = no errors, 1 = errors found, 2 = usage problem.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from mealmind_api.core.config import get_settings
from mealmind_api.db.enums import ImportKind
from mealmind_api.modules.data_import.parsing import parse_file


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m mealmind_api.modules.data_import")
    sub = parser.add_subparsers(dest="command", required=True)
    validate = sub.add_parser("validate", help="Validate a CSV file against its template")
    validate.add_argument("--kind", required=True, choices=[k.value for k in ImportKind])
    validate.add_argument("file", type=Path)
    args = parser.parse_args(argv)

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
