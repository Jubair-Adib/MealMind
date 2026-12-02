"""Structural CSV validation (no database). Used by the API preview/commit and the CLI."""

from __future__ import annotations

import csv
import hashlib
import io
import re
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta
from typing import Any, Literal
from zoneinfo import ZoneInfo

from mealmind_api.db.enums import DataSource, ImportKind
from mealmind_api.modules.catalog.models import MAX_PRICE_BDT
from mealmind_api.modules.data_import.spec import ACCURACY_WARNING_M, SPECS, Column
from mealmind_api.schemas.text import check_line, check_text

DHAKA = ZoneInfo("Asia/Dhaka")
_SLUG = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")
_REF = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")
_PHONE = re.compile(r"^[0-9+() -]{6,32}$")
_COLLECTOR = re.compile(r"^[A-Za-z0-9_-]{1,32}$")
_TRUE = {"yes", "y", "true", "1"}
_FALSE = {"no", "n", "false", "0"}
VERIFIABLE_SOURCES = {DataSource.FIELD_SURVEY.value, DataSource.OWNER_SUBMITTED.value}
MAX_REPORTED_ISSUES = 500

Severity = Literal["error", "warning"]


@dataclass(frozen=True)
class Issue:
    row: int | None  # CSV line number (header = 1); None for file-level issues
    column: str | None
    message: str
    severity: Severity = "error"


@dataclass
class ParsedRow:
    line: int
    values: dict[str, Any]
    ok: bool = True

    def key(self, columns: tuple[str, ...]) -> tuple[Any, ...]:
        return tuple(self.values.get(c) for c in columns)


@dataclass
class ParsedFile:
    kind: ImportKind
    sha256: str
    rows: list[ParsedRow] = field(default_factory=list)
    issues: list[Issue] = field(default_factory=list)

    @property
    def errors(self) -> list[Issue]:
        return [i for i in self.issues if i.severity == "error"]

    @property
    def valid(self) -> bool:
        return not self.errors

    @property
    def is_synthetic(self) -> bool:
        return bool(self.rows) and all(
            r.values.get("data_source") == DataSource.SYNTHETIC_SEED.value for r in self.rows
        )


def content_sha256(content: str) -> str:
    return hashlib.sha256(content.encode("utf-8")).hexdigest()


def parse_datetime(raw: str, now: datetime | None = None) -> datetime:
    """YYYY-MM-DD (start of day, Asia/Dhaka) or ISO 8601; naive times are Asia/Dhaka."""
    now = now or datetime.now(UTC)
    raw = raw.strip()
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}", raw):
        value = datetime.combine(date.fromisoformat(raw), datetime.min.time(), tzinfo=DHAKA)
    else:
        value = datetime.fromisoformat(raw.replace("Z", "+00:00"))
        if value.tzinfo is None:
            value = value.replace(tzinfo=DHAKA)
    if value > now + timedelta(minutes=5):
        raise ValueError("is in the future")
    if value.year < 2020:
        raise ValueError("is implausibly old (before 2020)")
    return value.astimezone(UTC)


def parse_cell(col: Column, raw: str) -> Any:
    """Return the typed value (None for empty) or raise ValueError with a readable message."""
    value = raw.strip()
    if value == "":
        if col.required:
            raise ValueError("is required")
        return None
    if col.max_length is not None and len(value) > col.max_length:
        raise ValueError(f"is longer than {col.max_length} characters")
    match col.type:
        case "line":
            return check_line(value)
        case "text":
            return check_text(value)
        case "slug":
            if not _SLUG.fullmatch(value):
                raise ValueError("must be lowercase letters/digits separated by hyphens")
            return value
        case "ref":
            if not _REF.fullmatch(value):
                raise ValueError("must be 1-64 letters, digits, '.', '_' or '-'")
            return value
        case "short_name":
            return check_line(value)
        case "price":
            if not re.fullmatch(r"\d+", value):
                raise ValueError("must be a whole number of taka (no decimals, symbols or commas)")
            price = int(value)
            if not 1 <= price <= MAX_PRICE_BDT:
                raise ValueError(f"must be between 1 and {MAX_PRICE_BDT}")
            return price
        case "accuracy":
            if not re.fullmatch(r"\d+", value) or not 1 <= int(value) <= 500:
                raise ValueError("must be a whole number of meters from 1 to 500")
            return int(value)
        case "rating":
            if value not in {"1", "2", "3", "4", "5"}:
                raise ValueError("must be an integer from 1 to 5")
            return int(value)
        case "latitude" | "longitude":
            try:
                number = float(value)
            except ValueError:
                raise ValueError("must be a decimal number") from None
            limit = 90 if col.type == "latitude" else 180
            if not -limit <= number <= limit:
                raise ValueError(f"must be between -{limit} and {limit}")
            return round(number, 7)
        case "bool":
            lowered = value.lower()
            if lowered in _TRUE:
                return True
            if lowered in _FALSE:
                return False
            raise ValueError("must be yes or no")
        case "datetime":
            try:
                return parse_datetime(value)
            except ValueError as exc:
                raise ValueError(f"is not a valid date/time ({exc})") from None
        case "enum":
            if value not in col.choices:
                raise ValueError("must be one of: " + ", ".join(col.choices))
            return value
        case "phone":
            if not _PHONE.fullmatch(value):
                raise ValueError("may contain only digits, spaces, +, (, ), -")
            return value
        case "collector":
            if not _COLLECTOR.fullmatch(value):
                raise ValueError("must be 1-32 letters, digits, '_' or '-' (a code, not a name)")
            return value
    raise ValueError("has an unsupported type")  # pragma: no cover


def _cross_field(kind: ImportKind, v: dict[str, Any]) -> list[tuple[str | None, str]]:
    problems: list[tuple[str | None, str]] = []
    if "latitude" in v and (v.get("latitude") is None) != (v.get("longitude") is None):
        problems.append(("latitude", "latitude and longitude must both be filled or both empty"))
    if "coordinate_method" in v:
        has_coords = v.get("latitude") is not None
        method = v.get("coordinate_method")
        synthetic = v.get("data_source") == DataSource.SYNTHETIC_SEED.value
        if has_coords and not method:
            problems.append(("coordinate_method", "is required when coordinates are given"))
        if not has_coords and (method or v.get("coordinate_accuracy_m") is not None):
            problems.append(("coordinate_method", "given without latitude/longitude"))
        if method == "synthetic" and not synthetic:
            problems.append(
                ("coordinate_method", "synthetic is only allowed for synthetic_seed rows")
            )
        if synthetic and has_coords and method and method != "synthetic":
            problems.append(
                ("coordinate_method", "synthetic_seed rows must use coordinate_method=synthetic")
            )
    if (
        kind == ImportKind.FOOD_PLACES
        and v.get("verified")
        and (v.get("data_source") not in VERIFIABLE_SOURCES)
    ):
        problems.append(
            ("verified", "verified=yes requires data_source field_survey or owner_submitted")
        )
    if kind == ImportKind.MENU_ITEMS:
        if v.get("price_bdt") is not None and v.get("price_observed_at") is None:
            problems.append(("price_observed_at", "is required when price_bdt is set"))
        if v.get("price_bdt") is None and v.get("price_observed_at") is not None:
            problems.append(("price_bdt", "price_observed_at given without a price"))
        if (v.get("is_vegetarian") is not None or v.get("dietary_notes")) and not v.get(
            "dietary_source"
        ):
            problems.append(("dietary_source", "is required when dietary information is given"))
    if kind == ImportKind.FIELD_OBSERVATIONS:
        observed = (
            "hygiene_rating",
            "environment_rating",
            "handwashing_available",
            "drinking_water_visible",
            "seating_available",
            "shaded_or_indoor",
        )
        if all(v.get(c) is None for c in observed):
            problems.append((None, "record at least one observation value"))
    return problems


def parse_file(kind: ImportKind, content: str, *, max_bytes: int, max_rows: int) -> ParsedFile:
    spec = SPECS[kind]
    parsed = ParsedFile(kind=kind, sha256=content_sha256(content))
    size = len(content.encode("utf-8"))
    if size > max_bytes:
        parsed.issues.append(Issue(None, None, f"File is {size} bytes; the limit is {max_bytes}."))
        return parsed
    if "\x00" in content:
        parsed.issues.append(Issue(None, None, "File contains NUL bytes; save it as UTF-8 CSV."))
        return parsed
    text = content.removeprefix("﻿")
    try:
        records = list(csv.reader(io.StringIO(text, newline="")))
    except csv.Error as exc:
        parsed.issues.append(Issue(None, None, f"Malformed CSV: {exc}"))
        return parsed
    if not records or not any(cell.strip() for cell in records[0]):
        parsed.issues.append(
            Issue(None, None, "The file is empty; the first row must be the header.")
        )
        return parsed

    header = [h.strip().lower() for h in records[0]]
    known = set(spec.column_names)
    seen: set[str] = set()
    for name in header:
        if name in seen:
            parsed.issues.append(Issue(1, name, "Duplicate column in header."))
        seen.add(name)
        if name not in known:
            parsed.issues.append(Issue(1, name, "Unknown column (check the template)."))
    for col in spec.columns:
        if col.required and col.name not in seen:
            parsed.issues.append(Issue(1, col.name, "Required column is missing."))
    if parsed.issues:
        return parsed

    data_rows = [(i + 2, r) for i, r in enumerate(records[1:]) if any(c.strip() for c in r)]
    if len(data_rows) > max_rows:
        parsed.issues.append(Issue(None, None, f"{len(data_rows)} rows; the limit is {max_rows}."))
        return parsed
    if not data_rows:
        parsed.issues.append(Issue(None, None, "The file has a header but no data rows."))
        return parsed

    columns = {c.name: c for c in spec.columns}
    for line, record in data_rows:
        row = ParsedRow(line=line, values={})
        if len(record) != len(header):
            parsed.issues.append(
                Issue(line, None, f"Expected {len(header)} fields, found {len(record)}.")
            )
            row.ok = False
            parsed.rows.append(row)
            continue
        cells = dict(zip(header, record, strict=True))
        for name, col in columns.items():
            try:
                row.values[name] = parse_cell(col, cells.get(name, ""))
            except ValueError as exc:
                parsed.issues.append(Issue(line, name, f"{name} {exc}."))
                row.ok = False
        for column, message in _cross_field(kind, row.values):
            parsed.issues.append(Issue(line, column, message))
            row.ok = False
        accuracy = row.values.get("coordinate_accuracy_m")
        if accuracy is not None and accuracy > ACCURACY_WARNING_M:
            parsed.issues.append(
                Issue(
                    line,
                    "coordinate_accuracy_m",
                    f"GPS accuracy {accuracy} m is poor; consider re-measuring at the entrance.",
                    "warning",
                )
            )
        parsed.rows.append(row)

    # Duplicate keys inside the file.
    by_key: dict[tuple[Any, ...], list[int]] = defaultdict(list)
    for row in parsed.rows:
        if row.ok:
            by_key[row.key(spec.key)].append(row.line)
    for key, lines in by_key.items():
        if len(lines) > 1:
            for line in lines:
                parsed.issues.append(
                    Issue(
                        line,
                        spec.key[-1],
                        f"Duplicate {'/'.join(spec.key)} {'/'.join(map(str, key))} "
                        f"(rows {', '.join(map(str, lines))}).",
                    )
                )
    if kind == ImportKind.FOOD_PLACES:
        by_name: dict[tuple[str, Any], list[int]] = defaultdict(list)
        for row in parsed.rows:
            if row.ok:
                by_name[(str(row.values["name"]).casefold(), row.values.get("area"))].append(
                    row.line
                )
        for (name, area), lines in by_name.items():
            if len(lines) > 1:
                for line in lines:
                    parsed.issues.append(
                        Issue(
                            line,
                            "name",
                            f"Possible duplicate: '{name}' appears in rows "
                            f"{', '.join(map(str, lines))}"
                            f" for area {area or '(none)'}.",
                        )
                    )

    sources = {r.values.get("data_source") for r in parsed.rows if r.ok}
    if DataSource.SYNTHETIC_SEED.value in sources and len(sources) > 1:
        parsed.issues.append(
            Issue(
                None,
                "data_source",
                "Synthetic rows (synthetic_seed) must not be mixed with real data in one file.",
            )
        )
    parsed.issues.sort(key=lambda i: (i.row or 0, i.column or ""))
    return parsed
