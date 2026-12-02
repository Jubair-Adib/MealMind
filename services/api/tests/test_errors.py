from __future__ import annotations

from fastapi import APIRouter, FastAPI
from fastapi.testclient import TestClient

from mealmind_api.core.config import Settings
from mealmind_api.core.errors import NotFoundError
from mealmind_api.main import create_app


def _app_with_failing_routes(settings: Settings) -> FastAPI:
    app = create_app(settings)
    router = APIRouter()

    @router.get("/boom")
    def boom() -> None:
        raise RuntimeError("secret internal detail")

    @router.get("/missing")
    def missing() -> None:
        raise NotFoundError("Thing not found.")

    @router.get("/items/{item_id}")
    def item(item_id: int) -> dict[str, int]:
        return {"item_id": item_id}

    app.include_router(router, prefix="/test")
    return app


def test_unknown_route_uses_error_envelope(client: TestClient) -> None:
    response = client.get("/api/v1/does-not-exist")
    assert response.status_code == 404
    error = response.json()["error"]
    assert error["code"] == "not_found"
    assert error["request_id"] == response.headers["X-Request-ID"]


def test_validation_error_envelope(settings: Settings) -> None:
    client = TestClient(_app_with_failing_routes(settings))
    response = client.get("/test/items/not-a-number")
    assert response.status_code == 422
    error = response.json()["error"]
    assert error["code"] == "validation_error"
    assert error["details"][0]["loc"] == ["path", "item_id"]


def test_app_error_envelope(settings: Settings) -> None:
    client = TestClient(_app_with_failing_routes(settings))
    response = client.get("/test/missing")
    assert response.status_code == 404
    assert response.json()["error"]["message"] == "Thing not found."


def test_unhandled_error_hides_internals(settings: Settings) -> None:
    client = TestClient(_app_with_failing_routes(settings), raise_server_exceptions=False)
    response = client.get("/test/boom")
    assert response.status_code == 500
    error = response.json()["error"]
    assert error == {
        "code": "internal_error",
        "message": "An unexpected error occurred.",
        "request_id": error["request_id"],
    }
    assert "secret" not in response.text


def test_method_not_allowed_envelope(client: TestClient) -> None:
    response = client.post("/api/v1/health/live")
    assert response.status_code == 405
    assert response.json()["error"]["code"] == "method_not_allowed"
