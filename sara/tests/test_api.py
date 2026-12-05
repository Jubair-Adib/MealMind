from __future__ import annotations

from canteen_demand.api import app
from fastapi.testclient import TestClient

client = TestClient(app)


def test_forecast_endpoint_shape() -> None:
    r = client.get("/api/canteen-demand/forecast")
    assert r.status_code == 200
    body = r.json()
    assert body["synthetic"] is True
    assert body["items"]
    assert body["total_range_low"] <= body["total_predicted"] <= body["total_range_high"]
    for it in body["items"]:
        assert it["range_low"] <= it["recommended_prep"] <= it["range_high"]
    assert len(body["recent_days"]) == 14
    assert "baseline_same_day_last_week" in body["holdout_metrics"]


def test_forecast_filters_canteen_and_rejects_unknown() -> None:
    name = client.get("/api/canteen-demand/canteens").json()[0]
    r = client.get("/api/canteen-demand/forecast", params={"canteen": name})
    assert r.status_code == 200
    assert {i["canteen"] for i in r.json()["items"]} == {name}
    assert client.get("/api/canteen-demand/forecast", params={"canteen": "Nope"}).status_code == 404
    bad = client.get("/api/canteen-demand/forecast", params={"waste_cost": 0})
    assert bad.status_code == 422


def test_dashboard_served_with_synthetic_banner() -> None:
    r = client.get("/")
    assert r.status_code == 200
    assert "Synthetic demonstration data" in r.text
