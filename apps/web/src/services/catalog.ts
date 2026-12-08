import { apiFetch } from "@/services/api-client";
import { roundCoordinate, type Origin } from "@/lib/location";
import type {
  Area,
  Category,
  MenuItem,
  PlaceDetail,
  PlaceListItem,
  PlaceListResponse,
  PlaceMapResponse,
  PlaceSort,
  PlaceStatus,
  RouteResponse,
  RoutingStatus,
} from "@/types/api";

export interface PlaceQuery {
  q?: string;
  area?: string;
  category?: string;
  budget?: number;
  status?: PlaceStatus[];
  sort?: PlaceSort;
  page?: number;
  /** In-memory origin; sent as rounded coordinates or an area slug. */
  origin?: Origin | null;
  maxWalkMinutes?: number;
}

export const PAGE_SIZE = 20;

/** Filter parameters shared by the list and the map (no sort, no paging). */
function filterParams(query: PlaceQuery): URLSearchParams {
  const params = new URLSearchParams();
  if (query.q) params.set("q", query.q);
  if (query.area) params.append("area", query.area);
  if (query.category) params.append("category", query.category);
  if (query.budget) params.set("budget_bdt", String(query.budget));
  for (const status of query.status ?? []) params.append("status", status);
  if (query.origin) {
    if (query.origin.kind === "area" && query.origin.areaSlug) {
      params.set("near_area", query.origin.areaSlug);
    } else {
      params.set("near_lat", String(roundCoordinate(query.origin.latitude)));
      params.set("near_lon", String(roundCoordinate(query.origin.longitude)));
    }
    if (query.maxWalkMinutes) params.set("max_walk_minutes", String(query.maxWalkMinutes));
  }
  return params;
}

export function placeQueryString(query: PlaceQuery): string {
  const params = filterParams(query);
  const sort = query.sort === "nearest" && !query.origin ? "name" : query.sort;
  if (sort && sort !== "name") params.set("sort", sort);
  params.set("limit", String(PAGE_SIZE));
  params.set("offset", String(((query.page ?? 1) - 1) * PAGE_SIZE));
  return params.toString();
}

export const listPlaces = (query: PlaceQuery, signal?: AbortSignal) =>
  apiFetch<PlaceListResponse>(`/places?${placeQueryString(query)}`, { signal });

/** Query for the map: the same filters as the list, without sort or paging. */
export const mapQueryString = (query: PlaceQuery): string => filterParams(query).toString();

/** Every matching place with coordinates, for the map (same filters, no paging). */
export const listMapPlaces = (query: PlaceQuery, signal?: AbortSignal) =>
  apiFetch<PlaceMapResponse>(`/map/places?${mapQueryString(query)}`, { signal });

export const getPlace = (slug: string, signal?: AbortSignal) =>
  apiFetch<PlaceDetail>(`/places/${encodeURIComponent(slug)}`, { signal });

export const getMenu = (slug: string, signal?: AbortSignal) =>
  apiFetch<{ place_slug: string; items: MenuItem[] }>(`/places/${encodeURIComponent(slug)}/menu`, {
    signal,
  });

export const listAreas = () => apiFetch<Area[]>("/areas");
export const listPlaceCategories = () => apiFetch<Category[]>("/place-categories");
export const listMealCategories = () => apiFetch<Category[]>("/meal-categories");

export function originQuery(origin: Origin, prefix: "near" | "from"): string {
  const params = new URLSearchParams();
  if (origin.kind === "area" && origin.areaSlug) params.set(`${prefix}_area`, origin.areaSlug);
  else {
    params.set(`${prefix}_lat`, String(roundCoordinate(origin.latitude)));
    params.set(`${prefix}_lon`, String(roundCoordinate(origin.longitude)));
  }
  return params.toString();
}

export const getWalkingRoute = (slug: string, origin: Origin) =>
  apiFetch<RouteResponse>(
    `/places/${encodeURIComponent(slug)}/walking-route?${originQuery(origin, "from")}`,
  );

export const getRoutingStatus = () => apiFetch<RoutingStatus>("/routing/status");

export interface PublicPrice {
  price_bdt: number;
  observed_at: string;
  verification_status: "verified" | "unverified" | "disputed" | string;
  is_current: boolean;
}

export const getPriceHistory = (slug: string, itemId: string, signal?: AbortSignal) =>
  apiFetch<{ item_id: string; item_name: string; prices: PublicPrice[] }>(
    `/places/${encodeURIComponent(slug)}/menu/${encodeURIComponent(itemId)}/prices`,
    { signal },
  );

/** Saved places (favourites) of the signed-in student. */
export const listFavorites = (signal?: AbortSignal) =>
  apiFetch<PlaceListItem[]>("/me/favorites", { signal });

export const saveFavorite = (slug: string) =>
  apiFetch<void>(`/me/favorites/${encodeURIComponent(slug)}`, { method: "PUT" });

export const removeFavorite = (slug: string) =>
  apiFetch<void>(`/me/favorites/${encodeURIComponent(slug)}`, { method: "DELETE" });
