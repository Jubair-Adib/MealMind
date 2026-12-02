/**
 * Map tile configuration (public, browser-side). Defaults to the OpenStreetMap standard tile
 * server, which is free but best-effort and must not be used for heavy traffic or bulk/offline
 * downloads (OSMF tile usage policy). Production deployments should configure another
 * OSM-compatible provider via NEXT_PUBLIC_MAP_TILE_URL / NEXT_PUBLIC_MAP_ATTRIBUTION.
 */
export const DEFAULT_TILE_URL = "https://tile.openstreetmap.org/{z}/{x}/{y}.png";
export const DEFAULT_ATTRIBUTION =
  '&copy; <a href="https://www.openstreetmap.org/copyright" target="_blank" rel="noopener noreferrer">OpenStreetMap</a> contributors';

/** Initial camera position only (centre of the service area) — not a place coordinate. */
export const SERVICE_AREA_CENTER: [number, number] = [23.73, 90.395];

export interface TileConfig {
  url: string;
  attribution: string;
  maxZoom: number;
}

export function isValidTileUrl(url: string): boolean {
  try {
    const parsed = new URL(url.replace("{s}", "a").replace(/\{[xyz]\}/g, "0"));
    return parsed.protocol === "https:" && ["{z}", "{x}", "{y}"].every((p) => url.includes(p));
  } catch {
    return false;
  }
}

export function tileConfig(
  url = process.env.NEXT_PUBLIC_MAP_TILE_URL,
  attribution = process.env.NEXT_PUBLIC_MAP_ATTRIBUTION,
): TileConfig {
  const valid = url && isValidTileUrl(url);
  return {
    url: valid ? url : DEFAULT_TILE_URL,
    // Attribution is mandatory; a custom URL without its own attribution keeps the OSM credit.
    attribution: valid && attribution ? attribution : DEFAULT_ATTRIBUTION,
    maxZoom: 19,
  };
}
