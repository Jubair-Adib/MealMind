import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { MealPlanner } from "@/app/plan/meal-planner";
import type { MealIntention, PlanOptions } from "@/types/api";

const api = vi.hoisted(() => ({
  getPlanOptions: vi.fn(),
  listMyPlans: vi.fn(),
  savePlan: vi.fn(),
  withdrawPlan: vi.fn(),
}));
vi.mock("@/services/meal-plans", () => api);

const options: PlanOptions = {
  first_day: "2026-12-05",
  last_day: "2026-12-12",
  places: [
    {
      id: "p1",
      name: "Bhorer Alo Canteen",
      slug: "bhorer-alo",
      category_name: "Canteen",
      area_name: "Science Library",
      is_synthetic: true,
      synthetic_dataset: "demo",
      items: [
        { id: "i1", name: "Chicken rice", price_bdt: 80, meal_times: ["lunch", "dinner"] },
        { id: "i2", name: "Khichuri", price_bdt: 60, meal_times: ["lunch"] },
        { id: "i3", name: "Paratha", price_bdt: 15, meal_times: ["breakfast"] },
      ],
    },
  ],
};

const plan = (patch: Partial<MealIntention> = {}): MealIntention => ({
  service_date: "2026-12-06",
  meal_time: "lunch",
  place_id: "p1",
  place_name: "Bhorer Alo Canteen",
  place_slug: "bhorer-alo",
  menu_item_id: "i2",
  item_name: "Khichuri",
  price_bdt: 60,
  updated_at: "2026-12-05T10:00:00Z",
  ...patch,
});

describe("meal planner", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    api.getPlanOptions.mockResolvedValue(options);
  });

  it("submits a plan for tomorrow's lunch and lists it", async () => {
    api.listMyPlans.mockResolvedValue([]);
    api.savePlan.mockResolvedValue(plan({ menu_item_id: "i1", item_name: "Chicken rice" }));
    render(<MealPlanner />);

    expect(await screen.findByRole("option", { name: "Tomorrow" })).toBeTruthy();
    expect(screen.getByLabelText(/Bhorer Alo Canteen/)).toHaveProperty("checked", true);
    // Lunch items only; breakfast items appear under breakfast.
    expect(screen.getByLabelText(/Khichuri/)).toBeTruthy();
    expect(screen.queryByLabelText(/Paratha/)).toBeNull();
    expect(screen.getByLabelText("Snacks & drinks")).toHaveProperty("disabled", true);

    fireEvent.click(screen.getByRole("button", { name: "Submit meal intention" }));
    await waitFor(() =>
      expect(api.savePlan).toHaveBeenCalledWith("2026-12-06", "lunch", "p1", "i1"),
    );
    expect(await screen.findByText(/Saved: lunch tomorrow, Chicken rice/)).toBeTruthy();
    expect(screen.getByRole("button", { name: "Update my plan" })).toBeTruthy();
  });

  it("shows a saved plan and withdraws it", async () => {
    api.listMyPlans.mockResolvedValue([plan()]);
    api.withdrawPlan.mockResolvedValue(undefined);
    render(<MealPlanner />);

    expect(await screen.findByRole("button", { name: "Update my plan" })).toBeTruthy();
    expect(screen.getByLabelText(/Khichuri/)).toHaveProperty("checked", true);
    fireEvent.click(screen.getByRole("button", { name: /Withdraw lunch plan for Tomorrow/ }));
    await waitFor(() => expect(api.withdrawPlan).toHaveBeenCalledWith("2026-12-06", "lunch"));
    expect(await screen.findByText("No plans yet.")).toBeTruthy();
  });

  it("switches to the items of another meal", async () => {
    api.listMyPlans.mockResolvedValue([]);
    render(<MealPlanner />);
    fireEvent.click(await screen.findByLabelText("Breakfast"));
    expect(screen.getByLabelText(/Paratha/)).toHaveProperty("checked", true);
    expect(screen.queryByLabelText(/Khichuri/)).toBeNull();
  });
});
