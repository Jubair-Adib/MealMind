import { render, screen, within } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { PlaceComparison, comparisonSummary } from "@/app/compare/place-comparison";
import { LocationProvider } from "@/components/location/location-provider";
import type {
  CompareEntry,
  CompareResponse,
  RecommendationContext,
  RecommendationItem,
  ScoreComponent,
} from "@/types/api";

const nav = vi.hoisted(() => ({ search: "places=hall-a,cafe-b,stall-c", replace: vi.fn() }));
vi.mock("next/navigation", () => ({
  useRouter: () => ({ replace: nav.replace, push: vi.fn() }),
  usePathname: () => "/compare",
  useSearchParams: () => new URLSearchParams(nav.search),
}));
const rec = vi.hoisted(() => ({ getComparison: vi.fn() }));
vi.mock("@/services/recommendations", () => rec);
const catalog = vi.hoisted(() => ({
  listAreas: vi.fn(),
  listPlaces: vi.fn(),
  getPlace: vi.fn(),
}));
vi.mock("@/services/catalog", () => catalog);

function rating(key: string, mean: number | null, count: number): ScoreComponent {
  return {
    key: key as ScoreComponent["key"],
    label: key,
    value: 0.5,
    weight: 0.1,
    contribution: 0.05,
    status: count ? "observed" : "estimated",
    confidence: 0.5,
    details: { student_mean: mean, student_count: count, shrunk_mean: mean ?? 3.5 },
  };
}

function entry(
  slug: string,
  name: string,
  o: {
    price: number;
    walk: number;
    taste: number;
    hygiene: number;
    reviews: number;
    score: number;
  },
  extra: Partial<CompareEntry> = {},
): CompareEntry {
  const item = {
    rank: 0,
    place: {
      slug,
      name,
      category: { slug: "canteen", name: "Canteen" },
      area: null,
      prices: { min_bdt: o.price, max_bdt: o.price, known_price_items: 3, unknown_price_items: 0 },
      rating: { overall_mean: 4, review_count: o.reviews },
      distance: { straight_line_m: 100, estimated_walk_m: 130, estimated_walk_minutes: o.walk },
      is_synthetic: true,
      synthetic_dataset: "demo",
    },
    score: o.score,
    confidence: 0.6,
    confidence_label: "medium",
    components: [
      {
        ...rating("price", null, 0),
        status: "observed",
        details: { typical_price_bdt: o.price },
      },
      rating("quality", o.taste, o.reviews),
      rating("hygiene", o.hygiene, o.reviews),
      rating("environment", null, 0),
    ],
    explanation: {} as RecommendationItem["explanation"],
  } as RecommendationItem;
  return { eligible: true, excluded_reason: null, rank: 1, item, ...extra };
}

const data: CompareResponse = {
  mode: {} as CompareResponse["mode"],
  context: {
    budget_bdt: 80,
    origin: { source: "area", area: { slug: "tsc", name: "TSC", kind: "landmark" } },
  } as unknown as RecommendationContext,
  places: [
    entry("hall-a", "Hall canteen A", {
      price: 65,
      walk: 3,
      taste: 3.8,
      hygiene: 3.5,
      reviews: 45,
      score: 0.82,
    }),
    entry("cafe-b", "Cafeteria B", {
      price: 85,
      walk: 8,
      taste: 4.5,
      hygiene: 4.4,
      reviews: 120,
      score: 0.88,
    }),
    entry(
      "stall-c",
      "Stall C",
      { price: 150, walk: 5, taste: 4, hygiene: 4, reviews: 3, score: 0.9 },
      { eligible: false, excluded_reason: "over_budget", rank: null },
    ),
  ],
  best: {
    price: ["hall-a"],
    walk: ["hall-a"],
    quality: ["cafe-b"],
    hygiene: ["cafe-b"],
    reviews: ["cafe-b"],
    match: ["cafe-b"],
  },
};

describe("side-by-side comparison", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    catalog.listAreas.mockResolvedValue([]);
    catalog.listPlaces.mockResolvedValue({ items: [], total: 0, limit: 20, offset: 0 });
    catalog.getPlace.mockImplementation((slug: string) => Promise.resolve({ slug, name: slug }));
  });

  it("explains the trade-off and what the budget excludes", () => {
    expect(comparisonSummary(data)).toEqual([
      "Cafeteria B has the best match score (88%), but Hall canteen A is cheaper and closer.",
      "A Tk 80 budget excludes Stall C: nothing within your budget.",
    ]);
  });

  it("shows every factor per place and marks the best with text", async () => {
    nav.search = "places=hall-a,cafe-b,stall-c";
    rec.getComparison.mockResolvedValue(data);
    render(
      <LocationProvider>
        <PlaceComparison />
      </LocationProvider>,
    );
    const table = await screen.findByRole("table");
    const row = (label: string) =>
      within(table)
        .getByRole("rowheader", { name: new RegExp(`^${label}`) })
        .closest("tr")!;
    const cells = (label: string) =>
      within(row(label))
        .getAllByRole("cell")
        .map((c) => c.textContent);
    expect(cells("Typical price")).toEqual(["Tk65Best", "Tk85", "Tk150"]);
    expect(cells("Walking time")).toEqual(["about 3 minBest", "about 8 min", "about 5 min"]);
    expect(cells("Taste")).toEqual(["3.8/5 (45)", "4.5/5 (120)Best", "4.0/5 (3)"]);
    expect(cells("Environment")).toEqual(["No ratings yet", "No ratings yet", "No ratings yet"]);
    expect(cells("Match score")[1]).toBe("88%#1 for youBest");
    expect(cells("Match score")[2]).toBe("Left out: nothing within your budget");
    expect(screen.getByRole("status")).toHaveTextContent("Hall canteen A is cheaper and closer");
    expect(rec.getComparison).toHaveBeenCalledWith(
      ["hall-a", "cafe-b", "stall-c"],
      expect.objectContaining({ mode: "best_overall" }),
      expect.anything(),
    );
  });

  it("asks for a second place first", async () => {
    nav.search = "places=hall-a";
    render(
      <LocationProvider>
        <PlaceComparison />
      </LocationProvider>,
    );
    expect(screen.getByText("Choose at least two places")).toBeInTheDocument();
    expect(await screen.findByRole("button", { name: "Remove hall-a" })).toBeInTheDocument();
    expect(rec.getComparison).not.toHaveBeenCalled();
  });
});
