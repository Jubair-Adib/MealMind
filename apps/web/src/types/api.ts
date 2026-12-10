/**
 * Shared API contract types. These mirror Pydantic schemas in
 * services/api (FastAPI is the source of truth; see /api/v1/openapi.json).
 */

export type ComponentStatus = "ok" | "unavailable";

export interface HealthResponse {
  status: "ok" | "degraded";
  service: string;
  version: string;
  environment: string;
  timestamp: string;
  checks: {
    database: ComponentStatus;
    postgis: ComponentStatus;
  };
}

export interface ApiErrorDetail {
  loc?: (string | number)[];
  msg?: string;
  type?: string;
}

/** Consistent error envelope returned by every FastAPI error handler. */
export interface ApiErrorBody {
  error: {
    code: string;
    message: string;
    request_id?: string | null;
    details?: unknown;
  };
}

export interface Page<T> {
  items: T[];
  total: number;
  limit: number;
  offset: number;
}

// ---- Identity ---------------------------------------------------------------------------

export type UserRole = "student" | "moderator" | "admin" | "canteen_manager";
export type AccountStatus = "active" | "suspended" | "deactivated";
export type DuVerificationStatus = "unverified" | "pending" | "verified" | "rejected";
export type Residency = "resident" | "attached" | "non_resident";

export interface User {
  id: string;
  email: string;
  role: UserRole;
  status: AccountStatus;
  email_verified_at: string | null;
  is_synthetic: boolean;
  created_at: string;
}

export interface ReferenceItem {
  id: number;
  name: string;
  short_name: string | null;
  is_synthetic: boolean;
}

export interface Profile {
  display_name: string;
  academic_unit: ReferenceItem | null;
  residential_hall: ReferenceItem | null;
  residency: Residency | null;
  admission_session: string | null;
  du_verification_status: DuVerificationStatus;
  du_verified_at: string | null;
  is_complete: boolean;
}

export interface Me {
  user: User;
  profile: Profile | null;
}

export interface SessionInfo {
  id: string;
  created_at: string;
  last_seen_at: string;
  expires_at: string;
  idle_expires_at: string;
  user_agent: string | null;
  current: boolean;
}

export interface ProfileUpdate {
  display_name: string;
  academic_unit_id: number | null;
  residential_hall_id: number | null;
  residency: Residency | null;
  admission_session: string | null;
}

export interface AcademicUnit extends ReferenceItem {
  kind: "department" | "institute";
  faculty_name: string | null;
  data_source: string;
}

export interface ResidentialHall extends ReferenceItem {
  data_source: string;
}

// ---- DU-student verification ------------------------------------------------------------

export type EvidenceType =
  "student_id_card" | "registration_card" | "admission_letter" | "in_person" | "other_document";
export type VerificationRequestStatus = "pending" | "approved" | "rejected" | "withdrawn";

export interface VerificationRequest {
  id: string;
  evidence_type: EvidenceType;
  evidence_description: string;
  status: VerificationRequestStatus;
  submitted_at: string;
  reviewed_at: string | null;
  decision_note: string | null;
  has_proof?: boolean;
  proof_original_name?: string | null;
  proof_content_type?: string | null;
  proof_size_bytes?: number | null;
}

export interface MyVerificationStatus {
  du_verification_status: DuVerificationStatus;
  du_verified_at: string | null;
  requests: VerificationRequest[];
}

export interface ReviewQueueItem extends VerificationRequest {
  user_id: string;
  applicant_email: string;
  applicant_display_name: string | null;
  applicant_academic_unit: string | null;
  applicant_is_synthetic: boolean;
}

// ---- Catalogue (Phase 3) ----------------------------------------------------------------

export type DataSource =
  | "field_survey"
  | "owner_submitted"
  | "student_submitted"
  | "admin_entered"
  | "public_record"
  | "synthetic_seed";
export type PlaceStatus = "active" | "temporarily_closed" | "permanently_closed";
export type RecordVerification = "unverified" | "verified" | "disputed";
export type AreaKind = "landmark" | "commercial_area" | "department" | "residential_hall" | "other";
export type PlaceSort = "name" | "price_low" | "recently_verified" | "nearest";
export type LocationMethod =
  | "gps_phone"
  | "gps_device"
  | "surveyed_other"
  | "synthetic"
  | "external_reference"
  | "unspecified";
export type PriceStatus = "verified" | "unverified" | "unknown";
export type Visibility = "draft" | "published" | "archived";

export interface Category {
  slug: string;
  name: string;
}

export interface AreaRef extends Category {
  kind: AreaKind;
}

export interface Area extends AreaRef {
  description: string | null;
  latitude: number | null;
  longitude: number | null;
  has_coordinates: boolean;
  location_method: LocationMethod | null;
  location_accuracy_m: number | null;
  location_source?: string | null;
  data_source: DataSource;
  is_synthetic: boolean;
  public_place_count: number;
}

export type SyntheticDataset = "dev_fixture" | "demo";

export interface RatingBrief {
  overall_mean: number;
  review_count: number;
}

export interface PriceSummary {
  min_bdt: number | null;
  max_bdt: number | null;
  known_price_items: number;
  unknown_price_items: number;
}

export interface PlaceListItem {
  id: string;
  slug: string;
  name: string;
  category: Category;
  area: AreaRef | null;
  status: PlaceStatus;
  address: string | null;
  prices: PriceSummary;
  within_budget_items: number | null;
  verification_status: RecordVerification;
  last_verified_at: string | null;
  data_source: DataSource;
  is_synthetic: boolean;
  has_location: boolean;
  latitude: number | null;
  longitude: number | null;
  distance: DistanceInfo | null;
  synthetic_dataset?: SyntheticDataset | null;
  rating?: RatingBrief | null;
}

/** Straight-line distance plus a walking-time ESTIMATE (never a routed distance). */
export interface DistanceInfo {
  straight_line_m: number;
  estimated_walk_m: number;
  estimated_walk_minutes: number;
}

export interface LocationContext {
  origin_source: "coordinates" | "area";
  area: AreaRef | null;
  latitude: number;
  longitude: number;
  requested_radius_m: number;
  effective_radius_m: number;
  max_walk_minutes: number | null;
  places_without_location: number;
  estimation: {
    method: "straight_line_estimate";
    distance_source: string;
    walking_speed_mps: number;
    detour_factor: number;
    formula: string;
    note: string;
  };
}

export interface PlaceListResponse extends Page<PlaceListItem> {
  sort: PlaceSort;
  location: LocationContext | null;
}

/** GET /map/places: every matching place with coordinates (capped), no paging. */
export interface PlaceMapResponse {
  items: PlaceListItem[];
  total: number;
  truncated: boolean;
  places_without_location: number;
  location: LocationContext | null;
}

export type FallbackReason =
  | "not_configured"
  | "too_far"
  | "quota_protection"
  | "timeout"
  | "provider_error"
  | "no_route"
  | "quota_exceeded"
  | "invalid_response";

export interface RouteResponse {
  place_slug: string;
  origin: { latitude: number; longitude: number };
  origin_source: "coordinates" | "area";
  destination: { latitude: number; longitude: number };
  method: "routed" | "straight_line_estimate";
  provider: string | null;
  attribution: string | null;
  distance_m: number;
  duration_s: number;
  duration_minutes: number;
  straight_line_m: number;
  geometry: { type: "LineString"; coordinates: [number, number][] } | null;
  fallback_reason: FallbackReason | null;
  cached: boolean;
  assumptions: { walking_speed_mps: number; detour_factor: number; formula: string } | null;
  note: string;
}

export interface RoutingStatus {
  provider: "none" | "openrouteservice" | "test_fixture";
  routing_available: boolean;
  profile: string | null;
  attribution: string | null;
  fallback: string;
  walking_speed_mps: number;
  detour_factor: number;
  cache_ttl_seconds: number;
  max_route_straight_line_m: number;
}

export interface Observation {
  observed_at: string;
  hygiene_rating: number | null;
  environment_rating: number | null;
  handwashing_available: boolean | null;
  drinking_water_visible: boolean | null;
  seating_available: boolean | null;
  shaded_or_indoor: boolean | null;
  notes: string | null;
  data_source: DataSource;
  is_synthetic: boolean;
}

export interface ObservationSummary {
  count: number;
  latest_observed_at: string | null;
  hygiene_rating_count: number;
  hygiene_rating_mean: number | null;
  environment_rating_count: number;
  environment_rating_mean: number | null;
  recent: Observation[];
}

export interface PlaceDetail extends PlaceListItem {
  description: string | null;
  opening_hours_note: string | null;
  contact_phone: string | null;
  location_method: LocationMethod | null;
  location_accuracy_m: number | null;
  location_observed_at: string | null;
  source_note: string | null;
  updated_at: string;
  observations: ObservationSummary;
}

export interface MenuItem {
  id: string;
  name: string;
  description: string | null;
  meal_category: Category | null;
  price_bdt: number | null;
  price_status: PriceStatus;
  price_last_verified_at: string | null;
  price_observed_at: string | null;
  is_available: boolean;
  is_vegetarian: boolean | null;
  dietary_notes: string | null;
  dietary_info_source: DataSource | null;
  data_source: DataSource;
  is_synthetic: boolean;
  updated_at: string;
  /** Per serving, with basis and source; null = not recorded. */
  nutrition?: Nutrition | null;
}

export interface AdminPlace extends PlaceDetail {
  external_ref: string | null;
  published_at: string | null;
  archived_at: string | null;
  visibility: Visibility;
  created_at: string;
}

export interface AdminPlaceListItem {
  id: string;
  slug: string;
  name: string;
  category: Category;
  area: AreaRef | null;
  status: PlaceStatus;
  visibility: Visibility;
  verification_status: RecordVerification;
  data_source: DataSource;
  is_synthetic: boolean;
  synthetic_dataset?: SyntheticDataset | null;
  external_ref: string | null;
  updated_at: string;
  menu_item_count: number;
}

export interface AdminMenuItem extends MenuItem {
  place_id: string;
  external_ref: string | null;
  archived_at: string | null;
  price_history_count: number;
}

export interface PriceHistoryEntry {
  id: number;
  price_bdt: number;
  observed_at: string;
  recorded_at: string;
  data_source: DataSource;
  verification_status: RecordVerification;
  note: string | null;
  is_current: boolean;
}

export interface PlaceInput {
  name: string;
  category_slug: string;
  area_slug: string | null;
  description: string | null;
  address_text: string | null;
  opening_hours_note: string | null;
  contact_phone: string | null;
  status: PlaceStatus;
  data_source: DataSource;
  source_note: string | null;
  external_ref: string | null;
  latitude: number | null;
  longitude: number | null;
  location_method: AdminLocationMethod | null;
  location_accuracy_m: number | null;
  location_observed_at?: string | null;
}

export type AdminLocationMethod = "gps_phone" | "gps_device" | "surveyed_other";

// ---- Imports ----------------------------------------------------------------------------

export type ImportKind = "campus_areas" | "food_places" | "menu_items" | "field_observations";

export interface ImportReport {
  kind: ImportKind;
  filename: string;
  sha256: string;
  row_count: number;
  valid: boolean;
  committed: boolean;
  already_imported: boolean;
  is_synthetic: boolean;
  batch_id: string | null;
  counts: Record<"create" | "update" | "unchanged" | "error", number>;
  issues: { row: number | null; column: string | null; message: string; severity: string }[];
  issues_truncated: boolean;
  rows: { line: number; key: string; action: "create" | "update" | "unchanged" | "error" }[];
  rows_truncated: boolean;
}

export interface ImportBatch {
  id: string;
  kind: ImportKind;
  filename: string;
  sha256: string;
  row_count: number;
  created_count: number;
  updated_count: number;
  unchanged_count: number;
  is_synthetic: boolean;
  imported_by_email: string | null;
  committed_at: string;
}

// ---- Deployment, reviews and moderation (Phase 5) ----------------------------------------

export interface Deployment {
  institution: { slug: string; name: string; short_name: string; timezone: string };
  demo_mode: boolean;
  synthetic_datasets_visible: SyntheticDataset[];
}

export type ReviewStatus = "published" | "pending" | "hidden" | "removed" | "withdrawn";
export type ReviewSort = "newest" | "oldest" | "highest" | "lowest";
export type ReportReason =
  "spam" | "offensive" | "false_information" | "conflict_of_interest" | "privacy" | "other";

export interface ReviewInput {
  rating_overall: number;
  rating_food_quality: number;
  rating_taste: number | null;
  rating_hygiene: number | null;
  rating_environment: number | null;
  rating_value: number | null;
  comment: string | null;
  visited_on: string | null;
}

export interface Review {
  id: string;
  place: { slug: string; name: string; is_synthetic: boolean };
  author: {
    display_name: string;
    du_status: DuVerificationStatus;
    is_verified_du_student: boolean;
    simulated_verified: boolean;
    is_synthetic: boolean;
    synthetic_dataset: SyntheticDataset | null;
  };
  rating_overall: number;
  rating_taste: number | null;
  rating_food_quality: number;
  rating_hygiene: number | null;
  rating_environment: number | null;
  rating_value: number | null;
  comment: string | null;
  visited_on: string | null;
  status: ReviewStatus;
  is_own: boolean;
  edited: boolean;
  created_at: string;
  updated_at: string;
}

export interface AccountReview extends Review {
  moderation_note: string | null;
}

export interface DimensionSummary {
  mean: number | null;
  count: number;
}

export interface RatingSummary {
  review_count: number;
  verified_review_count: number;
  overall: DimensionSummary;
  taste: DimensionSummary;
  food_quality: DimensionSummary;
  hygiene: DimensionSummary;
  environment: DimensionSummary;
  value: DimensionSummary;
  distribution: Record<"1" | "2" | "3" | "4" | "5", number>;
  last_review_at: string | null;
  synthetic_review_count: number;
  hygiene_note: string;
}

export interface ReviewListResponse extends Page<Review> {
  summary: RatingSummary;
  sort: ReviewSort;
}

export interface ReviewReport {
  id: string;
  reason: ReportReason;
  details: string | null;
  status: "open" | "dismissed" | "actioned";
  created_at: string;
  resolved_at: string | null;
}

export interface ModerationAction {
  id: string;
  action: string;
  reason: string;
  moderator_display_name: string | null;
  created_at: string;
}

export interface ModerationQueueItem {
  review: Review;
  open_reports: ReviewReport[];
  report_count: number;
  history: ModerationAction[];
}

// ---- Recommendations (Phase 6) -----------------------------------------------------------

export type RecommendationModeKey =
  | "best_overall"
  | "cheapest_acceptable"
  | "best_value"
  | "closest_acceptable"
  | "best_quality_within_budget"
  | "hygiene_focused";
export type FactorKey = "price" | "distance" | "quality" | "hygiene" | "environment" | "rating";
export type FactorValues = Record<FactorKey, number>;

export interface RecommendationMode {
  key: RecommendationModeKey;
  label: string;
  description: string;
  rule: string;
  requires_origin: boolean;
  /** Share of survey respondents whose limited-budget priority matches this mode. */
  survey_share?: number | null;
}

export interface ScoreComponent {
  key: FactorKey | "value";
  label: string;
  value: number;
  weight: number;
  contribution: number;
  status: "observed" | "estimated" | "not_used";
  confidence: number;
  details: Record<string, unknown>;
}

export interface RecommendationExplanation {
  summary: string;
  reasons: string[];
  caution: string | null;
  price: string;
  distance: string;
  distance_basis: "straight_line_estimate" | "none";
  quality: string;
  hygiene: string;
  environment: string;
  reviews: string;
  missing: string[];
  confidence: "high" | "medium" | "low";
}

export interface RecommendationItem {
  rank: number;
  place: {
    slug: string;
    name: string;
    category: Category;
    area: AreaRef | null;
    prices: PriceSummary;
    rating: RatingBrief | null;
    distance: DistanceInfo | null;
    is_synthetic: boolean;
    synthetic_dataset: SyntheticDataset | null;
  };
  score: number;
  confidence: number;
  confidence_label: "high" | "medium" | "low";
  components: ScoreComponent[];
  explanation: RecommendationExplanation;
  /** Present only when the learned ranker ordered the list (Phase 7). */
  ml?: MLItem | null;
}

// ---- Learned ranking (Phase 7) -----------------------------------------------------------

export type RankerKey = "auto" | "ml" | "weighted";

export interface MLFactor {
  key: string;
  label: string;
  /** Measured change in the model score if this factor group had typical values. */
  effect: number;
  share: number;
  direction: "up" | "down";
  detail: string;
}

export interface MLItem {
  score: number;
  /** Percentile of the score among validation predictions (0-1). */
  match: number;
  confidence: number;
  confidence_label: "high" | "medium" | "low";
  in_distribution: number;
  weighted_rank: number;
  personalized: boolean;
  summary: string;
  factors: MLFactor[];
}

export interface RankerInfo {
  kind: "ml" | "weighted";
  requested: RankerKey;
  model_version: string | null;
  model_label: string | null;
  trained_on: "synthetic" | "real" | "unknown" | null;
  fallback_reason: string | null;
  fallback_message: string | null;
  personalization: "history" | "preferences" | "none";
  history_sessions: number;
  notice: string | null;
}

export interface MetricCell {
  mean: number;
  ci95: [number, number];
  n?: number | null;
}

export interface HeadlineMetric {
  ml: MetricCell;
  weighted_baseline: MetricCell;
  difference: { mean_diff: number; ci_low: number; ci_high: number; p_not_better?: number };
}

export interface ModelInfo {
  available: boolean;
  ranker: "ml" | "weighted";
  fallback_reason: string | null;
  fallback_message: string | null;
  model_version?: string | null;
  model_label?: string | null;
  objective?: string | null;
  trained_at?: string | null;
  feature_version?: string | null;
  feature_count?: number | null;
  training_data?: Record<string, unknown> | null;
  evaluation_kind?: "synthetic" | "real" | null;
  headline?: Record<string, Record<string, HeadlineMetric>> | null;
  notice?: string | null;
}

export interface ModelActivation {
  id: string;
  model_version: string | null;
  action: "activate" | "deactivate" | "rollback";
  reason: string;
  actor_display: string | null;
  created_at: string;
}

export interface ModelSummary {
  version: string;
  trained_at: string;
  model_family: string;
  model_label: string;
  objective: string;
  feature_version: string;
  feature_count: number;
  trained_on: string;
  dataset: Record<string, unknown> & { counts?: Record<string, number> };
  splits: Record<string, unknown>;
  promotion_gate: { passed?: boolean; rule?: string } & Record<string, unknown>;
  metrics_summary: Record<string, unknown>;
  config_sha256: string;
  active: boolean;
  loadable: boolean;
  load_error: string | null;
}

export interface ModelList {
  institution_id: number;
  active_version: string | null;
  serving: ModelInfo;
  models: ModelSummary[];
  activations: ModelActivation[];
}

export interface ModelDetail {
  summary: ModelSummary;
  features: Record<string, string>[];
  training_config: Record<string, unknown>;
  runtime: Record<string, string>;
  evaluation: Record<string, unknown>;
  report_markdown: string;
}

export interface RecommendationContext {
  budget_bdt: number;
  budget_flexibility_pct: number;
  budget_cap_bdt: number;
  max_walk_minutes: number;
  strict_walk_limit: boolean;
  vegetarian_only: boolean;
  include_unknown_prices: boolean;
  origin: { source: "none" | "area" | "coordinates"; area: AreaRef | null };
  weights_source: "cohort_default" | "custom" | "request";
  weights: FactorValues;
  effective_weights: Record<string, number>;
  distance_method: "straight_line_estimate" | "none";
}

export interface RecommendationResponse {
  run_id: string | null;
  algorithm_version: string;
  ranker: RankerInfo;
  mode: RecommendationMode;
  context: RecommendationContext;
  candidates: number;
  eligible: number;
  excluded: Record<string, number>;
  items: RecommendationItem[];
  insufficient_evidence: boolean;
  notes: string[];
}

export interface PlaceScore {
  mode: RecommendationMode;
  context: RecommendationContext;
  eligible: boolean;
  excluded_reason: string | null;
  rank: number | null;
  item: RecommendationItem | null;
}

export interface Preferences {
  weights: FactorValues;
  importance: FactorValues;
  weights_source: "cohort_default" | "custom";
  max_budget_bdt: number;
  budget_flexibility_pct: number;
  max_walk_minutes: number;
  default_area_slug: string | null;
  vegetarian_only: boolean;
  saved: boolean;
  cohort_default_note: string;
}

export interface PreferencesInput {
  importance?: FactorValues;
  reset_weights?: boolean;
  max_budget_bdt?: number;
  budget_flexibility_pct?: number;
  max_walk_minutes?: number;
  default_area_slug?: string;
  clear_default_area?: boolean;
  vegetarian_only?: boolean;
}

export interface RecommendationConsent {
  granted: boolean;
  granted_at: string | null;
  policy_version: string;
  description: string;
}

export type FeedbackKind =
  | "click"
  | "save"
  | "dismiss"
  | "helpful"
  | "not_helpful"
  | "too_expensive"
  | "too_far"
  | "visit_intent";

// ---- Canteen demand prediction (admin) -------------------------------------------------------

export type MealTime = "breakfast" | "lunch" | "snacks" | "dinner";
export type ForecastMethod = "model" | "baseline" | "insufficient_history";

export interface DemandPlace {
  id: string;
  name: string;
  slug: string;
  category_slug: string;
  category_name: string;
  is_synthetic: boolean;
  recorded_days: number;
  first_sales_date: string | null;
  latest_sales_date: string | null;
}

export interface CalendarDay {
  is_exam: boolean;
  is_holiday: boolean;
  is_event: boolean;
  note: string | null;
  recorded: boolean;
}

export interface DaySheetRow {
  menu_item_id: string;
  item_name: string;
  meal_time: MealTime;
  current_price_bdt: number | null;
  is_available: boolean;
  price_bdt: number | null;
  prepared_qty: number | null;
  sold_qty: number | null;
  leftover_qty: number | null;
  sold_out: boolean;
  pre_order_count: number | null;
  student_plans: number;
}

export interface DaySheet {
  place: DemandPlace;
  day: string;
  can_record_sales: boolean;
  calendar: CalendarDay;
  rows: DaySheetRow[];
}

export interface DayEntryInput {
  menu_item_id: string;
  meal_time: MealTime;
  prepared_qty: number | null;
  sold_qty: number | null;
  leftover_qty: number | null;
  sold_out: boolean;
  pre_order_count: number | null;
}

export interface DaySheetInput {
  calendar?: { is_exam: boolean; is_holiday: boolean; is_event: boolean; note: string | null };
  entries: DayEntryInput[];
}

export interface ForecastItem {
  menu_item_id: string;
  item_name: string;
  meal_time: MealTime;
  price_bdt: number | null;
  pre_orders: number | null;
  /** Student meal plans in the app (Feature 03); already included in pre_orders. */
  student_plans: number | null;
  predicted: number | null;
  range_low: number | null;
  range_high: number | null;
  recommended_prep: number | null;
  sold_same_day_last_week: number | null;
  actual_sold: number | null;
}

export interface DemandMetric {
  mae: number | null;
  rmse: number | null;
  wape: number | null;
  bias: number | null;
  rows: number;
  range_coverage: number | null;
}

export interface DemandDailyPoint {
  day: string;
  actual: number;
  predicted: number;
  baseline: number | null;
}

export interface DemandForecast {
  place: DemandPlace;
  target_date: string;
  latest_sales_date: string | null;
  method: ForecastMethod;
  model_version: string | null;
  trained_through: string | null;
  history_days: number;
  training_rows: number;
  shortage_cost: number;
  waste_cost: number;
  critical_ratio: number;
  calendar: CalendarDay;
  totals: {
    predicted: number;
    range_low: number | null;
    range_high: number | null;
    recommended_prep: number;
    pre_orders: number;
    student_plans: number;
    actual_sold: number | null;
  };
  meals: { meal_time: MealTime; predicted: number; recommended_prep: number }[];
  items: ForecastItem[];
  evaluation: {
    train_through: string;
    test_days: number;
    model: DemandMetric;
    baseline_same_weekday: DemandMetric;
    baseline_last_7_days: DemandMetric;
    daily: DemandDailyPoint[];
  } | null;
  synthetic: boolean;
  notes: string[];
}

// ---- Student meal plans (Feature 03) -----------------------------------------------------------

export interface PlanItem {
  id: string;
  name: string;
  price_bdt: number | null;
  meal_times: MealTime[];
}

export interface PlanPlace {
  id: string;
  name: string;
  slug: string;
  category_name: string;
  area_name: string | null;
  is_synthetic: boolean;
  synthetic_dataset: SyntheticDataset | null;
  items: PlanItem[];
}

export interface PlanOptions {
  first_day: string;
  last_day: string;
  places: PlanPlace[];
}

export interface MealIntention {
  service_date: string;
  meal_time: MealTime;
  place_id: string;
  place_name: string;
  place_slug: string;
  menu_item_id: string;
  item_name: string;
  price_bdt: number | null;
  updated_at: string;
}

// ---- Canteen manager dashboard (Feature 02) ------------------------------------------------------

export interface DashboardItem {
  menu_item_id: string;
  item_name: string;
  sold: number;
  prepared: number;
  leftover: number | null;
  sold_out: boolean;
  revenue_bdt: number | null;
}

export interface CanteenDashboard {
  place: DemandPlace;
  day: string;
  is_today: boolean;
  has_records: boolean;
  meals_sold: number;
  meals_prepared: number;
  leftover: number | null;
  leftover_unrecorded: number;
  revenue_bdt: number;
  revenue_unpriced_items: number;
  sold_same_day_last_week: number | null;
  rating_average: number | null;
  rating_count: number;
  student_plans_next_day: number;
  synthetic: boolean;
  items: DashboardItem[];
}

export interface CanteenManager {
  user_id: string;
  email: string;
  display_name: string | null;
  is_synthetic: boolean;
  assigned_at: string;
}

/** Smart meal combo (GET /meal-combos). */
export type FoodGroup = "rice" | "protein" | "vegetable" | "dal";

export interface ComboItem {
  id: string;
  name: string;
  price_bdt: number;
  price_checked_at: string | null;
  groups: FoodGroup[];
}

export interface ComboPlace {
  id: string;
  slug: string;
  name: string;
  category_name: string;
  area_name: string | null;
  rating_average: number | null;
  rating_count: number;
  synthetic_dataset: SyntheticDataset | null;
}

export interface MealCombo {
  place: ComboPlace;
  items: ComboItem[];
  total_bdt: number;
  saved_bdt: number;
  covered: FoodGroup[];
  missing: FoodGroup[];
  /** Sum of recorded protein; null unless every item has recorded nutrition. */
  protein_g?: number | null;
  protein_basis?: NutritionBasis | null;
}

export interface ComboResponse {
  budget_bdt: number;
  wanted: FoodGroup[];
  places_considered: number;
  combos: MealCombo[];
}

/** Side-by-side comparison (GET /recommendations/compare). */
export type CompareRow =
  "price" | "walk" | "quality" | "hygiene" | "environment" | "reviews" | "match";

export interface CompareEntry {
  eligible: boolean;
  excluded_reason: string | null;
  rank: number | null;
  item: RecommendationItem;
}

export interface CompareResponse {
  mode: RecommendationMode;
  context: RecommendationContext;
  places: CompareEntry[];
  best: Partial<Record<CompareRow, string[]>>;
}

/** Healthy food mode (Feature 06). */
export type NutritionBasis = "estimate" | "verified";

export interface Nutrition {
  serving_description: string;
  serving_grams: number | null;
  calories_kcal: number;
  protein_g: number;
  carbs_g: number;
  fat_g: number;
  energy_shares: { protein: number; carbs: number; fat: number } | null;
  basis: NutritionBasis;
  source: string;
  updated_at: string;
  synthetic_dataset: SyntheticDataset | null;
}

export interface NutritionInput {
  serving_description: string;
  serving_grams: number | null;
  calories_kcal: number;
  protein_g: number;
  carbs_g: number;
  fat_g: number;
  basis: NutritionBasis;
  source: string;
}

export type HealthTag =
  "high_protein" | "low_calorie" | "vegetarian" | "less_oily" | "balanced" | "budget_protein";

export type HealthySort = "price" | "protein" | "calories" | "protein_per_taka";

export interface HealthyItem {
  id: string;
  name: string;
  price_bdt: number | null;
  price_checked_at: string | null;
  is_vegetarian: boolean | null;
  place: {
    slug: string;
    name: string;
    category_name: string;
    area_name: string | null;
    synthetic_dataset: SyntheticDataset | null;
  };
  nutrition: Nutrition;
  tags: HealthTag[];
  protein_per_taka: number | null;
}

export interface HealthyItemsResponse {
  filters: HealthTag[];
  rules: Record<HealthTag, string>;
  items: HealthyItem[];
  total: number;
  limit: number;
  offset: number;
  items_with_nutrition: number;
}

// ---- Live crowd and waiting time (Feature 07) ------------------------------------------------

export type CrowdLevel = "low" | "moderate" | "busy";
export type WaitBand = "under_5" | "5_to_10" | "10_to_20" | "over_20";
export type CrowdSource = "staff" | "student";

export interface CrowdStatus {
  live: boolean;
  level: CrowdLevel | null;
  wait_band: WaitBand | null;
  wait_min_minutes: number | null;
  wait_max_minutes: number | null;
  source: CrowdSource | null;
  reports: number;
  confidence: "high" | "medium" | "low" | null;
  updated_at: string | null;
  age_minutes: number | null;
  live_minutes: number;
}

export interface CrowdPlace {
  id: string;
  slug: string;
  name: string;
  category_name: string;
  area_name: string | null;
  synthetic_dataset: SyntheticDataset | null;
  status: CrowdStatus;
}

export interface CrowdList {
  live: CrowdPlace[];
  not_live: CrowdPlace[];
  live_minutes: number;
  generated_at: string;
}

export interface PlaceCrowd {
  status: CrowdStatus;
  you: {
    can_report: boolean;
    reason: string | null;
    source: CrowdSource | null;
    next_report_at: string | null;
  } | null;
}

// ---- Hall and department picks (Feature 08) --------------------------------------------------

export type CampusSectionKey =
  "department_popular" | "hall_popular" | "near_department" | "trending_near_you" | "hidden_gems";
export type CampusSectionStatus =
  "ok" | "empty" | "needs_department" | "needs_hall" | "needs_location" | "no_department_area";

export interface CampusPick {
  item: RecommendationItem;
  final_score: number;
  popularity: number;
  students: number | null;
  signal: string;
}

export interface CampusSection {
  key: CampusSectionKey;
  title: string;
  rule: string;
  status: CampusSectionStatus;
  anchor: { slug: string; name: string; kind: string } | null;
  picks: CampusPick[];
}

export interface CampusPicksResponse {
  department: string | null;
  hall: string | null;
  context: RecommendationContext;
  popularity_weight: number;
  min_students: number;
  sections: CampusSection[];
  notes: string[];
}

// ---- Meal budget planner (Feature 09) --------------------------------------------------------

export type BudgetMeal = "breakfast" | "lunch" | "snacks" | "dinner";
export type MealShares = Record<BudgetMeal, number>;

export interface BudgetPlan {
  saved: boolean;
  total_bdt: number;
  days: number;
  per_day_bdt: number;
  shares: MealShares;
  meals: { meal: BudgetMeal; share_pct: number; amount_bdt: number }[];
  updated_at: string | null;
}

export interface BudgetPlanInput {
  total_bdt: number;
  days: number;
  shares: MealShares;
}

export interface MealOption {
  item_id: string;
  item_name: string;
  price_bdt: number;
  place: {
    id: string;
    slug: string;
    name: string;
    area_name: string | null;
    rating_average: number | null;
    rating_count: number;
    synthetic_dataset: SyntheticDataset | null;
  };
}

export interface MealOptions {
  meal: BudgetMeal;
  amount_bdt: number;
  items_within: number;
  places_within: number;
  options: MealOption[];
  cheapest_bdt: number | null;
  shortfall_bdt: number | null;
}

export interface BudgetOptions {
  plan: BudgetPlan;
  meals: MealOptions[];
  categories: Record<BudgetMeal, string[]>;
}

// ---- AI Food Assistant (Feature 10) ----------------------------------------------------------
export type AssistantIntent = "places" | "dish" | "healthy";

export interface AssistantQuery {
  query: string;
  near_area?: string;
  near_lat?: number;
  near_lon?: number;
}

export interface AssistantChip {
  field: string;
  value: string;
  matched_text: string | null;
}

export interface AssistantDish {
  id: string;
  name: string;
  price_bdt: number | null;
  price_checked_at: string | null;
  is_vegetarian: boolean | null;
  place: {
    slug: string;
    name: string;
    category_name: string;
    area_name: string | null;
    rating: RatingBrief | null;
    synthetic_dataset: SyntheticDataset | null;
  };
  distance: DistanceInfo | null;
}

export interface AssistantResponse {
  intent: AssistantIntent;
  /** Always the local rule parser; no external AI service is called. */
  parser: {
    kind: "rules";
    model: null;
    fallback_reason: null;
  };
  interpretation: {
    budget_bdt: number | null;
    max_walk_minutes: number | null;
    origin: { source: "none" | "area" | "coordinates"; area: AreaRef | null };
    origin_reason: "question" | "department" | "chosen" | "saved" | "none";
    department: string | null;
    dish: string | null;
    health_tags: HealthTag[];
    vegetarian_only: boolean;
    mode: RecommendationModeKey;
    chips: AssistantChip[];
  };
  notes: string[];
  recommendations: RecommendationResponse | null;
  dishes: AssistantDish[];
  healthy: { item: HealthyItem; distance: DistanceInfo | null }[];
  total: number;
}
