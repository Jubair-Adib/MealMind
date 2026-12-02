"""Pedestrian routing providers.

Only server-side code talks to routing providers. The browser never sees provider URLs or
credentials, and no account identity is sent: a request contains only two rounded coordinates.
"""

from __future__ import annotations

import json
import logging
import time
import urllib.error
import urllib.request
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any, Literal, Protocol

from mealmind_api import __version__
from mealmind_api.core.config import Settings
from mealmind_api.modules.geo.distance import haversine_m

logger = logging.getLogger(__name__)

FailureReason = Literal[
    "timeout", "provider_error", "no_route", "quota_exceeded", "invalid_response"
]
MAX_RESPONSE_BYTES = 2_000_000
MAX_ROUTE_POINTS = 10_000
USER_AGENT = f"MealMind-routing/{__version__} (student project; server-side)"


@dataclass(frozen=True)
class LatLon:
    lat: float
    lon: float


@dataclass(frozen=True)
class RoutedPath:
    distance_m: float
    duration_s: float
    coordinates: tuple[tuple[float, float], ...]  # GeoJSON order: (lon, lat)


class RoutingError(Exception):
    def __init__(self, reason: FailureReason, detail: str = "") -> None:
        super().__init__(f"{reason}: {detail}" if detail else reason)
        self.reason: FailureReason = reason


class RoutingProvider(Protocol):
    name: str
    attribution: str

    def walking_route(self, origin: LatLon, destination: LatLon) -> RoutedPath: ...


# ---- HTTP transport (no redirects, bounded size, timeout) --------------------------------


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args: Any, **kwargs: Any) -> urllib.request.Request | None:
        return None  # never follow redirects to other hosts (SSRF hardening)


Response = tuple[int, bytes]
Fetch = Callable[[str, bytes, dict[str, str], float], Response]


def http_post(url: str, body: bytes, headers: dict[str, str], timeout: float) -> Response:
    opener = urllib.request.build_opener(_NoRedirect())
    request = urllib.request.Request(url, data=body, headers=headers, method="POST")  # noqa: S310 - https URL validated by Settings
    try:
        with opener.open(request, timeout=timeout) as response:
            return int(response.status), response.read(MAX_RESPONSE_BYTES + 1)
    except urllib.error.HTTPError as exc:
        return int(exc.code), exc.read(MAX_RESPONSE_BYTES + 1)


# ---- openrouteservice --------------------------------------------------------------------


class OpenRouteServiceProvider:
    """openrouteservice Directions v2, profile ``foot-walking``, GeoJSON output.

    POST {base}/v2/directions/foot-walking/geojson with {"coordinates": [[lon, lat], ...]}
    and the API key in the ``Authorization`` header (as in the official client).
    """

    name = "openrouteservice"
    attribution = "Route © openrouteservice.org by HeiGIT · Map data © OpenStreetMap contributors"
    profile = "foot-walking"
    RETRY_STATUSES = frozenset({500, 502, 503, 504})

    def __init__(
        self,
        settings: Settings,
        fetch: Fetch = http_post,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        assert settings.routing_api_key is not None  # noqa: S101 - enforced by Settings
        self._key = settings.routing_api_key.get_secret_value()
        self._url = f"{settings.routing_base_url.rstrip('/')}/v2/directions/{self.profile}/geojson"
        self._timeout = settings.routing_timeout_seconds
        self._retries = settings.routing_max_retries
        self._fetch = fetch
        self._sleep = sleep

    def walking_route(self, origin: LatLon, destination: LatLon) -> RoutedPath:
        body = json.dumps(
            {
                "coordinates": [[origin.lon, origin.lat], [destination.lon, destination.lat]],
                "instructions": False,
            }
        ).encode()
        headers = {
            "Authorization": self._key,
            "Content-Type": "application/json",
            "Accept": "application/geo+json, application/json",
            "User-Agent": USER_AGENT,
        }
        last: RoutingError | None = None
        for attempt in range(self._retries + 1):
            if attempt:
                self._sleep(min(2.0, 0.3 * 2 ** (attempt - 1)))
            try:
                status, payload = self._fetch(self._url, body, headers, self._timeout)
            except TimeoutError:
                last = RoutingError("timeout")
                continue
            except (urllib.error.URLError, OSError) as exc:
                last = RoutingError("provider_error", type(exc).__name__)
                continue
            if len(payload) > MAX_RESPONSE_BYTES:
                raise RoutingError("invalid_response", "response too large")
            if status == 200:
                return _parse_geojson(payload)
            if status == 429:
                raise RoutingError("quota_exceeded", "provider rate limit")
            if status in self.RETRY_STATUSES:
                last = RoutingError("provider_error", f"HTTP {status}")
                continue
            code = _error_code(payload)
            if status in (400, 404) and code in (2009, 2010):
                raise RoutingError("no_route", f"ORS code {code}")
            raise RoutingError("provider_error", f"HTTP {status}")
        assert last is not None  # noqa: S101
        raise last


def _error_code(payload: bytes) -> int | None:
    try:
        error = json.loads(payload).get("error")
        return int(error["code"]) if isinstance(error, dict) and "code" in error else None
    except (ValueError, TypeError, AttributeError):
        return None


def _parse_geojson(payload: bytes) -> RoutedPath:
    try:
        data = json.loads(payload)
        feature = data["features"][0]
        geometry = feature["geometry"]
        if geometry["type"] != "LineString":
            raise ValueError("not a LineString")
        coordinates = tuple((float(c[0]), float(c[1])) for c in geometry["coordinates"])
        summary = feature["properties"].get("summary", {})
        distance = float(summary.get("distance", 0.0))
        duration = float(summary.get("duration", 0.0))
    except (ValueError, KeyError, IndexError, TypeError) as exc:
        raise RoutingError("invalid_response", type(exc).__name__) from None
    if not 2 <= len(coordinates) <= MAX_ROUTE_POINTS or distance < 0 or duration < 0:
        raise RoutingError("invalid_response", "unexpected route shape")
    if not all(-180 <= lon <= 180 and -90 <= lat <= 90 for lon, lat in coordinates):
        raise RoutingError("invalid_response", "coordinates out of range")
    return RoutedPath(distance_m=distance, duration_s=duration, coordinates=coordinates)


# ---- deterministic fixture (tests only) ---------------------------------------------------


class TestFixtureProvider:
    """Deterministic fake used ONLY with ENVIRONMENT=test (enforced by Settings).

    Returns an L-shaped path (origin -> corner -> destination) so tests can exercise route
    drawing. It is labelled as a fixture and is never used outside automated tests.
    """

    __test__ = False  # not a pytest test class
    name = "test_fixture"
    attribution = "Deterministic test fixture — not a real walking route"

    def __init__(self, speed_mps: float = 1.25) -> None:
        self._speed = speed_mps
        self.calls = 0

    def walking_route(self, origin: LatLon, destination: LatLon) -> RoutedPath:
        self.calls += 1
        corner = (destination.lon, origin.lat)
        points = ((origin.lon, origin.lat), corner, (destination.lon, destination.lat))
        distance = haversine_m(origin.lat, origin.lon, origin.lat, destination.lon) + haversine_m(
            origin.lat, destination.lon, destination.lat, destination.lon
        )
        return RoutedPath(distance, distance / self._speed, points)


def build_provider(settings: Settings) -> RoutingProvider | None:
    if settings.routing_provider == "openrouteservice":
        return OpenRouteServiceProvider(settings)
    if settings.routing_provider == "test_fixture":
        return TestFixtureProvider(settings.walking_speed_mps)
    return None
