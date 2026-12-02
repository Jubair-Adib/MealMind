"""Distance and walking-time estimation (pure functions, no I/O).

Two distinct quantities are never mixed:

* **straight-line distance** — great-circle distance between two WGS84 points. In database
  queries it comes from PostGIS ``ST_Distance(geography, geography)`` (WGS84 spheroid, meters);
  in Python it is the haversine formula below (mean Earth radius; differs from the spheroid
  by < 0.5 %).
* **routed walking distance** — the length of an actual pedestrian route from a routing
  provider. Only that may be called a "walking route".

Walking-time *estimates* derived from straight-line distance use two documented assumptions:
``estimated_walk_m = straight_line_m * detour_factor`` and
``minutes = estimated_walk_m / walking_speed_mps / 60``.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

from mealmind_api.core.config import Settings

EARTH_MEAN_RADIUS_M = 6_371_008.8  # IUGG mean radius


def haversine_m(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Great-circle distance in meters (haversine, spherical Earth)."""
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlmb = math.radians(lon2 - lon1)
    a = math.sin(dphi / 2) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(dlmb / 2) ** 2
    return 2 * EARTH_MEAN_RADIUS_M * math.asin(min(1.0, math.sqrt(a)))


@dataclass(frozen=True)
class WalkEstimate:
    straight_line_m: float
    estimated_walk_m: float
    estimated_minutes: float


def estimate_walk(straight_line_m: float, settings: Settings) -> WalkEstimate:
    walk_m = straight_line_m * settings.walk_detour_factor
    return WalkEstimate(
        straight_line_m=straight_line_m,
        estimated_walk_m=walk_m,
        estimated_minutes=walk_m / settings.walking_speed_mps / 60,
    )


def max_straight_line_for_minutes(minutes: float, settings: Settings) -> float:
    """Largest straight-line distance whose *estimated* walking time fits in ``minutes``."""
    return minutes * 60 * settings.walking_speed_mps / settings.walk_detour_factor


def round_coordinate(value: float, settings: Settings) -> float:
    return round(value, settings.location_round_decimals)


def in_service_area(settings: Settings, lat: float, lon: float) -> bool:
    return (
        settings.geo_lat_min <= lat <= settings.geo_lat_max
        and settings.geo_lon_min <= lon <= settings.geo_lon_max
    )


def minutes_label(minutes: float) -> int:
    """Whole minutes, rounded up (a 0.2-minute walk is shown as 1 minute)."""
    return max(1, math.ceil(minutes - 1e-9))
