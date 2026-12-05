import { roundCoordinate, type Origin } from "@/lib/location";
import { apiFetch } from "@/services/api-client";
import type {
  CampusPicksResponse,
  CompareResponse,
  FactorValues,
  FeedbackKind,
  ModelInfo,
  PlaceScore,
  Preferences,
  PreferencesInput,
  RecommendationConsent,
  RecommendationMode,
  RecommendationModeKey,
  RecommendationResponse,
  RankerKey,
} from "@/types/api";

export const FACTORS = [
  "price",
  "distance",
  "quality",
  "hygiene",
  "environment",
  "rating",
] as const;

export interface RecommendationQuery {
  mode: RecommendationModeKey;
  origin?: Origin | null;
  budget?: number;
  maxWalkMinutes?: number;
  vegetarianOnly?: boolean;
  includeUnknownPrices?: boolean;
  importance?: FactorValues | null;
  limit?: number;
  /** "auto" (default) lets the server use the learned ranker when one is active. */
  ranker?: RankerKey;
}

/** Only rounded coordinates or an area slug leave the browser. */
export function recommendationQueryString(q: RecommendationQuery): string {
  const p = new URLSearchParams({ mode: q.mode, limit: String(q.limit ?? 10) });
  if (q.origin) {
    if (q.origin.kind === "area" && q.origin.areaSlug) p.set("near_area", q.origin.areaSlug);
    else {
      p.set("near_lat", String(roundCoordinate(q.origin.latitude)));
      p.set("near_lon", String(roundCoordinate(q.origin.longitude)));
    }
  }
  if (q.budget) p.set("budget_bdt", String(q.budget));
  if (q.maxWalkMinutes) p.set("max_walk_minutes", String(q.maxWalkMinutes));
  if (q.vegetarianOnly !== undefined) p.set("vegetarian_only", String(q.vegetarianOnly));
  if (q.includeUnknownPrices) p.set("include_unknown_prices", "true");
  if (q.importance) for (const f of FACTORS) p.set(`imp_${f}`, String(q.importance[f]));
  if (q.ranker && q.ranker !== "auto") p.set("ranker", q.ranker);
  return p.toString();
}

export const listModes = () => apiFetch<RecommendationMode[]>("/recommendation-modes");

export const getRecommendations = (q: RecommendationQuery, signal?: AbortSignal) =>
  apiFetch<RecommendationResponse>(`/recommendations?${recommendationQueryString(q)}`, { signal });

/** Hall and department picks (Feature 08): sign-in required. */
export function getCampusPicks(q: Omit<RecommendationQuery, "mode">, signal?: AbortSignal) {
  const p = new URLSearchParams(recommendationQueryString({ ...q, mode: "best_overall" }));
  p.delete("mode");
  p.delete("limit");
  if (!q.origin) p.set("use_saved_area", "false");
  return apiFetch<CampusPicksResponse>(`/recommendations/campus?${p.toString()}`, { signal });
}

export const getModelInfo = (signal?: AbortSignal) =>
  apiFetch<ModelInfo>("/recommendations/model", { signal });

export const getPlaceScore = (slug: string, q: RecommendationQuery, signal?: AbortSignal) =>
  apiFetch<PlaceScore>(
    `/recommendations/places/${encodeURIComponent(slug)}?${recommendationQueryString(q)}`,
    { signal },
  );

/** 2-3 places scored side by side with the same budget, preferences and starting point. */
export function getComparison(slugs: string[], q: RecommendationQuery, signal?: AbortSignal) {
  const p = new URLSearchParams(recommendationQueryString(q));
  p.delete("limit");
  for (const slug of slugs) p.append("places", slug);
  return apiFetch<CompareResponse>(`/recommendations/compare?${p.toString()}`, { signal });
}

export const getPreferences = () => apiFetch<Preferences>("/me/preferences");

export const savePreferences = (input: PreferencesInput) =>
  apiFetch<Preferences>("/me/preferences", { method: "PUT", json: input });

export const getConsent = () => apiFetch<RecommendationConsent>("/me/recommendation-consent");

export const setConsent = (granted: boolean) =>
  apiFetch<RecommendationConsent>("/me/recommendation-consent", {
    method: "PUT",
    json: { granted },
  });

export const sendFeedback = (runId: string, placeSlug: string, interaction: FeedbackKind) =>
  apiFetch<{ id: string }>(`/recommendations/runs/${encodeURIComponent(runId)}/feedback`, {
    method: "POST",
    json: { place_slug: placeSlug, interaction },
  });

/** Normalized weights (sum 1) from 0-5 importances -- mirrors the API for live previews. */
export function weightsFromImportance(importance: FactorValues): FactorValues {
  const total = FACTORS.reduce((sum, f) => sum + Math.max(0, importance[f]), 0);
  const out = {} as FactorValues;
  for (const f of FACTORS) out[f] = total > 0 ? Math.max(0, importance[f]) / total : 0;
  return out;
}
