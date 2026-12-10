"use client";

import "leaflet/dist/leaflet.css";
import type * as Leaflet from "leaflet";
import { useEffect, useRef, useState } from "react";
import type { Origin } from "@/lib/location";
import { SERVICE_AREA_CENTER, tileConfig } from "@/lib/map-config";
import type { SyntheticDataset } from "@/types/api";

export interface MapPlace {
  id: string;
  name: string;
  latitude: number;
  longitude: number;
  isSynthetic: boolean;
  syntheticDataset?: SyntheticDataset | null;
}

interface PlaceMapProps {
  places: MapPlace[];
  selectedId?: string | null;
  onSelect?: (id: string) => void;
  origin?: Origin | null;
  /** When set, clicking the map places a location pin. */
  onPick?: (lat: number, lon: number) => void;
  /** Routed path in GeoJSON order [lon, lat]. Never pass estimates here. */
  route?: [number, number][] | null;
  label: string;
  className?: string;
}

const REAL = { color: "#0f766e", fillColor: "#14b8a6" };
const SYNTHETIC = { color: "#6b7280", fillColor: "#d1d5db", dashArray: "4 3" };

function tooltip(text: string): HTMLElement {
  const span = document.createElement("span");
  span.textContent = text; // never HTML: place names are user-provided data
  return span;
}

/** Leaflet map rendered only in the browser (Leaflet needs `window`; no SSR). */
export function PlaceMap({
  places,
  selectedId,
  onSelect,
  origin,
  onPick,
  route,
  label,
  className,
}: PlaceMapProps) {
  const container = useRef<HTMLDivElement>(null);
  const mapRef = useRef<Leaflet.Map | null>(null);
  const layerRef = useRef<Leaflet.LayerGroup | null>(null);
  const libRef = useRef<typeof Leaflet | null>(null);
  const markersRef = useRef(new Map<string, Leaflet.CircleMarker>());
  const [ready, setReady] = useState(false);
  const [tileErrors, setTileErrors] = useState(0);
  const [tilesLoaded, setTilesLoaded] = useState(false);
  const [loadError, setLoadError] = useState(false);

  useEffect(() => {
    let cancelled = false;
    import("leaflet")
      .then((mod) => {
        const L = ((mod as unknown as { default?: typeof Leaflet }).default ??
          mod) as typeof Leaflet;
        if (cancelled || !container.current) return;
        const config = tileConfig();
        const map = L.map(container.current, { zoomControl: true }).setView(
          SERVICE_AREA_CENTER,
          15,
        );
        const tiles = L.tileLayer(config.url, {
          maxZoom: config.maxZoom,
          attribution: config.attribution,
        });
        tiles.on("tileerror", () => setTileErrors((n) => n + 1));
        tiles.on("tileload", () => setTilesLoaded(true));
        tiles.addTo(map);
        libRef.current = L;
        mapRef.current = map;
        layerRef.current = L.layerGroup().addTo(map);
        setReady(true);
      })
      .catch(() => setLoadError(true));
    return () => {
      cancelled = true;
      mapRef.current?.remove();
      mapRef.current = null;
    };
  }, []);

  // Markers, origin and route.
  useEffect(() => {
    const L = libRef.current;
    const layer = layerRef.current;
    const map = mapRef.current;
    if (!ready || !L || !layer || !map) return;
    layer.clearLayers();
    markersRef.current.clear();
    const bounds: Leaflet.LatLngExpression[] = [];
    for (const place of places) {
      const selected = place.id === selectedId;
      const style = place.isSynthetic ? SYNTHETIC : REAL;
      const marker = L.circleMarker([place.latitude, place.longitude], {
        ...style,
        radius: selected ? 11 : 7,
        weight: selected ? 4 : 2,
        fillOpacity: 0.85,
      });
      const labelText =
        place.syntheticDataset === "dev_fixture" ? `${place.name} (DEV data)` : place.name;
      marker.bindTooltip(tooltip(labelText));
      marker.on("click", () => onSelect?.(place.id));
      marker.addTo(layer);
      markersRef.current.set(place.id, marker);
      bounds.push([place.latitude, place.longitude]);
    }
    if (origin) {
      if (origin.accuracy) {
        L.circle([origin.latitude, origin.longitude], {
          radius: origin.accuracy,
          color: "#2563eb",
          weight: 1,
          fillOpacity: 0.08,
        }).addTo(layer);
      }
      L.circleMarker([origin.latitude, origin.longitude], {
        radius: 8,
        color: "#ffffff",
        weight: 3,
        fillColor: "#2563eb",
        fillOpacity: 1,
      })
        .bindTooltip(tooltip(origin.label))
        .addTo(layer);
      bounds.push([origin.latitude, origin.longitude]);
    }
    if (route && route.length > 1) {
      const latLngs = route.map(([lon, lat]) => [lat, lon] as [number, number]);
      L.polyline(latLngs, { color: "#2563eb", weight: 5, opacity: 0.8 }).addTo(layer);
      bounds.push(...latLngs);
    }
    if (bounds.length === 1) map.setView(bounds[0] as Leaflet.LatLngExpression, 16);
    else if (bounds.length > 1)
      map.fitBounds(L.latLngBounds(bounds), { padding: [24, 24], maxZoom: 17 });
    // Selection changes must not re-fit the view.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [ready, places, origin, route]);

  // Selection highlight without re-fitting.
  useEffect(() => {
    if (!ready) return;
    for (const [id, marker] of markersRef.current) {
      const selected = id === selectedId;
      marker.setRadius(selected ? 11 : 7);
      marker.setStyle({ weight: selected ? 4 : 2 });
      if (selected) marker.bringToFront();
    }
  }, [ready, selectedId, places]);

  // Pin placement.
  useEffect(() => {
    const map = mapRef.current;
    if (!ready || !map || !onPick) return;
    const handler = (event: Leaflet.LeafletMouseEvent) =>
      onPick(event.latlng.lat, event.latlng.lng);
    map.on("click", handler);
    map.getContainer().style.cursor = "crosshair";
    return () => {
      map.off("click", handler);
      map.getContainer().style.cursor = "";
    };
  }, [ready, onPick]);

  const tilesFailed = tileErrors >= 3 && !tilesLoaded;
  return (
    <div className={`relative overflow-hidden rounded-lg border ${className ?? "h-80"}`}>
      <div
        ref={container}
        role="region"
        aria-label={label}
        className="h-full w-full"
        data-testid="place-map"
      />
      {!ready && !loadError ? (
        <p
          role="status"
          className="absolute inset-0 flex items-center justify-center bg-muted/60 text-sm"
        >
          Loading map…
        </p>
      ) : null}
      {loadError ? (
        <p
          role="alert"
          className="absolute inset-0 flex items-center justify-center bg-muted p-4 text-center text-sm"
        >
          The map could not be loaded. The list view still works.
        </p>
      ) : null}
      {tilesFailed ? (
        <p
          role="status"
          className="absolute inset-x-2 top-2 z-[1000] rounded-md bg-background/95 p-2 text-xs shadow"
        >
          Map background unavailable (tile provider not reachable). Markers and distances still
          work.
        </p>
      ) : null}
    </div>
  );
}
