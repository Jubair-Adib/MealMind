import type { MealTime } from "@/types/api";

export const MEAL_LABEL: Record<MealTime, string> = {
  breakfast: "Breakfast",
  lunch: "Lunch",
  snacks: "Snacks & drinks",
  dinner: "Dinner",
};

const dayFormat = new Intl.DateTimeFormat("en-GB", {
  weekday: "long",
  day: "numeric",
  month: "long",
  year: "numeric",
  timeZone: "UTC",
});

/** A calendar date (YYYY-MM-DD, already a Dhaka service day) as "Tuesday, 1 December 2026". */
export function formatDay(iso: string): string {
  const date = new Date(`${iso}T00:00:00Z`);
  return Number.isNaN(date.getTime()) ? iso : dayFormat.format(date);
}

/** Today's date in Asia/Dhaka as YYYY-MM-DD. */
export function todayInDhaka(): string {
  return new Intl.DateTimeFormat("en-CA", { timeZone: "Asia/Dhaka" }).format(new Date());
}
