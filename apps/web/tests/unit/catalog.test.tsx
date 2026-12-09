import { render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { PlacesExplorer } from "@/app/places/places-explorer";
import { LocationProvider } from "@/components/location/location-provider";
import { dhakaLocalToIso } from "@/lib/admin-options";
import { formatBdt, priceRangeLabel, verificationLine } from "@/lib/catalog-format";
import { mapQueryString, placeQueryString } from "@/services/catalog";
import type { PlaceListItem } from "@/types/api";

vi.mock("next/navigation", () => ({
  useRouter: () => ({ replace: vi.fn(), push: vi.fn() }),
  usePathname: () => "/places",
  useSearchParams: () => new URLSearchParams("budget=80"),
}));

describe("catalogue formatting", () => {
  it("formats whole taka and never invents prices", () => {
    expect(formatBdt(1200)).toBe("Tk 1,200");
    expect(
      priceRangeLabel({ min_bdt: 40, max_bdt: 80, known_price_items: 2, unknown_price_items: 1 }),
    ).toBe("Tk 40 – Tk 80");
    expect(
      priceRangeLabel({ min_bdt: 60, max_bdt: 60, known_price_items: 1, unknown_price_items: 0 }),
    ).toBe("Tk 60");
    expect(
      priceRangeLabel({
        min_bdt: null,
        max_bdt: null,
        known_price_items: 0,
        unknown_price_items: 3,
      }),
    ).toBe("Prices not collected yet");
  });

  it("only claims verification with a date", () => {
    expect(verificationLine("verified", "2026-11-20T06:00:00Z")).toBe(
      "Details verified 20 Nov 2026",
    );
    expect(verificationLine("verified", null)).toBe("Verified");
    expect(verificationLine("unverified", null)).toBe("Not yet verified");
  });

  it("maps UI filters to the API contract", () => {
    const qs = new URLSearchParams(
      placeQueryString({
        q: "khichuri",
        budget: 80,
        area: "nilkhet",
        status: ["active"],
        sort: "price_low",
        page: 3,
      }),
    );
    expect(qs.get("budget_bdt")).toBe("80");
    expect(qs.getAll("status")).toEqual(["active"]);
    expect(qs.get("offset")).toBe("40");
    expect(qs.get("sort")).toBe("price_low");
    expect(new URLSearchParams(placeQueryString({})).get("sort")).toBeNull();
  });

  it("asks the map for every match: same filters, no sort or paging", () => {
    const qs = new URLSearchParams(
      mapQueryString({ q: "khichuri", budget: 80, area: "nilkhet", sort: "price_low", page: 3 }),
    );
    expect(qs.get("q")).toBe("khichuri");
    expect(qs.get("budget_bdt")).toBe("80");
    expect(qs.get("area")).toBe("nilkhet");
    expect(qs.has("limit") || qs.has("offset") || qs.has("sort")).toBe(false);
  });

  it("converts Dhaka local times to explicit +06:00 timestamps", () => {
    expect(dhakaLocalToIso("2026-11-20T13:45")).toBe("2026-11-20T13:45:00+06:00");
  });
});

const place: PlaceListItem = {
  id: "p1",
  slug: "street-food-zeta",
  name: "Street Food Zeta",
  category: { slug: "street-food", name: "Street-food vendor" },
  area: { slug: "nilkhet", name: "Nilkhet", kind: "commercial_area" },
  status: "temporarily_closed",
  address: null,
  prices: { min_bdt: 40, max_bdt: 50, known_price_items: 2, unknown_price_items: 1 },
  within_budget_items: 2,
  verification_status: "unverified",
  last_verified_at: null,
  data_source: "synthetic_seed",
  is_synthetic: true,
  has_location: true,
  latitude: 23.7335,
  longitude: 90.3925,
  distance: null,
};

function renderExplorer() {
  return render(
    <LocationProvider>
      <PlacesExplorer />
    </LocationProvider>,
  );
}

describe("PlacesExplorer", () => {
  it("renders budget matches, unknown prices, status and dev labels", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockImplementation(async (url: string) => {
        if (url.startsWith("/api/v1/places?")) {
          expect(url).toContain("budget_bdt=80");
          return Response.json({ items: [place], total: 1, limit: 20, offset: 0, sort: "name" });
        }
        return Response.json([]);
      }),
    );
    renderExplorer();
    expect(await screen.findByText("Street Food Zeta")).toBeInTheDocument();
    expect(screen.getByText("2 items within budget")).toBeInTheDocument();
    expect(screen.getByText("1 with unknown price")).toBeInTheDocument();
    expect(screen.getByText("Temporarily closed")).toBeInTheDocument();
    expect(screen.getByText("DEV data")).toBeInTheDocument();
    expect(screen.getByRole("status")).toHaveTextContent(
      "1 place with something at or under Tk 80",
    );
  });

  it("shows an empty state that explains the budget rule", async () => {
    vi.stubGlobal(
      "fetch",
      vi
        .fn()
        .mockImplementation(async (url: string) =>
          url.startsWith("/api/v1/places?")
            ? Response.json({ items: [], total: 0, limit: 20, offset: 0, sort: "name" })
            : Response.json([]),
        ),
    );
    renderExplorer();
    expect(await screen.findByText("No places match")).toBeInTheDocument();
    expect(screen.getByText(/only items with a confirmed price/)).toBeInTheDocument();
  });
});
