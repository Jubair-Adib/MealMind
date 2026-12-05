import { apiFetch } from "@/services/api-client";
import type { BudgetOptions, BudgetPlan, BudgetPlanInput } from "@/types/api";

export const getBudgetPlan = (signal?: AbortSignal) =>
  apiFetch<BudgetPlan>("/me/budget-plan", { signal });

export const saveBudgetPlan = (input: BudgetPlanInput) =>
  apiFetch<BudgetPlan>("/me/budget-plan", { method: "PUT", json: input });

export const deleteBudgetPlan = () => apiFetch<BudgetPlan>("/me/budget-plan", { method: "DELETE" });

/** The server splits the budget (whole taka) and lists what each meal's amount buys. */
export function getBudgetOptions(input: BudgetPlanInput, signal?: AbortSignal) {
  const p = new URLSearchParams({ total_bdt: String(input.total_bdt), days: String(input.days) });
  for (const [meal, pct] of Object.entries(input.shares)) p.set(`${meal}_pct`, String(pct));
  return apiFetch<BudgetOptions>(`/budget-plan/options?${p.toString()}`, { signal });
}
