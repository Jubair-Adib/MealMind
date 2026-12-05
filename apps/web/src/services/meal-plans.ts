import { apiFetch } from "@/services/api-client";
import type { MealIntention, MealTime, PlanOptions } from "@/types/api";

/** Student meal plans: non-binding "I will probably eat this" signals (no payment, no order). */
export const getPlanOptions = (signal?: AbortSignal) =>
  apiFetch<PlanOptions>("/meal-plans/options", { signal });

export const listMyPlans = (signal?: AbortSignal) =>
  apiFetch<MealIntention[]>("/me/meal-intentions", { signal });

export const savePlan = (day: string, meal: MealTime, placeId: string, itemId: string) =>
  apiFetch<MealIntention>(`/me/meal-intentions/${day}/${meal}`, {
    method: "PUT",
    json: { place_id: placeId, menu_item_id: itemId },
  });

export const withdrawPlan = (day: string, meal: MealTime) =>
  apiFetch<void>(`/me/meal-intentions/${day}/${meal}`, { method: "DELETE" });
