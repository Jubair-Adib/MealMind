import type {
  DataSource,
  PlaceStatus,
  PriceSummary,
  RecordVerification,
  Visibility,
} from "@/types/api";

const taka = new Intl.NumberFormat("en-IN", { maximumFractionDigits: 0 });
const dhakaDate = new Intl.DateTimeFormat("en-GB", {
  timeZone: "Asia/Dhaka",
  day: "numeric",
  month: "short",
  year: "numeric",
});

/** Whole Bangladeshi taka, e.g. "Tk 1,200". */
export function formatBdt(amount: number): string {
  return `Tk ${taka.format(amount)}`;
}

export function formatDate(iso: string | null | undefined): string {
  if (!iso) return "—";
  const date = new Date(iso);
  return Number.isNaN(date.getTime()) ? "—" : dhakaDate.format(date);
}

/** Price range from confirmed items only; never implies prices that were not collected. */
export function priceRangeLabel(prices: PriceSummary): string {
  if (prices.min_bdt === null || prices.max_bdt === null) return "Prices not collected yet";
  if (prices.min_bdt === prices.max_bdt) return formatBdt(prices.min_bdt);
  return `${formatBdt(prices.min_bdt)} – ${formatBdt(prices.max_bdt)}`;
}

export const STATUS_LABELS: Record<PlaceStatus, string> = {
  active: "Open",
  temporarily_closed: "Temporarily closed",
  permanently_closed: "Permanently closed",
};

export const SOURCE_LABELS: Record<DataSource, string> = {
  field_survey: "MealMind team visit",
  owner_submitted: "Owner",
  student_submitted: "Student report (unchecked)",
  admin_entered: "Admin entry",
  public_record: "Public record",
  synthetic_seed: "Synthetic (generated) data",
};

export const VERIFICATION_LABELS: Record<RecordVerification, string> = {
  verified: "Verified",
  unverified: "Not yet verified",
  disputed: "Details disputed",
};

export const VISIBILITY_LABELS: Record<Visibility, string> = {
  draft: "Draft",
  published: "Published",
  archived: "Archived",
};

export function verificationLine(
  status: RecordVerification,
  lastVerifiedAt: string | null,
): string {
  if (status === "verified" && lastVerifiedAt)
    return `Details verified ${formatDate(lastVerifiedAt)}`;
  return VERIFICATION_LABELS[status];
}
