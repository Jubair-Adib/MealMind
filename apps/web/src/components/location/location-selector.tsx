"use client";

import { Crosshair, LocateFixed, MapPin, X } from "lucide-react";
import { useState } from "react";
import { useLocation } from "@/components/location/location-provider";
import { Button } from "@/components/ui/button";
import { Label } from "@/components/ui/label";
import {
  GeolocationError,
  POOR_ACCURACY_M,
  requestCurrentLocation,
  type Origin,
} from "@/lib/location";
import type { Area } from "@/types/api";

const selectClass =
  "h-10 w-full rounded-lg border border-input bg-background px-2.5 text-base outline-none focus-visible:border-ring focus-visible:ring-3 focus-visible:ring-ring/50 md:text-sm";

export function originSummary(origin: Origin): string {
  if (origin.kind === "gps")
    return origin.accuracy ? `${origin.label} (±${origin.accuracy} m)` : origin.label;
  return origin.label;
}

/**
 * Three ways to choose where distances are measured from. Nothing is stored: the choice lives
 * in memory for this visit only.
 */
export function LocationSelector({
  areas,
  onRequestPin,
  pinActive = false,
  idPrefix = "loc",
}: {
  areas: Area[];
  onRequestPin?: () => void;
  pinActive?: boolean;
  idPrefix?: string;
}) {
  const { origin, setOrigin } = useLocation();
  const [locating, setLocating] = useState(false);
  const [message, setMessage] = useState<string | null>(null);

  async function useMyLocation() {
    setLocating(true);
    setMessage(null);
    try {
      const position = await requestCurrentLocation();
      setOrigin(position);
      if (position.accuracy && position.accuracy > POOR_ACCURACY_M) {
        setMessage(
          `Your location is approximate (±${position.accuracy} m), so distances may be off. You can pick a point on the map instead.`,
        );
      }
    } catch (error) {
      setMessage(
        error instanceof GeolocationError ? error.message : "Could not get your location.",
      );
    } finally {
      setLocating(false);
    }
  }

  function chooseArea(slug: string) {
    setMessage(null);
    const area = areas.find((a) => a.slug === slug);
    if (!area) return setOrigin(null);
    if (area.latitude === null || area.longitude === null) return;
    setOrigin({
      kind: "area",
      areaSlug: area.slug,
      latitude: area.latitude,
      longitude: area.longitude,
      label: area.is_synthetic ? `${area.name} (DEV data)` : area.name,
    });
  }

  const withCoords = areas.filter((a) => a.has_coordinates);
  const withoutCoords = areas.filter((a) => !a.has_coordinates);

  return (
    <fieldset className="space-y-3">
      <legend className="text-sm font-medium">Distances from</legend>
      <div className="flex flex-wrap gap-2">
        <Button
          type="button"
          variant="outline"
          className="h-10"
          onClick={useMyLocation}
          disabled={locating}
        >
          <LocateFixed className="size-4" aria-hidden="true" />
          {locating ? "Locating…" : "Use my location"}
        </Button>
        {onRequestPin ? (
          <Button
            type="button"
            variant={pinActive ? "default" : "outline"}
            className="h-10"
            aria-pressed={pinActive}
            onClick={onRequestPin}
          >
            <Crosshair className="size-4" aria-hidden="true" />
            {pinActive ? "Tap the map…" : "Pick on map"}
          </Button>
        ) : null}
      </div>
      <div className="space-y-1.5">
        <Label htmlFor={`${idPrefix}-area`}>Or choose an area</Label>
        <select
          id={`${idPrefix}-area`}
          className={selectClass}
          value={origin?.kind === "area" ? (origin.areaSlug ?? "") : ""}
          onChange={(e) => chooseArea(e.target.value)}
        >
          <option value="">{origin?.kind === "area" ? "None" : "Select an area…"}</option>
          {withCoords.map((a) => (
            <option key={a.slug} value={a.slug}>
              {a.is_synthetic ? `${a.name} (DEV data)` : a.name}
            </option>
          ))}
          {withoutCoords.map((a) => (
            <option key={a.slug} value={a.slug} disabled>
              {a.name} — location not surveyed yet
            </option>
          ))}
        </select>
      </div>
      {origin ? (
        <p className="flex flex-wrap items-center gap-2 text-sm" role="status">
          <MapPin className="size-4 text-blue-600" aria-hidden="true" />
          <span>
            From: <span className="font-medium">{originSummary(origin)}</span>
          </span>
          <Button
            type="button"
            variant="ghost"
            size="sm"
            onClick={() => {
              setOrigin(null);
              setMessage(null);
            }}
          >
            <X className="size-4" aria-hidden="true" /> Clear
          </Button>
        </p>
      ) : null}
      {message ? (
        <p role="alert" className="text-sm text-amber-800 dark:text-amber-300">
          {message}
        </p>
      ) : null}
      <p className="text-xs text-muted-foreground">
        Your location is used only for this visit and is never saved. Distances are sent to MealMind
        rounded to about 10 m.
      </p>
    </fieldset>
  );
}
