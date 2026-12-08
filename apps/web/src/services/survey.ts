import { apiFetch } from "@/services/api-client";
import type { FieldSurveyCandidates, SurveySummary } from "@/types/survey";

export const getSurveySummary = () => apiFetch<SurveySummary>("/survey/summary");

export const getFieldSurveyCandidates = () =>
  apiFetch<FieldSurveyCandidates>("/admin/survey/field-survey-candidates");

export const FACTOR_LABELS: Record<string, string> = {
  price: "Price",
  distance: "Distance",
  quality: "Food quality",
  hygiene: "Hygiene",
  environment: "Environment",
  rating: "Reviews",
};

export const pct = (share: number) => `${Math.round(share * 100)}%`;
