import { render, screen, within } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { DashboardView } from "@/app/admin/canteen-demand/dashboard-view";
import type { CanteenDashboard } from "@/types/api";

const api = vi.hoisted(() => ({ getDashboard: vi.fn() }));
vi.mock("@/services/canteen-demand", () => api);

const dashboard = (patch: Partial<CanteenDashboard> = {}): CanteenDashboard => ({
  place: {
    id: "p1",
    name: "Bhorer Alo Canteen",
    slug: "bhorer-alo",
    category_slug: "canteen",
    category_name: "Canteen",
    is_synthetic: true,
    recorded_days: 300,
    first_sales_date: "2026-02-08",
    latest_sales_date: "2026-12-04",
  },
  day: "2026-12-04",
  is_today: false,
  has_records: true,
  meals_sold: 218,
  meals_prepared: 240,
  leftover: 12,
  leftover_unrecorded: 0,
  revenue_bdt: 14820,
  revenue_unpriced_items: 0,
  sold_same_day_last_week: 200,
  rating_average: 4.2,
  rating_count: 31,
  student_plans_next_day: 3,
  synthetic: true,
  items: [
    {
      menu_item_id: "a",
      item_name: "Chicken rice",
      sold: 96,
      prepared: 100,
      leftover: 4,
      sold_out: false,
      revenue_bdt: 7680,
    },
    {
      menu_item_id: "b",
      item_name: "Khichuri",
      sold: 52,
      prepared: 52,
      leftover: 0,
      sold_out: true,
      revenue_bdt: 3120,
    },
  ],
  ...patch,
});

describe("canteen manager dashboard", () => {
  beforeEach(() => vi.clearAllMocks());

  it("shows the four headline numbers and sales by food", async () => {
    api.getDashboard.mockResolvedValue(dashboard());
    render(<DashboardView placeId="p1" />);

    expect(await screen.findByText("218")).toBeTruthy();
    expect(screen.getByText("+18 vs the same day last week (200)")).toBeTruthy();
    expect(screen.getByLabelText("Tk 14820")).toBeTruthy();
    expect(screen.getByText("12")).toBeTruthy();
    expect(screen.getByText("4.2/5")).toBeTruthy();
    expect(screen.getByText(/Average of 31 published reviews/)).toBeTruthy();
    expect(screen.getByText(/latest recorded day/)).toBeTruthy();
    expect(screen.getByText(/Synthetic data\./)).toBeTruthy();
    expect(screen.getByText(/3 students have planned a meal here/)).toBeTruthy();

    const bars = within(screen.getByRole("list", { name: "Meals sold per item" }));
    const rows = bars.getAllByRole("listitem");
    expect(rows.map((r) => r.textContent)).toEqual([
      "Chicken rice96 sold",
      "Khichuri52 soldsold out",
    ]);
    expect(api.getDashboard).toHaveBeenCalledWith("p1", undefined, expect.anything());
  });

  it("is honest about missing data", async () => {
    api.getDashboard.mockResolvedValue(
      dashboard({
        has_records: false,
        items: [],
        meals_sold: 0,
        leftover: null,
        rating_average: null,
        rating_count: 0,
        sold_same_day_last_week: null,
        student_plans_next_day: 0,
        synthetic: false,
      }),
    );
    render(<DashboardView placeId="p1" />);
    expect(await screen.findByText("No sales recorded for this day")).toBeTruthy();
    expect(screen.getByText("No published reviews yet.")).toBeTruthy();
    expect(screen.getAllByText("—").length).toBe(2);
    expect(screen.queryByText(/Synthetic data\./)).toBeNull();
  });
});
