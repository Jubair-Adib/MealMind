"use client";

import { Footprints, Route } from "lucide-react";
import { useCallback, useEffect, useState } from "react";
import { useLocation } from "@/components/location/location-provider";
import { LocationSelector } from "@/components/location/location-selector";
import { MapConsent } from "@/components/map/map-consent";
import { PlaceMap } from "@/components/map/place-map";
import { Button } from "@/components/ui/button";
import { formatDate } from "@/lib/catalog-format";
import { formatDistance, inServiceArea, roundCoordinate, type Origin } from "@/lib/location";
import { ApiError } from "@/services/api-client";
import { getRoutingStatus, getWalkingRoute, listAreas } from "@/services/catalog";
import type {
  Area,
  FallbackReason,
  LocationMethod,
  PlaceDetail,
  RouteResponse,
  RoutingStatus,
} from "@/types/api";

const METHOD_LABELS: Record<LocationMethod, string> = {
  gps_phone: "measured on site with phone GPS",
  gps_device: "measured on site with a GPS device",
  surveyed_other: "surveyed on site",
  synthetic: "synthetic development coordinates — not a real location",
  external_reference: "taken from OpenStreetMap (approximate, not surveyed)",
  unspecified: "measurement method not recorded",
};

const PROVIDER_NAMES: Record<RoutingStatus["provider"], string> = {
  none: "no routing provider",
  openrouteservice: "openrouteservice (run by HeiGIT, Heidelberg)",
  test_fixture: "a local test fixture",
};

export const FALLBACK_MESSAGES: Record<FallbackReason, string> = {
  not_configured: "Route planning is not set up on this server.",
  too_far: "This place is too far away for route planning.",
  quota_protection: "Route planning is busy right now; try again in a minute.",
  timeout: "The route service did not answer in time.",
  provider_error: "The route service is unavailable.",
  no_route: "The route service found no walking route between these points.",
  quota_exceeded: "The route service's usage limit has been reached.",
  invalid_response: "The route service returned an unusable answer.",
};

export function provenanceLine(place: PlaceDetail): string {
  const method = place.location_method ?? "unspecified";
  const label =
    method === "synthetic" && place.synthetic_dataset === "demo"
      ? "fictional demo coordinates — not a real location"
      : METHOD_LABELS[method];
  const parts = [`Entrance location ${label}`];
  if (place.location_accuracy_m) parts.push(`±${place.location_accuracy_m} m`);
  if (place.location_observed_at) parts.push(`recorded ${formatDate(place.location_observed_at)}`);
  return parts.join(" · ");
}

function originKey(origin: Origin | null): string {
  if (!origin) return "";
  return origin.kind === "area"
    ? `area:${origin.areaSlug ?? ""}`
    : `${roundCoordinate(origin.latitude)},${roundCoordinate(origin.longitude)}`;
}

type RouteState =
  | { key: string; kind: "loading" }
  | { key: string; kind: "ready"; route: RouteResponse }
  | { key: string; kind: "error"; message: string };

/** "Getting there": choose a start, then a routed path or a clearly labelled estimate. */
export function GettingThere({ place }: { place: PlaceDetail }) {
  const { origin, setOrigin } = useLocation();
  const [areas, setAreas] = useState<Area[]>([]);
  const [status, setStatus] = useState<RoutingStatus | null>(null);
  const [route, setRoute] = useState<RouteState | null>(null);
  const [pinMode, setPinMode] = useState(false);
  const [pinMessage, setPinMessage] = useState<string | null>(null);
  const hasLocation = place.latitude !== null && place.longitude !== null;

  useEffect(() => {
    if (!hasLocation) return;
    listAreas()
      .then(setAreas)
      .catch(() => undefined);
    getRoutingStatus()
      .then(setStatus)
      .catch(() => undefined);
  }, [hasLocation]);

  const onPick = useCallback(
    (lat: number, lon: number) => {
      if (!inServiceArea(lat, lon)) {
        setPinMessage("That point is outside the area MealMind covers. Pick a point near campus.");
        return;
      }
      setPinMessage(null);
      setPinMode(false);
      setOrigin({
        kind: "pin",
        latitude: roundCoordinate(lat),
        longitude: roundCoordinate(lon),
        label: "Point picked on the map",
      });
    },
    [setOrigin],
  );

  if (place.latitude === null || place.longitude === null) {
    return (
      <section aria-labelledby="route-heading" className="space-y-2">
        <h2 id="route-heading" className="text-xl font-bold">
          Getting there
        </h2>
        <p className="text-sm text-muted-foreground">
          This place&apos;s location has not been surveyed yet, so distances and walking routes are
          not available. Use the address above.
        </p>
      </section>
    );
  }

  const key = originKey(origin);
  const current = route && route.key === key ? route : null;
  const shownRoute =
    current?.kind === "ready" && current.route.method === "routed" && current.route.geometry
      ? current.route.geometry.coordinates
      : null;

  async function showRoute() {
    if (!origin) return;
    const requestKey = key;
    setRoute({ key: requestKey, kind: "loading" });
    try {
      const result = await getWalkingRoute(place.slug, origin);
      setRoute({ key: requestKey, kind: "ready", route: result });
    } catch (error) {
      setRoute({
        key: requestKey,
        kind: "error",
        message: error instanceof ApiError ? error.message : "Could not get walking directions.",
      });
    }
  }

  return (
    <section aria-labelledby="route-heading" className="space-y-4">
      <h2 id="route-heading" className="text-xl font-bold">
        Getting there
      </h2>
      <p className="text-sm text-muted-foreground">{provenanceLine(place)}</p>
      <div className="grid gap-4 md:grid-cols-[minmax(0,1fr)_minmax(0,1.4fr)] lg:grid-cols-1">
        <div className="space-y-4">
          <LocationSelector
            areas={areas}
            idPrefix="route"
            pinActive={pinMode}
            onRequestPin={() => {
              setPinMode((on) => !on);
              setPinMessage(null);
            }}
          />
          {pinMessage ? (
            <p role="alert" className="text-sm text-amber-800 dark:text-amber-300">
              {pinMessage}
            </p>
          ) : null}
          <div className="space-y-2">
            <Button
              type="button"
              className="h-10"
              onClick={showRoute}
              disabled={!origin || current?.kind === "loading"}
            >
              <Route className="size-4" aria-hidden="true" />
              {current?.kind === "loading" ? "Finding a route…" : "Show walking route"}
            </Button>
            <p className="text-xs text-muted-foreground">
              {status?.routing_available
                ? `MealMind's server sends your starting point (rounded to about 10 m) and this place's location to ${PROVIDER_NAMES[status.provider]} to plan a walking route. Your account is never sent.`
                : "Route planning is not available on this server, so you will see a straight-line estimate instead of a route."}
            </p>
          </div>
          <RouteSummary state={current} />
        </div>
        <MapConsent>
          <PlaceMap
            places={[
              {
                id: place.id,
                name: place.name,
                latitude: place.latitude,
                longitude: place.longitude,
                isSynthetic: place.is_synthetic,
              },
            ]}
            selectedId={place.id}
            origin={origin}
            route={shownRoute}
            onPick={pinMode ? onPick : undefined}
            label={
              pinMode
                ? `Map around ${place.name}. Tap the map to set your starting point.`
                : `Map showing ${place.name}${shownRoute ? " and the walking route" : ""}`
            }
            className="h-72 sm:h-80"
          />
        </MapConsent>
      </div>
    </section>
  );
}

function RouteSummary({ state }: { state: RouteState | null }) {
  if (!state || state.kind === "loading") return null;
  if (state.kind === "error") {
    return (
      <p role="alert" className="text-sm text-destructive">
        {state.message}
      </p>
    );
  }
  const { route } = state;
  if (route.method === "routed") {
    return (
      <div
        className="space-y-1 rounded-lg border p-3 text-sm"
        role="status"
        data-testid="route-summary"
      >
        <p className="flex items-center gap-1.5 font-medium">
          <Route className="size-4 text-blue-600" aria-hidden="true" />
          Walking route: {formatDistance(route.distance_m)} · about {route.duration_minutes} min
        </p>
        <p className="text-xs text-muted-foreground">
          Pedestrian route; walking time is the provider&apos;s estimate. Straight-line distance{" "}
          {formatDistance(route.straight_line_m)}.
        </p>
        <p className="text-xs text-muted-foreground">{route.attribution ?? route.provider}</p>
      </div>
    );
  }
  return (
    <div
      className="space-y-1 rounded-(--radius-surface) border border-dashed p-3 text-sm"
      role="status"
      data-testid="route-summary"
    >
      <p className="flex items-center gap-1.5 font-medium">
        <Footprints className="size-4 text-muted-foreground" aria-hidden="true" />≈{" "}
        {formatDistance(route.straight_line_m)} straight-line · ~{route.duration_minutes} min walk
        (estimate)
      </p>
      <p className="text-xs text-muted-foreground">
        This is not a route: no path is drawn.{" "}
        {route.fallback_reason ? FALLBACK_MESSAGES[route.fallback_reason] : ""} The estimate adds{" "}
        {route.assumptions
          ? `${Math.round((route.assumptions.detour_factor - 1) * 100)}% for streets and assumes ${(route.assumptions.walking_speed_mps * 3.6).toFixed(1)} km/h`
          : "an allowance for streets"}
        .
      </p>
    </div>
  );
}
