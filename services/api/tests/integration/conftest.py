"""Real-PostgreSQL fixtures (run with MEALMIND_RUN_DB_TESTS=1 / `make test-db`).

Uses TEST_DATABASE_URL (the dedicated `mealmind_test` database) only. Each test runs inside
an outer transaction that is rolled back; service-level commits become savepoints.
"""

from __future__ import annotations

import os
import uuid
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import httpx2 as httpx
import pytest
from alembic import command
from alembic.config import Config
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import Engine, create_engine, text
from sqlalchemy.orm import Session

from mealmind_api.core.config import Settings
from mealmind_api.db.enums import (
    AcademicUnitKind,
    DataSource,
    Residency,
    SyntheticDataset,
    UserRole,
)
from mealmind_api.db.session import get_db
from mealmind_api.main import create_app
from mealmind_api.modules.identity import service as identity
from mealmind_api.modules.identity.models import User
from mealmind_api.modules.organization.models import AcademicUnit, ResidentialHall, StudentProfile

API_ROOT = Path(__file__).resolve().parents[2]
PASSWORD = "integration-test-password"


def alembic_config(url: str) -> Config:
    cfg = Config(str(API_ROOT / "alembic.ini"))
    cfg.attributes["database_url"] = url
    return cfg


@pytest.fixture(scope="session")
def test_database_url() -> str:
    url = os.environ.get("TEST_DATABASE_URL")
    if not url:
        pytest.fail("TEST_DATABASE_URL must be set for database tests")
    if not url.rsplit("/", 1)[-1].endswith("_test"):
        pytest.fail("Refusing to run destructive DB tests against a non-*_test database")
    return url


@pytest.fixture(scope="session")
def migrated_engine(test_database_url: str) -> Iterator[Engine]:
    """Migration consistency: full downgrade to 0001, upgrade to head, then no drift."""
    cfg = alembic_config(test_database_url)
    command.upgrade(cfg, "head")
    # Start from empty tables (E2E runs seed this database). Migration downgrades deliberately
    # refuse to delete reference rows that data still references, so data must go first.
    cleaner = create_engine(test_database_url)
    with cleaner.begin() as conn:
        tables = (
            conn.execute(
                text(
                    "SELECT tablename FROM pg_tables WHERE schemaname = 'public' "
                    "AND tablename NOT IN ('alembic_version', 'spatial_ref_sys')"
                )
            )
            .scalars()
            .all()
        )
        if tables:
            conn.execute(text("TRUNCATE " + ", ".join(f'"{t}"' for t in tables) + " CASCADE"))
    cleaner.dispose()
    command.downgrade(cfg, "0001")
    command.upgrade(cfg, "head")
    command.check(cfg)  # raises if models and migrations disagree
    engine = create_engine(test_database_url, connect_args={"options": "-c timezone=UTC"})
    yield engine
    engine.dispose()


@pytest.fixture
def db(migrated_engine: Engine) -> Iterator[Session]:
    connection = migrated_engine.connect()
    outer = connection.begin()
    session = Session(bind=connection, join_transaction_mode="create_savepoint")
    try:
        yield session
    finally:
        session.close()
        outer.rollback()
        connection.close()


@pytest.fixture
def mail_dir(tmp_path: Path) -> Path:
    return tmp_path / "mail"


@pytest.fixture
def auth_settings(mail_dir: Path) -> Settings:
    return Settings(
        _env_file=None,
        environment="test",
        password_hash_profile="test_cheap",
        auth_secret_key="integration-test-secret-key-0123456789",
        dev_mail_outbox_dir=str(mail_dir),
        session_touch_interval_seconds=0,
        cors_origins=["http://127.0.0.1:3000"],
    )


@pytest.fixture
def app(db: Session, auth_settings: Settings) -> FastAPI:
    application = create_app(auth_settings)

    def _db() -> Iterator[Session]:
        yield db

    application.dependency_overrides[get_db] = _db
    return application


class Api:
    """TestClient wrapper that performs the browser's CSRF dance automatically."""

    def __init__(self, client: TestClient, settings: Settings) -> None:
        self.client = client
        self.settings = settings

    @property
    def csrf(self) -> str | None:
        return self.client.cookies.get(self.settings.csrf_cookie_name)

    @property
    def session_token(self) -> str | None:
        return self.client.cookies.get(self.settings.session_cookie_name)

    def set_cookie(self, name: str, value: str) -> None:
        """Replace a cookie the way a tampering client would (same domain/path)."""
        domains = [c.domain for c in self.client.cookies.jar if c.name == name]
        for domain in domains:
            self.client.cookies.delete(name, domain=domain)
        self.client.cookies.set(name, value, domain=domains[0] if domains else "testserver.local")

    def ensure_csrf(self) -> str:
        if not self.csrf:
            self.client.get("/api/v1/auth/csrf")
        token = self.csrf
        assert token
        return token

    def request(
        self, method: str, path: str, *, csrf: bool = True, **kwargs: Any
    ) -> httpx.Response:
        headers = dict(kwargs.pop("headers", {}) or {})
        if csrf and method.upper() not in ("GET", "HEAD", "OPTIONS"):
            headers.setdefault("X-CSRF-Token", self.ensure_csrf())
        return self.client.request(method, f"/api/v1{path}", headers=headers, **kwargs)

    def get(self, path: str, **kw: Any) -> httpx.Response:
        return self.request("GET", path, **kw)

    def post(self, path: str, **kw: Any) -> httpx.Response:
        return self.request("POST", path, **kw)

    def put(self, path: str, **kw: Any) -> httpx.Response:
        return self.request("PUT", path, **kw)

    def patch(self, path: str, **kw: Any) -> httpx.Response:
        return self.request("PATCH", path, **kw)

    def delete(self, path: str, **kw: Any) -> httpx.Response:
        return self.request("DELETE", path, **kw)

    def login(self, email: str, password: str = PASSWORD) -> httpx.Response:
        response = self.post("/auth/login", json={"email": email, "password": password})
        assert response.status_code == 200, response.text
        return response


@pytest.fixture
def new_api(app: FastAPI, auth_settings: Settings) -> Iterator[Callable[[], Api]]:
    clients: list[TestClient] = []

    def factory() -> Api:
        client = TestClient(app, raise_server_exceptions=True)
        clients.append(client)
        return Api(client, auth_settings)

    yield factory
    for c in clients:
        c.close()


@pytest.fixture
def api(new_api: Callable[[], Api]) -> Api:
    return new_api()


@dataclass
class Reference:
    unit: AcademicUnit
    hall: ResidentialHall


@pytest.fixture
def reference(db: Session) -> Reference:
    suffix = uuid.uuid4().hex[:6]
    unit = AcademicUnit(
        name=f"Test Unit {suffix}",
        short_name=f"TU{suffix}",
        kind=AcademicUnitKind.DEPARTMENT,
        data_source=DataSource.SYNTHETIC_SEED,
        is_synthetic=True,
        synthetic_dataset="dev_fixture",
    )
    hall = ResidentialHall(
        name=f"Test Hall {suffix}",
        short_name=f"TH{suffix}",
        data_source=DataSource.SYNTHETIC_SEED,
        is_synthetic=True,
        synthetic_dataset="dev_fixture",
    )
    db.add_all([unit, hall])
    db.flush()
    return Reference(unit=unit, hall=hall)


UserFactory = Callable[..., User]


@pytest.fixture
def make_user(db: Session, auth_settings: Settings, reference: Reference) -> UserFactory:
    def factory(
        role: UserRole = UserRole.STUDENT,
        *,
        email: str | None = None,
        complete_profile: bool = False,
        synthetic: bool = False,
        verified: bool = False,
    ) -> User:
        user = identity.register_student(
            db,
            auth_settings,
            email=email or f"user-{uuid.uuid4().hex[:10]}@example.com",
            password=PASSWORD,
            display_name="Test Person",
        )
        user.role = role
        user.is_synthetic = synthetic
        user.synthetic_dataset = SyntheticDataset.DEV_FIXTURE if synthetic else None
        if verified:
            user.email_verified_at = datetime.now(UTC)
        if complete_profile:
            profile = db.get(StudentProfile, user.id)
            assert profile is not None
            profile.academic_unit_id = reference.unit.id
            profile.residential_hall_id = reference.hall.id
            profile.residency = Residency.RESIDENT
            profile.admission_session = "2022-23"
        db.commit()
        return user

    return factory
