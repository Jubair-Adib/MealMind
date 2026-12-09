import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { HealthyFood } from "@/app/healthy/healthy-food";
import { NutritionForm } from "@/components/admin/nutrition-form";
import type { AdminMenuItem, HealthyItemsResponse, Nutrition } from "@/types/api";

const api = vi.hoisted(() => ({
  HEALTHY_PAGE: 20,
  getHealthyItems: vi.fn(),
  saveNutrition: vi.fn(),
  deleteNutrition: vi.fn(),
}));
vi.mock("@/services/nutrition", () => api);

const nutrition = (patch: Partial<Nutrition> = {}): Nutrition => ({
  serving_description: "1 plate",
  serving_grams: 450,
  calories_kcal: 600,
  protein_g: 30,
  carbs_g: 75,
  fat_g: 18,
  energy_shares: { protein: 0.21, carbs: 0.52, fat: 0.28 },
  basis: "estimate",
  source: "Bangladesh Food Composition Table 2013",
  updated_at: "2026-12-05T06:00:00Z",
  synthetic_dataset: null,
  ...patch,
});

const RULES = {
  high_protein: "At least 20 g protein per serving.",
  low_calorie: "At most 400 kcal per serving.",
  vegetarian: "Marked vegetarian, with a recorded source.",
  less_oily: "At most 10 g fat per serving.",
  balanced: "300-900 kcal with balanced energy.",
  budget_protein: "At least 10 g protein and 0.2 g protein per taka.",
};

const response = (patch: Partial<HealthyItemsResponse> = {}): HealthyItemsResponse => ({
  filters: [],
  rules: RULES,
  items: [
    {
      id: "i1",
      name: "Chicken curry with rice",
      price_bdt: 120,
      price_checked_at: null,
      is_vegetarian: false,
      place: {
        slug: "bhorer-alo",
        name: "Bhorer Alo Canteen",
        category_name: "Canteen",
        area_name: "TSC",
        synthetic_dataset: null,
      },
      nutrition: nutrition({ basis: "verified", source: "Standard recipe weighed on site" }),
      tags: ["high_protein", "balanced", "budget_protein"],
      protein_per_taka: 0.25,
    },
  ],
  total: 1,
  limit: 20,
  offset: 0,
  items_with_nutrition: 4,
  ...patch,
});

describe("healthy food mode", () => {
  beforeEach(() => vi.clearAllMocks());

  it("lists items with nutrition per serving, basis, source and matched tags", async () => {
    api.getHealthyItems.mockResolvedValue(response());
    render(<HealthyFood />);
    const card = within((await screen.findByText("Chicken curry with rice")).closest("article")!);
    expect(card.getByText("600 kcal")).toBeTruthy();
    expect(card.getByText("30 g")).toBeTruthy();
    expect(card.getByText("Verified nutrition")).toBeTruthy();
    expect(card.getByText(/Standard recipe weighed on site/)).toBeTruthy();
    expect(
      within(card.getByRole("list", { name: "Matches" }))
        .getAllByRole("listitem")
        .map((l) => l.textContent),
    ).toEqual(["High protein", "Balanced meal", "Budget protein", "2.5 g protein per Tk 10"]);
    // The rule behind each filter comes from the API.
    expect(screen.getByText(RULES.less_oily)).toBeTruthy();
  });

  it("combines filters and shows an honest empty state", async () => {
    api.getHealthyItems.mockResolvedValue(response());
    render(<HealthyFood />);
    await screen.findByText("Chicken curry with rice");
    api.getHealthyItems.mockResolvedValue(response({ items: [], total: 0 }));
    fireEvent.click(screen.getByRole("button", { name: /High protein/ }));
    fireEvent.click(screen.getByRole("button", { name: /Vegetarian/ }));
    expect(screen.getByRole("button", { name: /High protein/ })).toHaveAttribute(
      "aria-pressed",
      "true",
    );
    await waitFor(() =>
      expect(api.getHealthyItems).toHaveBeenLastCalledWith(
        expect.objectContaining({ filters: ["high_protein", "vegetarian"], offset: 0 }),
        expect.anything(),
      ),
    );
    expect(await screen.findByText("Nothing matches these filters")).toBeTruthy();
    expect(screen.getByText(/Only items with recorded nutrition are listed/)).toBeTruthy();
  });
});

describe("admin nutrition form", () => {
  beforeEach(() => vi.clearAllMocks());

  const item = { id: "m1", name: "Dal", nutrition: null } as unknown as AdminMenuItem;

  it("requires values and a source, then saves basis and source", async () => {
    api.saveNutrition.mockResolvedValue({});
    const onDone = vi.fn();
    render(<NutritionForm item={item} onDone={onDone} />);
    fireEvent.click(screen.getByRole("button", { name: "Save nutrition" }));
    expect(screen.getByRole("alert")).toHaveTextContent("Enter calories, protein");

    for (const [label, value] of [
      ["Calories (kcal)", "150"],
      ["Protein (g)", "9"],
      ["Carbs (g)", "22"],
      ["Fat (g)", "3"],
    ]) {
      fireEvent.change(screen.getByLabelText(label!), { target: { value } });
    }
    fireEvent.click(screen.getByRole("button", { name: "Save nutrition" }));
    expect(screen.getByRole("alert")).toHaveTextContent("Say where the values come from");

    fireEvent.change(screen.getByLabelText("Source"), {
      target: { value: "Bangladesh Food Composition Table 2013: masur dal 150 g" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Save nutrition" }));
    await waitFor(() => expect(onDone).toHaveBeenCalled());
    expect(api.saveNutrition).toHaveBeenCalledWith("m1", {
      serving_description: "1 plate",
      serving_grams: null,
      calories_kcal: 150,
      protein_g: 9,
      carbs_g: 22,
      fat_g: 3,
      basis: "estimate",
      source: "Bangladesh Food Composition Table 2013: masur dal 150 g",
    });
  });
});
