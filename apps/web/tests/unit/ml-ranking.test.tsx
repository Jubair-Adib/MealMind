import { fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { MLDashboard } from "@/app/admin/ml/ml-dashboard";
import { RankerStatus } from "@/components/recommendations/ranker-status";
import { RecommendationCard } from "@/components/recommendations/recommendation-card";
import { recommendationQueryString } from "@/services/recommendations";
import type { ModelDetail, ModelList, RankerInfo, RecommendationItem } from "@/types/api";

afterEach(() => vi.unstubAllGlobals());

const base: RecommendationItem = {
  rank: 1,
  place: {
    slug: "shapla-canteen",
    name: "Shapla Canteen",
    category: { slug: "canteen", name: "Canteen" },
    area: { slug: "tsc", name: "TSC", kind: "landmark" },
    prices: { min_bdt: 10, max_bdt: 90, known_price_items: 8, unknown_price_items: 0 },
    rating: { overall_mean: 3.9, review_count: 22 },
    distance: { straight_line_m: 300, estimated_walk_m: 390, estimated_walk_minutes: 6 },
    is_synthetic: true,
    synthetic_dataset: "demo",
  },
  score: 0.64,
  confidence: 0.8,
  confidence_label: "high",
  components: [
    {
      key: "price",
      label: "Price",
      value: 0.8,
      weight: 0.3,
      contribution: 0.24,
      status: "observed",
      confidence: 1,
      details: {},
    },
  ],
  explanation: {
    summary: "Recommended mainly for price.",
    reasons: ["Prices: 7 items within your Tk 80 budget"],
    caution: null,
    price: "7 of 8 priced items cost Tk 80 or less.",
    distance: "About 300 m away.",
    distance_basis: "straight_line_estimate",
    quality: "q",
    hygiene: "h",
    environment: "e",
    reviews: "r",
    missing: [],
    confidence: "high",
  },
};

const mlItem: RecommendationItem = {
  ...base,
  ml: {
    score: 1.23,
    match: 0.73,
    confidence: 0.76,
    confidence_label: "high",
    in_distribution: 0.95,
    weighted_rank: 3,
    personalized: false,
    summary: "Ranked by the personalised model from your preferences, mainly for price.",
    factors: [
      {
        key: "price",
        label: "Price for your budget",
        effect: 0.41,
        share: 0.5,
        direction: "up",
        detail: "7 of 8 priced items within Tk 80; typical affordable item Tk 40.",
      },
      {
        key: "distance",
        label: "Walking distance",
        effect: 0.2,
        share: 0.25,
        direction: "up",
        detail: "About 6 min on foot (straight-line estimate).",
      },
      {
        key: "hygiene",
        label: "Hygiene ratings",
        effect: -0.12,
        share: 0.15,
        direction: "down",
        detail: "Adjusted 3.1/5 from 9 student ratings.",
      },
    ],
  },
};

const mlRanker: RankerInfo = {
  kind: "ml",
  requested: "auto",
  model_version: "ranker-20261203-093931-pairlr",
  model_label: "Pairwise logistic ranker",
  trained_on: "synthetic",
  fallback_reason: null,
  fallback_message: null,
  personalization: "preferences",
  history_sessions: 0,
  notice: "synthetic",
};

describe("ML recommendation card", () => {
  it("shows the ML match, indicator and measured reasons, keeping the formula breakdown", () => {
    render(<RecommendationCard item={mlItem} runId={null} />);
    expect(screen.getByLabelText("Match 73 out of 100")).toBeInTheDocument();
    expect(screen.getByText("ML match")).toBeInTheDocument();
    expect(screen.getByText("ML-ranked")).toBeInTheDocument();
    expect(screen.getByText("Strong evidence")).toBeInTheDocument();
    expect(screen.getByText("Why it matches you")).toBeInTheDocument();
    expect(screen.getByText(/typical affordable item Tk 40/)).toBeInTheDocument();
    expect(screen.getByText(/Weaker on hygiene ratings/)).toBeInTheDocument();
    expect(screen.getByText(/#3 by the weighted formula/)).toBeInTheDocument();
    expect(screen.getByText(/from your preferences only/)).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Why this place?" }));
    const factors = screen.getByRole("region", {
      name: "What moved this place in the personalised ranking",
    });
    expect(within(factors).getByText("50% of effect")).toBeInTheDocument();
    expect(within(factors).getByText(/lowered its score/)).toBeInTheDocument();
    expect(screen.getByText("Weighted formula breakdown")).toBeInTheDocument();
    expect(screen.getByRole("table", { name: "Score by factor" })).toBeInTheDocument();
  });

  it("falls back to the weighted presentation without ML output", () => {
    render(<RecommendationCard item={base} runId={null} />);
    expect(screen.getByLabelText("Match 64 out of 100")).toBeInTheDocument();
    expect(screen.queryByText("ML-ranked")).toBeNull();
    expect(screen.getByText("Recommended mainly for price.")).toBeInTheDocument();
  });

  it("offers visit-intention and save feedback", async () => {
    const fetchMock = vi
      .fn()
      .mockImplementation(async (url: string) =>
        url.includes("/auth/csrf")
          ? Response.json({})
          : Response.json({ id: "f" }, { status: 201 }),
      );
    vi.stubGlobal("fetch", fetchMock);
    render(<RecommendationCard item={mlItem} runId="run-9" />);
    fireEvent.click(screen.getByRole("button", { name: "I'll go here" }));
    expect(await screen.findByText("Thanks for the feedback.")).toBeInTheDocument();
    const call = fetchMock.mock.calls.find(([u]) => String(u).includes("/feedback"))!;
    expect(JSON.parse(call[1].body as string).interaction).toBe("visit_intent");
  });
});

describe("RankerStatus", () => {
  it("labels ML ranking as synthetic-trained and lets students switch to the formula", () => {
    const onChange = vi.fn();
    render(
      <RankerStatus
        ranker={mlRanker}
        mode="best_overall"
        preferWeighted={false}
        onChange={onChange}
      />,
    );
    expect(screen.getByText("Ranked by a learned model")).toBeInTheDocument();
    expect(screen.getByText(/cold start/)).toBeInTheDocument();
    expect(screen.getByText(/synthetic demonstration data only/)).toBeInTheDocument();
    fireEvent.click(screen.getByRole("radio", { name: "Weighted formula" }));
    expect(onChange).toHaveBeenCalledWith(true);
  });

  it("states the fallback clearly when the model is unavailable", () => {
    render(
      <RankerStatus
        ranker={{
          ...mlRanker,
          kind: "weighted",
          model_version: null,
          fallback_reason: "integrity_failed",
          fallback_message: "The active model failed its integrity check.",
        }}
        mode="best_overall"
        preferWeighted={false}
        onChange={vi.fn()}
      />,
    );
    expect(screen.getByTestId("ranker-fallback")).toHaveTextContent(
      "Personalised model unavailable",
    );
    expect(screen.getByText(/failed its integrity check/)).toBeInTheDocument();
  });

  it("explains that rule-based modes keep their formula", () => {
    render(
      <RankerStatus
        ranker={null}
        mode="hygiene_focused"
        preferWeighted={false}
        onChange={vi.fn()}
      />,
    );
    expect(screen.getByText(/uses its documented weighted formula/)).toBeInTheDocument();
    expect(screen.queryByRole("radiogroup")).toBeNull();
  });

  it("only sends the ranker parameter for the formula choice", () => {
    expect(recommendationQueryString({ mode: "best_overall", ranker: "auto" })).not.toContain(
      "ranker",
    );
    expect(recommendationQueryString({ mode: "best_overall", ranker: "weighted" })).toContain(
      "ranker=weighted",
    );
  });
});

const cell = (mean: number) => ({ mean, ci95: [mean - 0.01, mean + 0.01] as [number, number] });
const list: ModelList = {
  institution_id: 1,
  active_version: "ranker-20261203-093931-pairlr",
  serving: {
    available: true,
    ranker: "ml",
    fallback_reason: null,
    fallback_message: null,
    model_version: "ranker-20261203-093931-pairlr",
    model_label: "Pairwise logistic ranker",
  },
  models: [
    {
      version: "ranker-20261203-093931-pairlr",
      trained_at: "2026-12-03T09:39:31+00:00",
      model_family: "pairwise_logistic",
      model_label: "Pairwise logistic ranker",
      objective: "pairwise_logistic",
      feature_version: "features-v1",
      feature_count: 60,
      trained_on: "synthetic",
      dataset: { counts: { students: 250, impressions: 10000, sessions: 1000, places: 80 } },
      splits: {},
      promotion_gate: { passed: true },
      metrics_summary: {},
      config_sha256: "a".repeat(64),
      active: true,
      loadable: true,
      load_error: null,
    },
  ],
  activations: [
    {
      id: "1",
      model_version: "ranker-20261203-093931-pairlr",
      action: "activate",
      reason: "Activated by the training command (promotion gate passed).",
      actor_display: "Training command line",
      created_at: "2026-12-03T09:41:00+00:00",
    },
  ],
};
const detail: ModelDetail = {
  summary: list.models[0]!,
  features: [],
  training_config: { seed: 404 },
  runtime: { scikit_learn: "1.9.1" },
  report_markdown: "# report",
  evaluation: {
    selected_family: "pairwise_logistic",
    baselines: { weighted_baseline: "Phase 6 weighted engine" },
    families: { pairwise_logistic: "Pairwise logistic ranker" },
    splits: { students: { train: 150, validation: 50, test: 50 }, final_training_rows: 7990 },
    test: {
      cold_start: {
        methods: {
          weighted_baseline: { "ndcg@10": cell(0.89) },
          pairwise_logistic: { "ndcg@10": cell(0.9) },
        },
      },
    },
    cross_validation: {
      folds: 5,
      students: 250,
      protocols: {
        cold_start: {
          headline: {
            "ndcg@10": {
              ml: cell(0.906),
              weighted_baseline: cell(0.903),
              difference: { mean_diff: 0.003, ci_low: -0.005, ci_high: 0.011 },
            },
          },
        },
        warm_start: {
          headline: {
            "ndcg@10": {
              ml: cell(0.837),
              weighted_baseline: cell(0.812),
              difference: { mean_diff: 0.025, ci_low: 0.014, ci_high: 0.036 },
            },
          },
        },
      },
    },
    feature_importance: {
      method: "permutation",
      groups: { distance: { mean: 0.3, std: 0.01 }, price: { mean: 0.25, std: 0.01 } },
      group_labels: { distance: "Walking distance", price: "Price for your budget" },
    },
    trials: [{ family: "pairwise_logistic", params: { C: 0.1 }, "validation_ndcg@10": 0.87 }],
  },
};

describe("ML research dashboard", () => {
  it("labels results as synthetic and shows versions, CV comparison and importance", async () => {
    vi.stubGlobal(
      "fetch",
      vi
        .fn()
        .mockImplementation(async (url: string) =>
          String(url).includes("/admin/ml/models/") ? Response.json(detail) : Response.json(list),
        ),
    );
    render(<MLDashboard />);
    expect(await screen.findByTestId("synthetic-experiment-banner")).toHaveTextContent(
      "not evidence of real-world accuracy",
    );
    expect(screen.getByText("Active")).toBeInTheDocument();
    expect(await screen.findByText(/5-fold user-grouped cross-validation/)).toBeInTheDocument();
    expect(screen.getByText(/no measurable difference/)).toBeInTheDocument();
    expect(screen.getByText("+0.025")).toBeInTheDocument();
    expect(screen.getAllByText("Walking distance").length).toBeGreaterThan(0);
    expect(screen.getByRole("tab", { name: "Cold start" })).toHaveAttribute(
      "aria-selected",
      "true",
    );
    expect(screen.getByText(/Training command line/)).toBeInTheDocument();
    // Activation controls require a reason.
    expect(screen.getByRole("button", { name: /Roll back/ })).toBeDisabled();
    fireEvent.change(screen.getByLabelText(/Reason/), { target: { value: "checking" } });
    expect(screen.getByRole("button", { name: /Roll back/ })).toBeEnabled();
  });
});
