import { apiFetch } from "@/services/api-client";
import type { ComboResponse, FoodGroup } from "@/types/api";

/** Cheapest combo per place covering the wanted food groups within a hard budget. */
export function getCombos(budget: number, groups: FoodGroup[], signal?: AbortSignal) {
  const params = new URLSearchParams({ budget_bdt: String(budget), limit: "6" });
  for (const g of groups) params.append("groups", g);
  return apiFetch<ComboResponse>(`/meal-combos?${params.toString()}`, { signal });
}
