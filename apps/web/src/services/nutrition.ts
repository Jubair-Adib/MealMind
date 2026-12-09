import { apiFetch } from "@/services/api-client";
import type {
  AdminMenuItem,
  HealthTag,
  HealthyItemsResponse,
  HealthySort,
  NutritionInput,
} from "@/types/api";

export interface HealthyQuery {
  filters: HealthTag[];
  budget?: number;
  verifiedOnly?: boolean;
  sort?: HealthySort;
  offset?: number;
}

export const HEALTHY_PAGE = 20;

export function getHealthyItems(q: HealthyQuery, signal?: AbortSignal) {
  const p = new URLSearchParams({ limit: String(HEALTHY_PAGE), offset: String(q.offset ?? 0) });
  for (const f of q.filters) p.append("filters", f);
  if (q.budget) p.set("budget_bdt", String(q.budget));
  if (q.verifiedOnly) p.set("verified_only", "true");
  if (q.sort && q.sort !== "price") p.set("sort", q.sort);
  return apiFetch<HealthyItemsResponse>(`/healthy-items?${p.toString()}`, { signal });
}

/** Admin: record or replace an item's nutrition per serving (basis and source required). */
export const saveNutrition = (itemId: string, input: NutritionInput) =>
  apiFetch<AdminMenuItem>(`/admin/menu-items/${itemId}/nutrition`, { method: "PUT", json: input });

export const deleteNutrition = (itemId: string) =>
  apiFetch<AdminMenuItem>(`/admin/menu-items/${itemId}/nutrition`, { method: "DELETE" });
