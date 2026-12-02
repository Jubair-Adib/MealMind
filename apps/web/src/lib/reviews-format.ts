import type { ReportReason, Review, ReviewStatus } from "@/types/api";

export const REPORT_REASONS: { value: ReportReason; label: string }[] = [
  { value: "spam", label: "Spam or advertising" },
  { value: "offensive", label: "Offensive or abusive" },
  { value: "false_information", label: "False or misleading" },
  { value: "conflict_of_interest", label: "Written by the owner or a competitor" },
  { value: "privacy", label: "Shares someone's personal information" },
  { value: "other", label: "Something else" },
];

export const REVIEW_STATUS_LABELS: Record<ReviewStatus, string> = {
  published: "Published",
  pending: "On hold for moderation",
  hidden: "Hidden by a moderator",
  removed: "Removed",
  withdrawn: "Withdrawn by you",
};

export const DIMENSIONS = [
  { key: "taste", field: "rating_taste", label: "Taste" },
  { key: "food_quality", field: "rating_food_quality", label: "Food quality" },
  { key: "hygiene", field: "rating_hygiene", label: "Hygiene (student impression)" },
  { key: "environment", field: "rating_environment", label: "Environment" },
  { key: "value", field: "rating_value", label: "Value for money" },
] as const;

export function formatMean(mean: number | null): string {
  return mean === null ? "—" : mean.toFixed(1);
}

export function countLabel(n: number, one: string, many = `${one}s`): string {
  return `${n.toLocaleString("en-US")} ${n === 1 ? one : many}`;
}

/** Badge text describing who wrote a review -- never overstates verification. */
export function authorBadge(
  review: Review,
): { label: string; tone: "verified" | "demo" | "dev" } | null {
  if (review.author.is_verified_du_student)
    return { label: "Verified DU student", tone: "verified" };
  if (review.author.synthetic_dataset === "demo") {
    return review.author.simulated_verified
      ? { label: "Demo reviewer · simulated verified", tone: "demo" }
      : { label: "Demo reviewer", tone: "demo" };
  }
  if (review.author.is_synthetic) return { label: "DEV test account", tone: "dev" };
  return null;
}

export function todayInDhaka(now: Date = new Date()): string {
  return new Intl.DateTimeFormat("en-CA", { timeZone: "Asia/Dhaka" }).format(now);
}
