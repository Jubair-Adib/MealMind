import type { FactorKey } from "@/types/api";

export const FACTOR_LABELS: Record<FactorKey | "value", string> = {
  price: "Price",
  distance: "Distance",
  quality: "Food quality",
  hygiene: "Hygiene",
  environment: "Environment",
  rating: "Student reviews",
  value: "Value for money",
};

export const FACTOR_HINTS: Record<FactorKey, string> = {
  price: "Affordable items within your budget",
  distance: "How close it is to your starting point",
  quality: "Students' food-quality and taste ratings",
  hygiene: "Student impressions and team checklist — not an inspection",
  environment: "Seating, space, shade and noise",
  rating: "Overall student rating, adjusted for how many reviewed",
};

export const EXCLUSION_LABELS: Record<string, string> = {
  temporarily_closed: "temporarily closed",
  no_known_price: "no confirmed prices yet",
  over_budget: "nothing within your budget",
  no_vegetarian_option: "no vegetarian item within budget",
  no_location: "location not surveyed",
  too_far: "beyond your walking limit",
  not_acceptable: "rated below 3/5 by students",
  poor_hygiene: "hygiene evidence below 3/5",
};

export const IMPORTANCE_WORDS = ["Ignore", "Barely", "A little", "Somewhat", "Very", "Most"];

export function percent(value: number): string {
  return `${Math.round(value * 100)}%`;
}
