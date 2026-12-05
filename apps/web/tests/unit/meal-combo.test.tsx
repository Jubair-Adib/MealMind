import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { ComboBuilder } from "@/app/combo/combo-builder";
import type { ComboResponse, MealCombo } from "@/types/api";

const api = vi.hoisted(() => ({ getCombos: vi.fn() }));
vi.mock("@/services/meal-combos", () => api);

const combo = (patch: Partial<MealCombo> = {}): MealCombo => ({
  place: {
    id: "p1",
    slug: "bhorer-alo",
    name: "Bhorer Alo Canteen",
    category_name: "Canteen",
    area_name: "TSC",
    rating_average: 4.2,
    rating_count: 31,
    synthetic_dataset: "demo",
  },
  items: [
    {
      id: "i1",
      name: "Rice, dal & bhaji",
      price_bdt: 45,
      price_checked_at: "2026-12-01T06:00:00Z",
      groups: ["rice", "vegetable", "dal"],
    },
    {
      id: "i2",
      name: "Chicken curry",
      price_bdt: 40,
      price_checked_at: null,
      groups: ["protein"],
    },
  ],
  total_bdt: 85,
  saved_bdt: 15,
  covered: ["rice", "protein", "vegetable", "dal"],
  missing: [],
  ...patch,
});

const response = (combos: MealCombo[], budget = 100): ComboResponse => ({
  budget_bdt: budget,
  wanted: ["rice", "protein", "vegetable", "dal"],
  places_considered: combos.length,
  combos,
});

describe("smart meal combo", () => {
  beforeEach(() => vi.clearAllMocks());

  it("shows the best combo with prices, total and money saved, and no guessed protein", async () => {
    api.getCombos.mockResolvedValue(
      response([
        combo(),
        combo({
          place: { ...combo().place, id: "p2", slug: "nilkhet", name: "Nilkhet Bhaat Ghor" },
          items: [combo().items[0]!],
          total_bdt: 45,
          saved_bdt: 55,
          covered: ["rice", "vegetable", "dal"],
          missing: ["protein"],
        }),
      ]),
    );
    render(<ComboBuilder />);

    const items = within(await screen.findByRole("list", { name: "Items in this combo" }));
    expect(items.getAllByRole("listitem").map((li) => li.textContent)).toEqual([
      "Rice, dal & bhajirice · vegetables · dalTk45",
      "Chicken currymeat, fish or eggTk40",
    ]);
    expect(screen.getByText("Total cost").nextElementSibling?.textContent).toBe("Tk85");
    expect(screen.getByText("Money saved").nextElementSibling?.textContent).toBe("Tk15");
    expect(screen.getAllByText(/4\.2\/5 from 31 reviews/)).toHaveLength(2);
    expect(screen.getByText("Without meat, fish or egg")).toBeTruthy();
    expect(screen.queryByText(/Est\. protein/i)).toBeNull();
    expect(screen.getByText(/never guessed/)).toBeTruthy();
    expect(api.getCombos).toHaveBeenCalledWith(
      100,
      ["rice", "protein", "vegetable", "dal"],
      expect.anything(),
    );
  });

  it("shows protein only when every item has recorded nutrition", async () => {
    api.getCombos.mockResolvedValue(
      response([combo({ protein_g: 40, protein_basis: "estimate" })]),
    );
    render(<ComboBuilder />);
    expect(await screen.findByText("Est. protein")).toBeTruthy();
    expect(screen.getByText("40 g")).toBeTruthy();
    expect(screen.getByText(/recorded nutrition \(\s*estimate\)/)).toBeTruthy();
  });

  it("asks again when the budget or foods change", async () => {
    api.getCombos.mockResolvedValue(response([combo()]));
    render(<ComboBuilder />);
    await screen.findByText("Best combo");

    fireEvent.change(screen.getByLabelText("Your budget"), { target: { value: "60" } });
    fireEvent.click(screen.getByLabelText(/Meat, fish or egg/));
    await waitFor(() =>
      expect(api.getCombos).toHaveBeenLastCalledWith(
        60,
        ["rice", "vegetable", "dal"],
        expect.anything(),
      ),
    );
  });

  it("is honest when nothing fits or nothing is chosen", async () => {
    api.getCombos.mockResolvedValue(response([], 40));
    render(<ComboBuilder initialBudget={40} />);
    expect(await screen.findByText("No combo within Tk 40")).toBeTruthy();

    for (const name of [/^Rice/, /Meat, fish or egg/, /^Vegetables/, /^Dal/]) {
      fireEvent.click(screen.getByLabelText(name));
    }
    expect(screen.getByText("Choose at least one food")).toBeTruthy();
  });
});
