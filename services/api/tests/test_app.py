from __future__ import annotations

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from mealmind_api.core.config import Settings
from mealmind_api.main import create_app


def test_openapi_is_published(client: TestClient) -> None:
    response = client.get("/api/v1/openapi.json")
    assert response.status_code == 200
    assert "/api/v1/health" in response.json()["paths"]
    assert client.get("/api/docs").status_code == 200


def test_docs_can_be_disabled(settings: Settings) -> None:
    app = create_app(settings.model_copy(update={"enable_api_docs": False}))
    client = TestClient(app)
    assert client.get("/api/v1/openapi.json").status_code == 404
    assert client.get("/api/docs").status_code == 404


def test_cors_allows_configured_origin_with_credentials(client: TestClient) -> None:
    response = client.options(
        "/api/v1/health",
        headers={"Origin": "http://127.0.0.1:3000", "Access-Control-Request-Method": "GET"},
    )
    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == "http://127.0.0.1:3000"
    assert response.headers["access-control-allow-credentials"] == "true"


def test_cors_rejects_unknown_origin(client: TestClient) -> None:
    response = client.options(
        "/api/v1/health",
        headers={"Origin": "https://evil.example", "Access-Control-Request-Method": "GET"},
    )
    assert "access-control-allow-origin" not in response.headers


def test_cors_origins_parse_from_comma_separated_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("CORS_ORIGINS", "http://a.test, http://b.test")
    assert Settings(_env_file=None).cors_origins == ["http://a.test", "http://b.test"]


@pytest.mark.parametrize("origins", ["*", "http://a.test,*", "https://*.example.com"])
def test_cors_wildcard_origins_are_rejected(origins: str, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("CORS_ORIGINS", origins)
    with pytest.raises(ValidationError):
        Settings(_env_file=None)


def test_database_url_requires_psycopg_driver() -> None:
    with pytest.raises(ValidationError):
        Settings(_env_file=None, database_url="postgresql://u:p@localhost/db")


def test_database_url_is_secret() -> None:
    settings = Settings(_env_file=None)
    assert "mealmind_dev_password" not in repr(settings)
