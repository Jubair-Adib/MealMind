"""Distance maths, routing provider adapter, cache and settings safety (no DB, no network)."""

from __future__ import annotations

import json
import urllib.request
from typing import Any

import pytest
from pydantic import ValidationError

from mealmind_api.core.config import Settings
from mealmind_api.modules.geo.distance import (
    estimate_walk,
    haversine_m,
    in_service_area,
    max_straight_line_for_minutes,
    minutes_label,
    round_coordinate,
)
from mealmind_api.modules.routing.cache import TTLCache
from mealmind_api.modules.routing.providers import (
    LatLon,
    OpenRouteServiceProvider,
    RoutingError,
    TestFixtureProvider,
    _NoRedirect,
    build_provider,
)


@pytest.fixture
def settings() -> Settings:
    return Settings(_env_file=None, environment="test")


def ors_settings(**overrides: Any) -> Settings:
    return Settings(
        _env_file=None,
        environment="test",
        routing_provider="openrouteservice",
        routing_api_key="test-key-not-real",
        **overrides,
    )


# ---- distances ---------------------------------------------------------------------------


def test_haversine_known_distances() -> None:
    # One degree of longitude on the equator ~= 111.195 km on the mean-radius sphere.
    assert haversine_m(0, 0, 0, 1) == pytest.approx(111_195, rel=1e-4)
    # 0.001 degree of latitude ~= 111.2 m anywhere.
    assert haversine_m(23.73, 90.395, 23.731, 90.395) == pytest.approx(111.19, rel=1e-3)
    assert haversine_m(23.73, 90.395, 23.73, 90.395) == 0
    # Symmetric.
    a = haversine_m(23.7318, 90.3958, 23.7329, 90.3864)
    assert a == pytest.approx(haversine_m(23.7329, 90.3864, 23.7318, 90.3958))
    assert 950 < a < 970


def test_walk_estimate_formula_and_inverse(settings: Settings) -> None:
    est = estimate_walk(1000, settings)
    assert est.estimated_walk_m == pytest.approx(1300)  # x 1.3 detour
    assert est.estimated_minutes == pytest.approx(1300 / 1.25 / 60)  # 17.33 min
    for minutes in (5, 10, 15, 20):
        radius = max_straight_line_for_minutes(minutes, settings)
        assert estimate_walk(radius, settings).estimated_minutes == pytest.approx(minutes)
    assert max_straight_line_for_minutes(10, settings) == pytest.approx(576.92, rel=1e-3)


def test_minutes_label_rounds_up(settings: Settings) -> None:
    assert minutes_label(0.1) == 1
    assert minutes_label(5.0) == 5
    assert minutes_label(5.01) == 6


def test_coordinate_rounding_and_service_area(settings: Settings) -> None:
    assert round_coordinate(23.7312345, settings) == 23.7312
    assert in_service_area(settings, 23.7318, 90.3958)
    assert not in_service_area(settings, 90.3958, 23.7318)  # swapped
    assert not in_service_area(settings, 23.81, 90.40)


# ---- openrouteservice adapter (deterministic fake transport) -----------------------------

GEOJSON = json.dumps(
    {
        "type": "FeatureCollection",
        "features": [
            {
                "type": "Feature",
                "geometry": {
                    "type": "LineString",
                    "coordinates": [[90.395, 23.73], [90.3955, 23.7305], [90.396, 23.731]],
                },
                "properties": {"summary": {"distance": 185.4, "duration": 133.5}},
            }
        ],
    }
).encode()


class FakeTransport:
    def __init__(self, responses: list[Any]) -> None:
        self.responses = list(responses)
        self.calls: list[tuple[str, bytes, dict[str, str], float]] = []

    def __call__(self, url: str, body: bytes, headers: dict[str, str], timeout: float) -> Any:
        self.calls.append((url, body, headers, timeout))
        response = self.responses.pop(0)
        if isinstance(response, BaseException):
            raise response
        return response


def provider(transport: FakeTransport, **overrides: Any) -> OpenRouteServiceProvider:
    return OpenRouteServiceProvider(
        ors_settings(**overrides), fetch=transport, sleep=lambda _s: None
    )


ORIGIN, DEST = LatLon(23.73, 90.395), LatLon(23.731, 90.396)


def test_ors_success_request_shape_and_parsing() -> None:
    transport = FakeTransport([(200, GEOJSON)])
    path = provider(transport).walking_route(ORIGIN, DEST)
    assert path.distance_m == 185.4 and path.duration_s == 133.5
    assert path.coordinates[0] == (90.395, 23.73)
    url, body, headers, timeout = transport.calls[0]
    assert url == "https://api.heigit.org/openrouteservice/v2/directions/foot-walking/geojson"
    assert json.loads(body) == {
        "coordinates": [[90.395, 23.73], [90.396, 23.731]],
        "instructions": False,
    }  # [lon, lat]; nothing about the user
    assert headers["Authorization"] == "test-key-not-real"
    assert "MealMind" in headers["User-Agent"] and timeout == 5.0


def test_ors_retries_transient_errors_then_succeeds() -> None:
    transport = FakeTransport([(503, b"{}"), (200, GEOJSON)])
    assert provider(transport).walking_route(ORIGIN, DEST).distance_m == 185.4
    assert len(transport.calls) == 2


@pytest.mark.parametrize(
    ("responses", "reason", "calls"),
    [
        ([TimeoutError(), TimeoutError()], "timeout", 2),  # bounded: 1 retry
        ([(502, b""), (504, b"")], "provider_error", 2),
        ([(429, b"{}")], "quota_exceeded", 1),  # never hammer on 429
        ([(404, json.dumps({"error": {"code": 2009}}).encode())], "no_route", 1),
        ([(400, json.dumps({"error": {"code": 2010}}).encode())], "no_route", 1),
        ([(401, b"{}")], "provider_error", 1),  # bad key: no retry
        ([(200, b"not json")], "invalid_response", 1),
        ([(200, b'{"features": []}')], "invalid_response", 1),
        ([(200, b"x" * 2_000_001)], "invalid_response", 1),
    ],
)
def test_ors_failures_map_to_reasons(responses: list[Any], reason: str, calls: int) -> None:
    transport = FakeTransport(responses)
    with pytest.raises(RoutingError) as exc:
        provider(transport).walking_route(ORIGIN, DEST)
    assert exc.value.reason == reason
    assert len(transport.calls) == calls


def test_ors_rejects_out_of_range_geometry() -> None:
    bad = json.dumps(
        {
            "features": [
                {
                    "geometry": {"type": "LineString", "coordinates": [[200, 23], [90, 23]]},
                    "properties": {"summary": {}},
                }
            ]
        }
    ).encode()
    with pytest.raises(RoutingError):
        provider(FakeTransport([(200, bad)])).walking_route(ORIGIN, DEST)


def test_redirects_are_never_followed() -> None:
    request = urllib.request.Request("https://api.heigit.org/x")
    assert (
        _NoRedirect().redirect_request(request, None, 302, "Found", {}, "https://evil.example")
        is None
    )


def test_test_fixture_provider_is_deterministic() -> None:
    fixture = TestFixtureProvider()
    a, b = fixture.walking_route(ORIGIN, DEST), fixture.walking_route(ORIGIN, DEST)
    assert a == b and len(a.coordinates) == 3 and fixture.calls == 2
    assert a.distance_m > haversine_m(ORIGIN.lat, ORIGIN.lon, DEST.lat, DEST.lon)


# ---- settings safety (SSRF / credentials) ------------------------------------------------


@pytest.mark.parametrize(
    "overrides",
    [
        {"routing_base_url": "http://api.heigit.org/openrouteservice"},
        {"routing_base_url": "https://evil.example/openrouteservice"},
        {"routing_base_url": "https://user:pw@api.heigit.org/ors"},
        {"routing_base_url": "https://api.heigit.org/ors?x=1"},
        {"routing_base_url": "https://169.254.169.254/latest"},
    ],
)
def test_unsafe_routing_urls_rejected(overrides: dict[str, str]) -> None:
    with pytest.raises(ValidationError):
        ors_settings(**overrides)


def test_provider_configuration_rules() -> None:
    with pytest.raises(ValidationError):
        Settings(_env_file=None, environment="test", routing_provider="openrouteservice")
    with pytest.raises(ValidationError):
        Settings(_env_file=None, environment="development", routing_provider="test_fixture")
    assert build_provider(Settings(_env_file=None, environment="test")) is None
    assert isinstance(build_provider(ors_settings()), OpenRouteServiceProvider)
    assert "test-key-not-real" not in repr(ors_settings())


# ---- cache --------------------------------------------------------------------------------


def test_ttl_cache_expiry_and_lru() -> None:
    now = [0.0]
    cache: TTLCache[int] = TTLCache(ttl_seconds=10, max_entries=2, clock=lambda: now[0])
    cache.set("a", 1)
    cache.set("b", 2)
    assert cache.get("a") == 1  # "a" becomes most recently used
    cache.set("c", 3)  # evicts least recently used "b"
    assert cache.get("b") is None and cache.get("c") == 3
    now[0] = 11
    assert cache.get("a") is None  # expired
    disabled: TTLCache[int] = TTLCache(ttl_seconds=0, max_entries=10)
    disabled.set("x", 1)
    assert disabled.get("x") is None and not disabled.enabled
