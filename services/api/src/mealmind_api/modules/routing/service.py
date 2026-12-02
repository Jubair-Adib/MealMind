"""Walking-route calculation with caching, quota protection and labelled fallbacks."""

from __future__ import annotations

import hashlib
import logging
import math
from typing import Literal

from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from mealmind_api.core.config import Settings
from mealmind_api.modules.geo.distance import estimate_walk, haversine_m, minutes_label
from mealmind_api.modules.identity.rate_limit import try_consume
from mealmind_api.modules.routing.cache import TTLCache
from mealmind_api.modules.routing.providers import (
    LatLon,
    RoutedPath,
    RoutingError,
    RoutingProvider,
)

logger = logging.getLogger(__name__)

FallbackReason = Literal[
    "not_configured",
    "too_far",
    "quota_protection",
    "timeout",
    "provider_error",
    "no_route",
    "quota_exceeded",
    "invalid_response",
]


class RoutePoint(BaseModel):
    latitude: float
    longitude: float


class RouteGeometry(BaseModel):
    type: Literal["LineString"] = "LineString"
    coordinates: list[tuple[float, float]] = Field(description="GeoJSON order: [lon, lat]")


class EstimateAssumptions(BaseModel):
    walking_speed_mps: float
    detour_factor: float
    formula: str = (
        "distance_m = straight_line_m * detour_factor; duration_s = distance_m / walking_speed_mps"
    )


class RouteResponse(BaseModel):
    place_slug: str
    origin: RoutePoint
    origin_source: Literal["coordinates", "area"]
    destination: RoutePoint
    method: Literal["routed", "straight_line_estimate"]
    provider: str | None
    attribution: str | None
    distance_m: int
    duration_s: int
    duration_minutes: int
    straight_line_m: int
    geometry: RouteGeometry | None = Field(
        description="Only present for routed results; estimates never include a path."
    )
    fallback_reason: FallbackReason | None
    cached: bool
    assumptions: EstimateAssumptions | None
    note: str


class RoutingStatus(BaseModel):
    provider: Literal["none", "openrouteservice", "test_fixture"]
    routing_available: bool
    profile: str | None
    attribution: str | None
    fallback: str
    walking_speed_mps: float
    detour_factor: float
    cache_ttl_seconds: int
    max_route_straight_line_m: int


def cache_key(provider: str, origin: LatLon, destination: LatLon) -> str:
    raw = (
        f"{provider}|{origin.lat:.5f},{origin.lon:.5f}|{destination.lat:.6f},{destination.lon:.6f}"
    )
    return hashlib.sha256(raw.encode()).hexdigest()


def _estimate(
    settings: Settings,
    slug: str,
    origin: LatLon,
    source: Literal["coordinates", "area"],
    destination: LatLon,
    straight: float,
    reason: FallbackReason,
) -> RouteResponse:
    est = estimate_walk(straight, settings)
    return RouteResponse(
        place_slug=slug,
        origin=RoutePoint(latitude=origin.lat, longitude=origin.lon),
        origin_source=source,
        destination=RoutePoint(latitude=destination.lat, longitude=destination.lon),
        method="straight_line_estimate",
        provider=None,
        attribution=None,
        distance_m=round(est.estimated_walk_m),
        duration_s=round(est.estimated_minutes * 60),
        duration_minutes=minutes_label(est.estimated_minutes),
        straight_line_m=round(straight),
        geometry=None,
        fallback_reason=reason,
        cached=False,
        assumptions=EstimateAssumptions(
            walking_speed_mps=settings.walking_speed_mps, detour_factor=settings.walk_detour_factor
        ),
        note=(
            "Straight-line ESTIMATE, not a walking route: haversine distance x detour factor "
            "at an assumed walking speed. The real route may be longer."
        ),
    )


def _routed(
    slug: str,
    origin: LatLon,
    source: Literal["coordinates", "area"],
    destination: LatLon,
    straight: float,
    path: RoutedPath,
    provider: RoutingProvider,
    cached: bool,
) -> RouteResponse:
    return RouteResponse(
        place_slug=slug,
        origin=RoutePoint(latitude=origin.lat, longitude=origin.lon),
        origin_source=source,
        destination=RoutePoint(latitude=destination.lat, longitude=destination.lon),
        method="routed",
        provider=provider.name,
        attribution=provider.attribution,
        distance_m=round(path.distance_m),
        duration_s=round(path.duration_s),
        duration_minutes=max(1, math.ceil(path.duration_s / 60 - 1e-9)),
        straight_line_m=round(straight),
        geometry=RouteGeometry(coordinates=list(path.coordinates)),
        fallback_reason=None,
        cached=cached,
        assumptions=None,
        note="Pedestrian route from the routing provider. Duration is the provider's estimate.",
    )


def walking_route(
    db: Session,
    settings: Settings,
    provider: RoutingProvider | None,
    cache: TTLCache[RoutedPath],
    *,
    slug: str,
    origin: LatLon,
    origin_source: Literal["coordinates", "area"],
    destination: LatLon,
) -> RouteResponse:
    straight = haversine_m(origin.lat, origin.lon, destination.lat, destination.lon)
    if provider is None:
        return _estimate(
            settings, slug, origin, origin_source, destination, straight, "not_configured"
        )
    if straight > settings.routing_max_straight_line_m:
        return _estimate(settings, slug, origin, origin_source, destination, straight, "too_far")
    key = cache_key(provider.name, origin, destination)
    cached = cache.get(key)
    if cached is not None:
        return _routed(slug, origin, origin_source, destination, straight, cached, provider, True)
    within_minute = try_consume(
        db,
        settings,
        scope="routing:provider:minute",
        key=provider.name,
        limit=settings.routing_calls_per_minute,
        window_seconds=60,
    )
    within_day = within_minute and try_consume(
        db,
        settings,
        scope="routing:provider:day",
        key=provider.name,
        limit=settings.routing_calls_per_day,
        window_seconds=86_400,
    )
    if not (within_minute and within_day):
        logger.warning("Routing provider budget reached; returning estimate")
        return _estimate(
            settings, slug, origin, origin_source, destination, straight, "quota_protection"
        )
    try:
        path = provider.walking_route(origin, destination)
    except RoutingError as exc:
        # Never log coordinates; the reason is enough to diagnose provider problems.
        logger.warning("Routing provider failed (%s); returning estimate", exc.reason)
        return _estimate(settings, slug, origin, origin_source, destination, straight, exc.reason)
    cache.set(key, path)
    return _routed(slug, origin, origin_source, destination, straight, path, provider, False)


def routing_status(settings: Settings, provider: RoutingProvider | None) -> RoutingStatus:
    return RoutingStatus(
        provider=settings.routing_provider,
        routing_available=provider is not None,
        profile="foot-walking" if settings.routing_provider == "openrouteservice" else None,
        attribution=provider.attribution if provider else None,
        fallback=(
            "When routing is unavailable, responses are straight-line estimates "
            "(method=straight_line_estimate) with no route geometry."
        ),
        walking_speed_mps=settings.walking_speed_mps,
        detour_factor=settings.walk_detour_factor,
        cache_ttl_seconds=settings.route_cache_ttl_seconds,
        max_route_straight_line_m=settings.routing_max_straight_line_m,
    )
