"""Database smoke tests. Require PostgreSQL/PostGIS (docker compose) and run with
MEALMIND_RUN_DB_TESTS=1. They use TEST_DATABASE_URL (the dedicated
`mealmind_test` database), never the development database."""

from __future__ import annotations

import os
from collections.abc import Iterator
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import Engine, create_engine, text

from mealmind_api.core.config import Settings
from mealmind_api.db import session as db_session
from mealmind_api.main import create_app

pytestmark = pytest.mark.db

API_ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture(scope="module")
def database_url() -> str:
    url = os.environ.get("TEST_DATABASE_URL")
    if not url:
        pytest.fail("TEST_DATABASE_URL must be set for database tests")
    return url


@pytest.fixture(scope="module")
def engine(database_url: str) -> Iterator[Engine]:
    eng = create_engine(database_url, connect_args={"connect_timeout": 5})
    yield eng
    eng.dispose()


def test_can_connect_and_postgis_is_available(engine: Engine) -> None:
    with engine.connect() as connection:
        assert connection.execute(text("SELECT 1")).scalar_one() == 1
        assert connection.execute(text("SHOW timezone")).scalar_one() in {"UTC", "Etc/UTC"}
        version = connection.execute(text("SELECT postgis_lib_version()")).scalar_one()
        assert str(version).startswith("3.")


def test_postgis_distance_in_meters(engine: Engine) -> None:
    """Sanity check: geography distance between TSC and Nilkhet-area points is in meters.

    Coordinates are approximate reference points used only for this unit sanity
    check; they are not place data.
    """
    sql = text(
        "SELECT ST_Distance("
        "ST_SetSRID(ST_MakePoint(90.3960, 23.7330), 4326)::geography,"
        "ST_SetSRID(ST_MakePoint(90.3860, 23.7330), 4326)::geography)"
    )
    with engine.connect() as connection:
        meters = float(connection.execute(sql).scalar_one())
    # 0.01 degrees of longitude at ~23.7 N is roughly 1.02 km.
    assert 950 < meters < 1100


def test_migrations_upgrade_to_head(database_url: str, engine: Engine) -> None:
    config = Config(str(API_ROOT / "alembic.ini"))
    config.attributes["database_url"] = database_url
    command.upgrade(config, "head")
    with engine.connect() as connection:
        revision = connection.execute(text("SELECT version_num FROM alembic_version")).scalar_one()
        extension = connection.execute(
            text("SELECT extname FROM pg_extension WHERE extname = 'postgis'")
        ).scalar_one()
    assert revision == "0010"
    assert extension == "postgis"


def test_health_endpoint_against_real_database(
    database_url: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("DATABASE_URL", database_url)
    db_session.get_engine.cache_clear()
    from mealmind_api.core import config as config_module

    config_module.get_settings.cache_clear()
    try:
        client = TestClient(create_app(Settings(_env_file=None, environment="test")))
        response = client.get("/api/v1/health")
        assert response.status_code == 200
        assert response.json()["checks"] == {"database": "ok", "postgis": "ok"}
    finally:
        db_session.get_engine.cache_clear()
        config_module.get_settings.cache_clear()
