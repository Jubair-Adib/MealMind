import { apiFetch } from "@/services/api-client";
import type {
  CanteenDashboard,
  CanteenManager,
  DaySheet,
  DaySheetInput,
  DemandForecast,
  DemandPlace,
} from "@/types/api";

/** Canteen demand: admins (every canteen) and canteen managers (their assigned canteens). */
const base = "/admin/canteen-demand";

export const listDemandPlaces = (signal?: AbortSignal) =>
  apiFetch<DemandPlace[]>(`${base}/places`, { signal });

export const getDaySheet = (placeId: string, day: string, signal?: AbortSignal) =>
  apiFetch<DaySheet>(`${base}/places/${encodeURIComponent(placeId)}/days/${day}`, { signal });

export const saveDaySheet = (placeId: string, day: string, body: DaySheetInput) =>
  apiFetch<DaySheet>(`${base}/places/${encodeURIComponent(placeId)}/days/${day}`, {
    method: "PUT",
    json: body,
  });

export interface ForecastQuery {
  targetDate?: string;
  shortageCost: number;
  wasteCost: number;
}

export function getForecast(placeId: string, query: ForecastQuery, signal?: AbortSignal) {
  const params = new URLSearchParams({
    shortage_cost: String(query.shortageCost),
    waste_cost: String(query.wasteCost),
  });
  if (query.targetDate) params.set("target_date", query.targetDate);
  return apiFetch<DemandForecast>(
    `${base}/places/${encodeURIComponent(placeId)}/forecast?${params.toString()}`,
    { signal },
  );
}

const placePath = (placeId: string) => `${base}/places/${encodeURIComponent(placeId)}`;

export function getDashboard(placeId: string, day?: string, signal?: AbortSignal) {
  const query = day ? `?day=${day}` : "";
  return apiFetch<CanteenDashboard>(`${placePath(placeId)}/dashboard${query}`, { signal });
}

/** Admin only: who manages a canteen. */
export const listManagers = (placeId: string, signal?: AbortSignal) =>
  apiFetch<CanteenManager[]>(`${placePath(placeId)}/managers`, { signal });

export const assignManager = (placeId: string, email: string) =>
  apiFetch<CanteenManager[]>(`${placePath(placeId)}/managers`, {
    method: "POST",
    json: { email },
  });

export const removeManager = (placeId: string, userId: string) =>
  apiFetch<void>(`${placePath(placeId)}/managers/${encodeURIComponent(userId)}`, {
    method: "DELETE",
  });
