import { fireEvent, render, screen, within } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { EXAMPLES, FoodAssistant } from "@/app/assistant/food-assistant";
import type { AssistantResponse } from "@/types/api";

const api = vi.hoisted(() => ({ askAssistant: vi.fn() }));
vi.mock("@/services/assistant", () => api);
vi.mock("@/services/catalog", () => ({ listAreas: () => Promise.resolve([]) }));
vi.mock("@/components/location/location-selector", () => ({ LocationSelector: () => null }));
vi.mock("@/components/location/location-provider", () => ({
  useLocation: () => ({ origin: null }),
}));
vi.mock("@/components/recommendations/recommendation-card", () => ({
  RecommendationCard: ({ item }: { item: { place: { name: string } } }) => (
    <p>card: {item.place.name}</p>
  ),
}));

const base = (patch: Partial<AssistantResponse> = {}): AssistantResponse => ({
  intent: "dish",
  parser: { kind: "rules", model: null, fallback_reason: null },
  interpretation: {
    budget_bdt: 100,
    max_walk_minutes: 5,
    origin: { source: "area", area: { slug: "tsc", name: "TSC", kind: "landmark" } },
    origin_reason: "question",
    department: null,
    dish: "khichuri",
    health_tags: [],
    vegetarian_only: false,
    mode: "best_overall",
    chips: [
      { field: "budget_bdt", value: "Tk 100 or less", matched_text: "100 takar" },
      { field: "dish", value: "Khichuri", matched_text: "khichuri" },
    ],
  },
  notes: ["MealMind does not have a live daily menu, so check at the counter."],
  recommendations: null,
  dishes: [
    {
      id: "i1",
      name: "Bhuna khichuri",
      price_bdt: 70,
      price_checked_at: "2026-11-30T10:00:00Z",
      is_vegetarian: false,
      place: {
        slug: "alpha",
        name: "Canteen Alpha",
        category_name: "Canteen",
        area_name: "TSC",
        rating: { overall_mean: 4.2, review_count: 6 },
        synthetic_dataset: "demo",
      },
      distance: { straight_line_m: 120, estimated_walk_m: 156, estimated_walk_minutes: 3 },
    },
  ],
  healthy: [],
  total: 1,
  ...patch,
});

describe("FoodAssistant", () => {
  beforeEach(() => api.askAssistant.mockReset());

  it("asks with an example and shows the understood filters and database results", async () => {
    api.askAssistant.mockResolvedValue(base());
    render(<FoodAssistant />);
    expect(screen.getByText(/Mention a budget/)).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: EXAMPLES[3] }));

    expect(api.askAssistant).toHaveBeenCalledWith(EXAMPLES[3], null, expect.any(AbortSignal));
    expect(screen.getByLabelText("Your question")).toHaveValue(EXAMPLES[3]);
    const chips = await screen.findByRole("list", { name: "Filters from your question" });
    expect(within(chips).getByText("Tk 100 or less")).toBeInTheDocument();
    expect(within(chips).getByText("Tk 100 or less").closest("[title]")).toHaveAttribute(
      "title",
      "From “100 takar”",
    );
    expect(screen.getByText(/built-in rules/)).toBeInTheDocument();
    expect(screen.getByText(/live daily menu/)).toBeInTheDocument();
    const list = screen.getByRole("list", { name: "Where to find it" });
    expect(within(list).getByText("Bhuna khichuri")).toBeInTheDocument();
    expect(within(list).getByRole("link", { name: "Canteen Alpha" })).toHaveAttribute(
      "href",
      "/places/alpha",
    );
    expect(within(list).getByLabelText("Tk 70")).toBeInTheDocument();
    expect(within(list).getByText(/~3 min walk/)).toBeInTheDocument();
    expect(within(list).getByText("(estimate)")).toBeInTheDocument();
    expect(within(list).getByText("Demo")).toBeInTheDocument();
    expect(screen.getByRole("status")).toHaveTextContent("1 match.");
  });

  it("submits a typed question, shows ranked places and the rule parser label", async () => {
    api.askAssistant.mockResolvedValue(
      base({
        intent: "places",
        dishes: [],
        total: 9,
        recommendations: {
          run_id: null,
          items: [{ place: { slug: "a", name: "Place A" } }, { place: { slug: "b", name: "B" } }],
        } as unknown as AssistantResponse["recommendations"],
      }),
    );
    render(<FoodAssistant />);
    const ask = screen.getByRole("button", { name: "Ask" });
    expect(ask).toBeDisabled();
    fireEvent.change(screen.getByLabelText("Your question"), {
      target: { value: "TSC er kache bhalo khabar" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Ask" }));
    expect(api.askAssistant).toHaveBeenCalledWith(
      "TSC er kache bhalo khabar",
      null,
      expect.any(AbortSignal),
    );
    expect(await screen.findByText("card: Place A")).toBeInTheDocument();
    expect(screen.getByText("Filters read by MealMind's built-in rules")).toBeInTheDocument();
    expect(screen.queryByText(/Anthropic|Claude/)).not.toBeInTheDocument();
    expect(screen.getByRole("status")).toHaveTextContent("9 matches, top 2 shown.");
  });

  it("explains empty results and shows API errors with retry", async () => {
    api.askAssistant.mockResolvedValueOnce(base({ dishes: [], total: 0 }));
    render(<FoodAssistant />);
    fireEvent.click(screen.getByRole("button", { name: EXAMPLES[3] }));
    expect(await screen.findByText("Nothing in MealMind matches yet")).toBeInTheDocument();
    expect(screen.getByText(/No open place lists “khichuri”/)).toBeInTheDocument();

    const { ApiError } = await import("@/services/api-client");
    api.askAssistant.mockRejectedValueOnce(new ApiError(429, "rate_limited", "Too many attempts."));
    fireEvent.click(screen.getByRole("button", { name: EXAMPLES[0] }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Too many attempts.");
    api.askAssistant.mockResolvedValueOnce(base());
    fireEvent.click(screen.getByRole("button", { name: "Try again" }));
    expect(await screen.findByText("Bhuna khichuri")).toBeInTheDocument();
  });
});
