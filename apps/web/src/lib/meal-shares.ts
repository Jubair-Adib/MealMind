import type { BudgetMeal, MealShares } from "@/types/api";

export const MEALS: BudgetMeal[] = ["breakfast", "lunch", "snacks", "dinner"];

/**
 * Input handling for the share sliders: set one meal's share and spread the rest over the
 * other meals in proportion to their current shares (equally if they are all 0), in whole
 * percent, so the four always add up to 100. The taka split itself is done by the API.
 */
export function setShare(shares: MealShares, meal: BudgetMeal, value: number): MealShares {
  const v = Math.max(0, Math.min(100, Math.round(value)));
  const others = MEALS.filter((m) => m !== meal);
  const rest = 100 - v;
  const sum = others.reduce((s, m) => s + shares[m], 0);
  // Exact integer arithmetic: weight / base of `rest` for each other meal.
  const base = sum > 0 ? sum : others.length;
  const parts = others.map((m, i) => {
    const num = rest * (sum > 0 ? shares[m] : 1);
    return { m, i, floor: Math.floor(num / base), rem: num % base };
  });
  const out = { ...shares, [meal]: v } as MealShares;
  let left = rest - parts.reduce((s, p) => s + p.floor, 0);
  for (const p of parts) out[p.m] = p.floor;
  for (const p of [...parts].sort((a, b) => b.rem - a.rem || a.i - b.i)) {
    if (left <= 0) break;
    out[p.m] += 1;
    left -= 1;
  }
  return out;
}
