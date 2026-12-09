/** GET /api/v1/survey/summary (aggregates only; see docs/SURVEY.md). */

export interface CountShare {
  value: string;
  count: number;
  share: number;
  code?: string;
  /** Set on the combined row for answers chosen by fewer than 3 respondents each. */
  groups?: number;
}

export interface ImportanceItem {
  item: string;
  label: string;
  n: number;
  mean: number;
  sd: number;
  ci95: [number, number];
  top2_share: number;
  distribution: number[];
}

export interface RatingItem {
  item: string;
  label: string;
  n: number;
  mean: number;
  ci95: [number, number];
  distribution: number[];
}

export interface SurveyWave {
  n: number;
  first_date: string;
  last_date: string;
  cse_share: number;
  factor_importance_mean: Record<string, number>;
  spend_at_or_below_80_share: number;
  would_use_yes_share: number;
}

export interface SurveySummary {
  survey_id: string;
  title: string;
  n: number;
  waves: Record<string, SurveyWave>;
  provenance: {
    collection: string;
    team_confirmation: string;
    anonymisation: string;
    representativeness: string;
  };
  respondents: {
    living_status: CountShare[];
    departments: { value: string; count: number; groups?: number }[];
    department_count: number;
    halls: { value: string; count: number; groups?: number }[];
  };
  importance: ImportanceItem[];
  defaults: {
    weights: Record<string, number>;
    weights_ci95: Record<string, [number, number]>;
    budget_bdt: number;
    max_walk_minutes: number;
    flexibility_pct: number;
    method: string;
  };
  spend: {
    bands: CountShare[];
    at_or_below_80_share: number;
    at_or_below_120_share: number;
    pay_more: CountShare[];
  };
  walking: {
    goto_distance: CountShare[];
    travel_farther: CountShare[];
    would_walk_extra_share: number;
    comfortable_walk_minutes: { median: number; p75: number };
  };
  tradeoffs: {
    near_vs_better: CountShare[];
    preferred_option: CountShare[];
    limited_budget_priority: CountShare[];
    similar_price_tiebreak: CountShare[];
  };
  current_habits: {
    visit_frequency: CountShare[];
    choice_reasons: CountShare[];
    goto_place_ratings: RatingItem[];
  };
  product: {
    would_use: CountShare[];
    wants: CountShare[];
    styles: CountShare[];
    verified_reviews_useful: { n: number; mean: number; ci95: [number, number] };
    would_contribute: CountShare[];
  };
}

export interface FieldSurveyCandidates {
  n: number;
  places: {
    label: string;
    area_hint: string | null;
    respondents: number;
    as_go_to: number;
    as_nearest: number;
  }[];
  unmatched_answers: number;
  /** Places named by fewer than 3 respondents, left out of the list. */
  suppressed_places: number;
  note: string;
}
