import type { DistanceInfo } from "@/types/api";

/**
 * Student location handling. Locations live in memory only (never localStorage, never the URL)
 * and are rounded to 4 decimals (~11 m) before being sent to the API.
 * The API re-validates everything; these checks only give fast, friendly feedback.
 */

export type OriginKind = "gps" | "pin" | "area";

export interface Origin {
  kind: OriginKind;
  latitude: number;
  longitude: number;
  /** GPS accuracy radius in meters (gps only). */
  accuracy?: number;
  areaSlug?: string;
  label: string;
}

/** Mirrors the API's default service box (GEO_* settings) around the University of Dhaka. */
export const SERVICE_AREA = { latMin: 23.66, latMax: 23.8, lonMin: 90.33, lonMax: 90.46 };
export const POOR_ACCURACY_M = 100;
export const WALK_MINUTE_CHOICES = [5, 10, 15, 20] as const;

export function inServiceArea(lat: number, lon: number): boolean {
  return (
    lat >= SERVICE_AREA.latMin &&
    lat <= SERVICE_AREA.latMax &&
    lon >= SERVICE_AREA.lonMin &&
    lon <= SERVICE_AREA.lonMax
  );
}

export function roundCoordinate(value: number): number {
  return Math.round(value * 10_000) / 10_000;
}

export type GeolocationProblem =
  "insecure_context" | "unsupported" | "denied" | "unavailable" | "timeout" | "outside_area";

export class GeolocationError extends Error {
  readonly problem: GeolocationProblem;
  constructor(problem: GeolocationProblem, message: string) {
    super(message);
    this.problem = problem;
  }
}

export const GEOLOCATION_MESSAGES: Record<GeolocationProblem, string> = {
  insecure_context:
    "Your browser only shares location on secure (https) pages. Choose an area or pick a point on the map instead.",
  unsupported:
    "This browser cannot share your location. Choose an area or pick a point on the map.",
  denied:
    "Location permission was denied. You can allow it in your browser settings, or choose an area or pick a point on the map.",
  unavailable:
    "Your location is unavailable right now (GPS or network). Try again outdoors, or choose an area.",
  timeout: "Finding your location took too long. Try again, or choose an area.",
  outside_area:
    "You appear to be outside the area MealMind covers (around the University of Dhaka). Choose an area or pick a point on the map.",
};

interface GeoEnv {
  isSecureContext: boolean;
  geolocation: Geolocation | undefined;
}

/** Ask the browser for the current position. Only call this after an explicit user action. */
export function requestCurrentLocation(
  env: GeoEnv = {
    isSecureContext: typeof window !== "undefined" && window.isSecureContext,
    geolocation: typeof navigator !== "undefined" ? navigator.geolocation : undefined,
  },
): Promise<Origin> {
  return new Promise((resolve, reject) => {
    if (!env.isSecureContext)
      return reject(
        new GeolocationError("insecure_context", GEOLOCATION_MESSAGES.insecure_context),
      );
    if (!env.geolocation)
      return reject(new GeolocationError("unsupported", GEOLOCATION_MESSAGES.unsupported));
    env.geolocation.getCurrentPosition(
      (position) => {
        const { latitude, longitude, accuracy } = position.coords;
        if (!inServiceArea(latitude, longitude)) {
          reject(new GeolocationError("outside_area", GEOLOCATION_MESSAGES.outside_area));
          return;
        }
        resolve({
          kind: "gps",
          latitude: roundCoordinate(latitude),
          longitude: roundCoordinate(longitude),
          accuracy: Math.round(accuracy),
          label: "Your current location",
        });
      },
      (error) => {
        const problem: GeolocationProblem =
          error.code === error.PERMISSION_DENIED
            ? "denied"
            : error.code === error.TIMEOUT
              ? "timeout"
              : "unavailable";
        reject(new GeolocationError(problem, GEOLOCATION_MESSAGES[problem]));
      },
      // No cached positions; we never watch or track movement.
      { enableHighAccuracy: true, timeout: 15_000, maximumAge: 0 },
    );
  });
}

export function formatDistance(meters: number): string {
  if (meters < 1000) return `${Math.round(meters / 10) * 10} m`;
  return `${(meters / 1000).toFixed(1)} km`;
}

/** Row label for a straight-line estimate; callers must also say it is an estimate. */
export function walkLabel(distance: DistanceInfo): string {
  const minutes = Math.max(1, Math.ceil(distance.estimated_walk_minutes));
  return `≈ ${formatDistance(distance.straight_line_m)} away · ~${minutes} min walk`;
}
