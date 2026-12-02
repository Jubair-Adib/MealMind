from __future__ import annotations

from fastapi.testclient import TestClient

from mealmind_api.api.v1.routes.health import get_database_status
from mealmind_api.db.session import DatabaseStatus


def test_health_ok(client: TestClient) -> None:
    response = client.get("/api/v1/health")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["service"] == "mealmind-api"
    assert body["environment"] == "test"
    assert body["checks"] == {"database": "ok", "postgis": "ok"}
    assert response.headers["X-Request-ID"]


def test_health_degraded_when_database_unreachable(client: TestClient) -> None:
    app = client.app
    app.dependency_overrides[get_database_status] = lambda: DatabaseStatus(  # type: ignore[attr-defined]
        reachable=False, postgis_version=None
    )
    response = client.get("/api/v1/health")
    assert response.status_code == 503
    assert response.json()["status"] == "degraded"
    assert response.json()["checks"] == {"database": "unavailable", "postgis": "unavailable"}


def test_health_degraded_when_postgis_missing(client: TestClient) -> None:
    app = client.app
    app.dependency_overrides[get_database_status] = lambda: DatabaseStatus(  # type: ignore[attr-defined]
        reachable=True, postgis_version=None
    )
    response = client.get("/api/v1/health")
    assert response.status_code == 503
    assert response.json()["checks"] == {"database": "ok", "postgis": "unavailable"}


def test_liveness(client: TestClient) -> None:
    response = client.get("/api/v1/health/live")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_request_id_is_propagated(client: TestClient) -> None:
    response = client.get("/api/v1/health/live", headers={"X-Request-ID": "abc-123"})
    assert response.headers["X-Request-ID"] == "abc-123"


def test_invalid_request_id_is_replaced(client: TestClient) -> None:
    response = client.get("/api/v1/health/live", headers={"X-Request-ID": "bad id <script>"})
    assert response.headers["X-Request-ID"] != "bad id <script>"
    assert len(response.headers["X-Request-ID"]) == 32
