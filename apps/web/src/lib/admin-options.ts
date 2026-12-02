import { SOURCE_LABELS, STATUS_LABELS } from "@/lib/catalog-format";
import type { DataSource, PlaceStatus } from "@/types/api";

/** Real-data sources only: synthetic data enters exclusively through data/synthetic fixtures. */
export const REAL_SOURCES: DataSource[] = [
  "field_survey",
  "owner_submitted",
  "student_submitted",
  "admin_entered",
  "public_record",
];

export const sourceOptions = REAL_SOURCES.map((value) => ({ value, label: SOURCE_LABELS[value] }));

export const statusOptions = (Object.keys(STATUS_LABELS) as PlaceStatus[]).map((value) => ({
  value,
  label: STATUS_LABELS[value],
}));

/** <input type="datetime-local"> value -> ISO string in Asia/Dhaka (UTC+06:00, no DST). */
export function dhakaLocalToIso(value: string): string {
  return `${value.length === 16 ? `${value}:00` : value}+06:00`;
}

export function nowDhakaLocal(): string {
  const now = new Date(Date.now() + 6 * 3600 * 1000);
  return now.toISOString().slice(0, 16);
}

export const optional = (value: string): string | null => (value.trim() ? value.trim() : null);
