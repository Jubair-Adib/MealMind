"""Idempotent development seed: explicitly SYNTHETIC reference data and test accounts.

    uv run python -m mealmind_api.seed            # uses DATABASE_URL
    uv run python -m mealmind_api.seed --reset-passwords

Rules (CLAUDE.md): every row is marked `is_synthetic` / `data_source=synthetic_seed` and
labelled "[DEV]"; no real departments, halls, students, survey responses, places or reviews
are created; no account is marked email- or DU-verified; passwords come from the
SEED_ACCOUNT_PASSWORD environment variable (never hard-coded). Refuses to run in
staging/production.
"""

from __future__ import annotations

import argparse
import os
import sys
from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.orm import Session

import mealmind_api.db.models  # noqa: F401  (register every ORM model)
from mealmind_api.core.config import REPO_ROOT, Settings, get_settings
from mealmind_api.db.enums import (
    AcademicUnitKind,
    DataSource,
    ImportKind,
    SyntheticDataset,
    UserRole,
)
from mealmind_api.db.session import get_sessionmaker
from mealmind_api.modules.data_import.service import commit_import
from mealmind_api.modules.identity.models import User
from mealmind_api.modules.identity.security import hash_password, validate_password
from mealmind_api.modules.institutions.service import active_institution_id
from mealmind_api.modules.organization.models import AcademicUnit, ResidentialHall, StudentProfile

SEED_PASSWORD_ENV = "SEED_ACCOUNT_PASSWORD"  # noqa: S105 - name of an env var, not a secret

SYNTHETIC_UNITS: tuple[tuple[str, str, AcademicUnitKind, str], ...] = (
    ("[DEV] Synthetic Department A", "DEV-DA", AcademicUnitKind.DEPARTMENT, "[DEV] Faculty X"),
    ("[DEV] Synthetic Department B", "DEV-DB", AcademicUnitKind.DEPARTMENT, "[DEV] Faculty X"),
    ("[DEV] Synthetic Department C", "DEV-DC", AcademicUnitKind.DEPARTMENT, "[DEV] Faculty Y"),
    ("[DEV] Synthetic Institute D", "DEV-ID", AcademicUnitKind.INSTITUTE, "[DEV] Faculty Y"),
)
SYNTHETIC_HALLS: tuple[tuple[str, str], ...] = (
    ("[DEV] Synthetic Hall A", "DEV-HA"),
    ("[DEV] Synthetic Hall B", "DEV-HB"),
    ("[DEV] Synthetic Hall C", "DEV-HC"),
)


@dataclass(frozen=True)
class SeedAccount:
    email: str
    role: UserRole
    display_name: str


# `.test` is a reserved TLD (RFC 2606): these addresses can never belong to a real person.
SEED_ACCOUNTS: tuple[SeedAccount, ...] = (
    SeedAccount("dev-student@mealmind.test", UserRole.STUDENT, "[DEV] Synthetic Student"),
    SeedAccount("dev-moderator@mealmind.test", UserRole.MODERATOR, "[DEV] Synthetic Moderator"),
    SeedAccount("dev-admin@mealmind.test", UserRole.ADMIN, "[DEV] Synthetic Admin"),
)


# Synthetic catalogue fixtures, imported through the regular admin import pipeline (in order).
SYNTHETIC_FIXTURES: tuple[tuple[ImportKind, str], ...] = (
    (ImportKind.CAMPUS_AREAS, "synthetic_campus_areas.csv"),
    (ImportKind.FOOD_PLACES, "synthetic_food_places.csv"),
    (ImportKind.MENU_ITEMS, "synthetic_menu_items.csv"),
)


def seed_catalogue(db: Session, settings: Settings) -> list[str]:
    """Import data/synthetic fixtures as the synthetic admin. Idempotent (file hash + refs)."""
    admin = db.execute(select(User).where(User.email == "dev-admin@mealmind.test")).scalar_one()
    lines = []
    for kind, filename in SYNTHETIC_FIXTURES:
        content = (REPO_ROOT / "data" / "synthetic" / filename).read_text(encoding="utf-8")
        report = commit_import(db, settings, admin, kind, filename, content)
        if not report.is_synthetic:
            raise SystemExit(f"{filename} is not marked synthetic_seed; refusing to seed it.")
        db.commit()
        state = "already imported" if report.already_imported else f"imported {report.counts}"
        lines.append(f"{filename}: {state}")
    return lines


@dataclass
class SeedReport:
    created: int = 0
    updated: int = 0
    unchanged: int = 0


def seed(db: Session, settings: Settings, *, password: str, reset_passwords: bool) -> SeedReport:
    report = SeedReport()
    institution_id = active_institution_id(db, settings)
    dev = SyntheticDataset.DEV_FIXTURE
    for name, short, kind, faculty in SYNTHETIC_UNITS:
        unit = db.execute(
            select(AcademicUnit).where(AcademicUnit.name == name)
        ).scalar_one_or_none()
        if unit is None:
            db.add(
                AcademicUnit(
                    name=name,
                    short_name=short,
                    kind=kind,
                    faculty_name=faculty,
                    data_source=DataSource.SYNTHETIC_SEED,
                    is_synthetic=True,
                    synthetic_dataset=dev,
                    institution_id=institution_id,
                )
            )
            report.created += 1
        else:
            report.unchanged += 1
    for name, short in SYNTHETIC_HALLS:
        hall = db.execute(
            select(ResidentialHall).where(ResidentialHall.name == name)
        ).scalar_one_or_none()
        if hall is None:
            db.add(
                ResidentialHall(
                    name=name,
                    short_name=short,
                    data_source=DataSource.SYNTHETIC_SEED,
                    is_synthetic=True,
                    synthetic_dataset=dev,
                    institution_id=institution_id,
                )
            )
            report.created += 1
        else:
            report.unchanged += 1
    for account in SEED_ACCOUNTS:
        user = db.execute(select(User).where(User.email == account.email)).scalar_one_or_none()
        if user is None:
            user = User(
                email=account.email,
                password_hash=hash_password(password, settings),
                role=account.role,
                is_synthetic=True,
                synthetic_dataset=dev,
                institution_id=institution_id,
            )
            db.add(user)
            db.flush()
            db.add(
                StudentProfile(
                    user_id=user.id,
                    institution_id=institution_id,
                    display_name=account.display_name,
                )
            )
            report.created += 1
            continue
        if not user.is_synthetic:
            raise SystemExit(f"Refusing to modify non-synthetic account {account.email}")
        changed = False
        if user.role != account.role:
            user.role = account.role
            changed = True
        if reset_passwords:
            user.password_hash = hash_password(password, settings)
            changed = True
        report.updated += int(changed)
        report.unchanged += int(not changed)
    db.commit()
    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0] if __doc__ else None)
    parser.add_argument(
        "--reset-passwords",
        action="store_true",
        help="Reset existing seed accounts to SEED_ACCOUNT_PASSWORD",
    )
    args = parser.parse_args(argv)
    settings = get_settings()
    if not settings.is_dev_like:
        print(f"Refusing to seed synthetic data in '{settings.environment}'.", file=sys.stderr)
        return 2
    password = os.environ.get(SEED_PASSWORD_ENV, "")
    problems = validate_password(password, "", settings)
    if problems:
        print(
            f"{SEED_PASSWORD_ENV} is missing or too weak (run `make env`): " + " ".join(problems),
            file=sys.stderr,
        )
        return 2
    with get_sessionmaker()() as db:
        report = seed(db, settings, password=password, reset_passwords=args.reset_passwords)
        catalogue = seed_catalogue(db, settings)
    print(
        f"Synthetic seed complete: {report.created} created, {report.updated} updated, "
        f"{report.unchanged} unchanged. Accounts: "
        + ", ".join(a.email for a in SEED_ACCOUNTS)
        + f" (password: ${SEED_PASSWORD_ENV} in .env; not printed)."
    )
    for line in catalogue:
        print(f"Synthetic catalogue — {line}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
