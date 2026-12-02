import { fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { ImportanceSliders } from "@/components/recommendations/importance-sliders";
import { RecommendationCard } from "@/components/recommendations/recommendation-card";
import { ScoreBreakdown } from "@/components/recommendations/score-breakdown";
import { recommendationQueryString, weightsFromImportance } from "@/services/recommendations";
import type { RecommendationItem } from "@/types/api";

vi.mock("next/navigation", () => ({
  useRouter: () => ({ replace: vi.fn(), push: vi.fn() }),
  usePathname: () => "/recommendations",
  useSearchParams: () => new URLSearchParams(),
}));

afterEach(() => vi.unstubAllGlobals());

const IMP = { price: 5, distance: 3, quality: 2, hygiene: 0, environment: 0, rating: 0 };

describe("recommendation query and weights", () => {
  it("normalizes importances to weights summing to 1", () => {
    const w = weightsFromImportance(IMP);
    expect(Object.values(w).reduce((a, b) => a + b, 0)).toBeCloseTo(1);
    expect(w.price).toBeCloseTo(0.5);
    expect(w.hygiene).toBe(0);
  });

  it("sends only an area slug or rounded coordinates and all six importances", () => {
    const area = {
      kind: "area" as const,
      areaSlug: "tsc",
      latitude: 23.7318,
      longitude: 90.3961,
      label: "TSC",
    };
    const q = new URLSearchParams(
      recommendationQueryString({ mode: "best_value", origin: area, budget: 60, importance: IMP }),
    );
    expect(q.get("near_area")).toBe("tsc");
    expect(q.get("near_lat")).toBeNull();
    expect(q.get("budget_bdt")).toBe("60");
    expect(
      ["price", "distance", "quality", "hygiene", "environment", "rating"].map((f) =>
        q.get(`imp_${f}`),
      ),
    ).toEqual(["5", "3", "2", "0", "0", "0"]);
    const pin = { kind: "pin" as const, latitude: 23.733456, longitude: 90.392512, label: "Pin" };
    const p = new URLSearchParams(recommendationQueryString({ mode: "best_overall", origin: pin }));
    expect(p.get("near_lat")).toBe("23.7335");
  });
});

describe("ImportanceSliders", () => {
  it("shows each factor's share of the score and warns when nothing matters", () => {
    const onChange = vi.fn();
    const { rerender } = render(<ImportanceSliders value={IMP} onChange={onChange} />);
    expect(screen.getByText(/Most · 50% of score/)).toBeInTheDocument();
    fireEvent.change(screen.getByLabelText("Hygiene"), { target: { value: "4" } });
    expect(onChange).toHaveBeenCalledWith({ ...IMP, hygiene: 4 });
    rerender(
      <ImportanceSliders
        value={{ price: 0, distance: 0, quality: 0, hygiene: 0, environment: 0, rating: 0 }}
        onChange={onChange}
      />,
    );
    expect(screen.getByRole("alert")).toHaveTextContent("At least one factor must matter");
  });
});

const item: RecommendationItem = {
  rank: 1,
  place: {
    slug: "adda-cafe",
    name: "Adda Café",
    category: { slug: "cafe", name: "Café" },
    area: { slug: "palashi", name: "Palashi", kind: "commercial_area" },
    prices: { min_bdt: 10, max_bdt: 110, known_price_items: 7, unknown_price_items: 0 },
    rating: { overall_mean: 3.7, review_count: 15 },
    distance: { straight_line_m: 450, estimated_walk_m: 585, estimated_walk_minutes: 8 },
    is_synthetic: true,
    synthetic_dataset: "demo",
  },
  score: 0.812,
  confidence: 0.2,
  confidence_label: "low",
  components: [
    {
      key: "price",
      label: "Price",
      value: 0.8,
      weight: 0.2,
      contribution: 0.16,
      status: "observed",
      confidence: 1,
      details: {},
    },
    {
      key: "distance",
      label: "Distance",
      value: 0,
      weight: 0,
      contribution: 0,
      status: "not_used",
      confidence: 0,
      details: {},
    },
    {
      key: "environment",
      label: "Environment",
      value: 0.6,
      weight: 0.1,
      contribution: 0.06,
      status: "estimated",
      confidence: 0,
      details: {},
    },
  ],
  explanation: {
    summary: "Recommended mainly for prices and food quality.",
    reasons: ["Prices: 6 items within your Tk 80 budget"],
    caution: null,
    price: "6 of 7 priced items cost Tk 80 or less.",
    distance: "Distance not used: choose your location or an area to include it.",
    distance_basis: "none",
    quality: "Food quality: students 3.9/5 from 15 ratings (adjusted 3.8/5).",
    hygiene: "Hygiene: … not an official inspection.",
    environment:
      "Environment: no ratings yet, so a typical value (3.5/5) is used with low confidence.",
    reviews: "Overall reviews: students 3.7/5 from 15 reviews (adjusted 3.7/5).",
    missing: ["environment"],
    confidence: "low",
  },
};

describe("RecommendationCard and ScoreBreakdown", () => {
  it("shows the match, labels estimates and low evidence, and expands the breakdown", () => {
    render(<RecommendationCard item={item} runId={null} />);
    expect(screen.getByLabelText("Match 81 out of 100")).toBeInTheDocument();
    expect(screen.getByText("(estimate)")).toBeInTheDocument();
    expect(screen.getByText("Few or no reviews")).toBeInTheDocument();
    expect(screen.getByText("Demo")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Good pick" })).toBeNull(); // no run, no feedback
    fireEvent.click(screen.getByRole("button", { name: "Why this place?" }));
    expect(screen.getByRole("table", { name: "Score by factor" })).toBeInTheDocument();
    expect(screen.getByText(/Missing data: environment/)).toBeInTheDocument();
  });

  it("renders unused and estimated factors honestly", () => {
    render(<ScoreBreakdown components={item.components} explanation={item.explanation} />);
    const distance = screen.getByRole("row", { name: /Distance/ });
    expect(distance).toHaveTextContent("(not used)");
    expect(distance).toHaveTextContent("—");
    expect(screen.getByRole("row", { name: /Environment/ })).toHaveTextContent("(estimated)");
  });

  it("offers feedback when the run was saved", async () => {
    const fetchMock = vi
      .fn()
      .mockImplementation(async (url: string) =>
        url.includes("/auth/csrf")
          ? Response.json({})
          : Response.json({ id: "f1" }, { status: 201 }),
      );
    vi.stubGlobal("fetch", fetchMock);
    render(<RecommendationCard item={item} runId="run-1" />);
    fireEvent.click(screen.getByRole("button", { name: "Too far" }));
    expect(await screen.findByText("Thanks for the feedback.")).toBeInTheDocument();
    const call = fetchMock.mock.calls.find(([u]) => String(u).includes("/feedback"))!;
    expect(JSON.parse(call[1].body as string)).toEqual({
      place_slug: "adda-cafe",
      interaction: "too_far",
    });
  });
});
