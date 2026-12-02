from __future__ import annotations

import os
from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient

from mealmind_api.api.v1.routes.health import get_database_status
from mealmind_api.core.config import Settings
from mealmind_api.db.session import DatabaseStatus
from mealmind_api.main import create_app

RUN_DB_TESTS = os.environ.get("MEALMIND_RUN_DB_TESTS") == "1"


def pytest_collection_modifyitems(config: pytest.Config, items: list[pytest.Item]) -> None:
    if RUN_DB_TESTS:
        return
    skip_db = pytest.mark.skip(reason="set MEALMIND_RUN_DB_TESTS=1 with PostgreSQL running")
    for item in items:
        if "db" in item.keywords:
            item.add_marker(skip_db)


@pytest.fixture
def settings() -> Settings:
    return Settings(
        _env_file=None,
        environment="test",
        cors_origins=["http://127.0.0.1:3000"],
    )


@pytest.fixture
def client(settings: Settings) -> Iterator[TestClient]:
    """API client with the database probe stubbed out (unit level)."""
    app = create_app(settings)
    app.dependency_overrides[get_database_status] = lambda: DatabaseStatus(
        reachable=True, postgis_version="3.6.0"
    )
    with TestClient(app, raise_server_exceptions=False) as test_client:
        yield test_client
