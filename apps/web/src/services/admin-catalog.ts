import { apiFetch } from "@/services/api-client";
import type {
  AdminMenuItem,
  AdminPlace,
  AdminPlaceListItem,
  DataSource,
  Page,
  PlaceInput,
  PriceHistoryEntry,
  Visibility,
} from "@/types/api";

const id = encodeURIComponent;

export const listAdminPlaces = (q: string, visibility: Visibility | "", offset = 0) => {
  const params = new URLSearchParams({ limit: "20", offset: String(offset) });
  if (q) params.set("q", q);
  if (visibility) params.set("visibility", visibility);
  return apiFetch<Page<AdminPlaceListItem>>(`/admin/places?${params.toString()}`);
};

export const getAdminPlace = (placeId: string) =>
  apiFetch<AdminPlace>(`/admin/places/${id(placeId)}`);

export const createPlace = (input: PlaceInput) =>
  apiFetch<AdminPlace>("/admin/places", { method: "POST", json: input });

export const updatePlace = (
  placeId: string,
  input: Partial<PlaceInput> & { verification_status?: "unverified" | "disputed" },
) => apiFetch<AdminPlace>(`/admin/places/${id(placeId)}`, { method: "PATCH", json: input });

export type LifecycleAction = "publish" | "unpublish" | "archive" | "restore";
export const placeLifecycle = (placeId: string, action: LifecycleAction) =>
  apiFetch<AdminPlace>(`/admin/places/${id(placeId)}/${action}`, { method: "POST" });

export const verifyPlace = (placeId: string, note: string) =>
  apiFetch<AdminPlace>(`/admin/places/${id(placeId)}/verify`, { method: "POST", json: { note } });

export const listAdminMenu = (placeId: string) =>
  apiFetch<AdminMenuItem[]>(`/admin/places/${id(placeId)}/menu-items`);

export interface MenuItemInput {
  name: string;
  description: string | null;
  meal_category_slug: string | null;
  is_available: boolean;
  is_vegetarian: boolean | null;
  dietary_notes: string | null;
  dietary_info_source: DataSource | null;
  data_source: DataSource;
  external_ref?: string | null;
  price?: { price_bdt: number; observed_at: string; verified: boolean; note?: string | null };
}

export const createMenuItem = (placeId: string, input: MenuItemInput) =>
  apiFetch<AdminMenuItem>(`/admin/places/${id(placeId)}/menu-items`, {
    method: "POST",
    json: input,
  });

export const updateMenuItem = (itemId: string, input: Partial<MenuItemInput>) =>
  apiFetch<AdminMenuItem>(`/admin/menu-items/${id(itemId)}`, { method: "PATCH", json: input });

export const recordPrice = (
  itemId: string,
  input: {
    price_bdt: number;
    observed_at: string;
    data_source: DataSource;
    verified: boolean;
    note: string | null;
  },
) =>
  apiFetch<AdminMenuItem>(`/admin/menu-items/${id(itemId)}/prices`, {
    method: "POST",
    json: input,
  });

export const priceHistory = (itemId: string) =>
  apiFetch<PriceHistoryEntry[]>(`/admin/menu-items/${id(itemId)}/prices`);

export const clearPrice = (itemId: string, reason: string) =>
  apiFetch<AdminMenuItem>(`/admin/menu-items/${id(itemId)}/price/clear`, {
    method: "POST",
    json: { reason },
  });

export const setMenuItemArchived = (itemId: string, archived: boolean) =>
  apiFetch<AdminMenuItem>(`/admin/menu-items/${id(itemId)}/${archived ? "archive" : "restore"}`, {
    method: "POST",
  });

export interface ObservationInput {
  observed_at: string;
  collector_code: string | null;
  hygiene_rating: number | null;
  environment_rating: number | null;
  handwashing_available: boolean | null;
  drinking_water_visible: boolean | null;
  seating_available: boolean | null;
  shaded_or_indoor: boolean | null;
  notes: string | null;
  data_source: DataSource;
}

export const createObservation = (placeId: string, input: ObservationInput) =>
  apiFetch<unknown>(`/admin/places/${id(placeId)}/observations`, { method: "POST", json: input });
