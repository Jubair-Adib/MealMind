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
import uuid
from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.orm import Session

import mealmind_api.db.models  # noqa: F401  (register every ORM model)
from mealmind_api.core.config import REPO_ROOT, Settings, get_settings
from mealmind_api.db.enums import (
    AcademicUnitKind,
    DataSource,
    DuVerificationStatus,
    ImportKind,
    Residency,
    SyntheticDataset,
    UserRole,
)
from mealmind_api.db.session import get_sessionmaker
from mealmind_api.modules.canteen_demand.models import CanteenManagerAssignment
from mealmind_api.modules.catalog.models import FoodPlace, MenuItem
from mealmind_api.modules.data_import.service import commit_import
from mealmind_api.modules.engagement.models import Review
from mealmind_api.modules.engagement.service import recalculate_summary
from mealmind_api.modules.identity.models import User
from mealmind_api.modules.identity.security import hash_password, validate_password
from mealmind_api.modules.institutions.service import active_institution_id
from mealmind_api.modules.nutrition.models import MenuItemNutrition
from mealmind_api.modules.nutrition.synthetic import synthetic_nutrition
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
    SeedAccount(
        "dev-manager@mealmind.test", UserRole.CANTEEN_MANAGER, "[DEV] Synthetic Canteen Manager"
    ),
)
# Canteens the synthetic canteen manager runs (food place external_ref from the fixtures).
SEED_MANAGER_PLACES: tuple[tuple[str, str], ...] = (("dev-manager@mealmind.test", "DEV-FP-01"),)


# Synthetic catalogue fixtures, imported through the regular admin import pipeline (in order).
SYNTHETIC_FIXTURES: tuple[tuple[ImportKind, str], ...] = (
    (ImportKind.CAMPUS_AREAS, "synthetic_campus_areas.csv"),
    (ImportKind.FOOD_PLACES, "synthetic_food_places.csv"),
    (ImportKind.MENU_ITEMS, "synthetic_menu_items.csv"),
)


def seed_manager_assignments(db: Session) -> list[str]:
    """Assign the synthetic canteen manager to its fixture canteen. Idempotent."""
    lines = []
    for email, ref in SEED_MANAGER_PLACES:
        user = db.execute(select(User).where(User.email == email)).scalar_one()
        place = db.execute(select(FoodPlace).where(FoodPlace.external_ref == ref)).scalar_one()
        if not (user.is_synthetic and place.is_synthetic):
            raise SystemExit(f"Refusing to assign {email} to non-synthetic place {ref}.")
        if db.get(CanteenManagerAssignment, (user.id, place.id)) is None:
            db.add(
                CanteenManagerAssignment(
                    user_id=user.id,
                    place_id=place.id,
                    institution_id=place.institution_id,
                    is_synthetic=True,
                    synthetic_dataset=SyntheticDataset.DEV_FIXTURE,
                )
            )
            lines.append(f"{email} manages {place.name}")
    db.commit()
    return lines


def seed_nutrition(db: Session) -> list[str]:
    """Synthetic nutrition values for the [DEV] fixture menu items. Idempotent."""
    rows = db.execute(
        select(MenuItem.id, MenuItem.place_id, MenuItem.name)
        .join(FoodPlace, FoodPlace.id == MenuItem.place_id)
        .where(
            FoodPlace.synthetic_dataset == SyntheticDataset.DEV_FIXTURE,
            MenuItem.is_synthetic.is_(True),
        )
    ).all()
    added = 0
    for item_id, place_id, name in rows:
        if db.get(MenuItemNutrition, item_id) is not None:
            continue
        row = synthetic_nutrition(item_id, place_id, name, SyntheticDataset.DEV_FIXTURE)
        if row is not None:
            db.add(row)
            added += 1
    db.commit()
    return [f"synthetic nutrition: {added} items"] if added else []


# Synthetic peer students (Feature 08): the dev student's department/hall mates and their
# reviews, so hall/department picks can be developed and tested. All [DEV] and synthetic.
SEED_PEERS: tuple[tuple[str, str, str], ...] = (
    ("dev-peer-1@mealmind.test", "DEV-DA", "DEV-HA"),
    ("dev-peer-2@mealmind.test", "DEV-DA", "DEV-HA"),
    ("dev-peer-3@mealmind.test", "DEV-DA", "DEV-HA"),
    ("dev-peer-4@mealmind.test", "DEV-DA", "DEV-HA"),
    ("dev-peer-5@mealmind.test", "DEV-DB", "DEV-HB"),
)
# (place external_ref, peer number, overall rating). Alpha: popular with DEV-DA/DEV-HA.
# Zeta: well rated but only two likes (a hidden gem, not popular).
SEED_PEER_REVIEWS: tuple[tuple[str, int, int], ...] = (
    ("DEV-FP-01", 1, 5),
    ("DEV-FP-01", 2, 4),
    ("DEV-FP-01", 3, 5),
    ("DEV-FP-01", 4, 4),
    ("DEV-FP-06", 1, 5),
    ("DEV-FP-06", 2, 5),
    ("DEV-FP-06", 5, 3),
)


def seed_peers(db: Session, settings: Settings, password: str) -> list[str]:
    """[DEV] department/hall mates with reviews on [DEV] places. Idempotent."""
    dev = SyntheticDataset.DEV_FIXTURE
    institution_id = active_institution_id(db, settings)
    units = {
        u.short_name: u.id
        for u in db.execute(
            select(AcademicUnit).where(AcademicUnit.synthetic_dataset == dev)
        ).scalars()
    }
    halls = {
        h.short_name: h.id
        for h in db.execute(
            select(ResidentialHall).where(ResidentialHall.synthetic_dataset == dev)
        ).scalars()
    }
    student = db.execute(select(User).where(User.email == "dev-student@mealmind.test")).scalar_one()
    profile = db.get(StudentProfile, student.id)
    if (
        profile is not None
        and profile.academic_unit_id is None
        and profile.residential_hall_id is None
    ):
        profile.academic_unit_id = units["DEV-DA"]
        profile.residential_hall_id = halls["DEV-HA"]
        profile.residency = Residency.RESIDENT
    peers: list[User] = []
    for i, (email, unit, hall) in enumerate(SEED_PEERS, 1):
        user = db.execute(select(User).where(User.email == email)).scalar_one_or_none()
        if user is None:
            user = User(
                email=email,
                password_hash=hash_password(password, settings),
                role=UserRole.STUDENT,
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
                    display_name=f"[DEV] Synthetic Peer {i}",
                    academic_unit_id=units[unit],
                    residential_hall_id=halls[hall],
                    residency=Residency.RESIDENT,
                )
            )
        if not user.is_synthetic:
            raise SystemExit(f"Refusing to modify non-synthetic account {email}")
        peers.append(user)
    added = 0
    touched: set[uuid.UUID] = set()
    wanted: dict[tuple[uuid.UUID, uuid.UUID], int] = {}
    for ref, peer, overall in SEED_PEER_REVIEWS:
        place = db.execute(select(FoodPlace).where(FoodPlace.external_ref == ref)).scalar_one()
        if not place.is_synthetic:
            raise SystemExit(f"Refusing to review non-synthetic place {ref}.")
        wanted[(place.id, peers[peer - 1].id)] = overall
    # Keep the peers' reviews exactly as configured (they are [DEV] fixtures only).
    for row in db.execute(
        select(Review).where(Review.author_id.in_([p.id for p in peers]))
    ).scalars():
        target = wanted.pop((row.place_id, row.author_id), None)
        if target is None:
            db.delete(row)
            touched.add(row.place_id)
        elif row.rating_overall != target:
            row.rating_overall = row.rating_food_quality = target
            touched.add(row.place_id)
    for (place_id, author_id), overall in wanted.items():
        db.add(
            Review(
                place_id=place_id,
                author_id=author_id,
                rating_overall=overall,
                rating_food_quality=overall,
                comment="[DEV] Synthetic review for development and tests.",
                author_du_status=DuVerificationStatus.UNVERIFIED,
                is_synthetic=True,
                synthetic_dataset=dev,
            )
        )
        touched.add(place_id)
        added += 1
    db.flush()
    for place_id in touched:
        recalculate_summary(db, place_id)
    db.commit()
    return (
        [f"synthetic peer reviews: {added} added, {len(touched)} places updated"] if touched else []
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
        catalogue += seed_manager_assignments(db)
        catalogue += seed_nutrition(db)
        catalogue += seed_peers(db, settings, password)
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
