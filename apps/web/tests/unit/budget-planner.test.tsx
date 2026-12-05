import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { BudgetPlanner } from "@/app/budget/budget-planner";
import { setShare } from "@/lib/meal-shares";
import type { BudgetOptions, BudgetPlanInput, MealOptions } from "@/types/api";

const api = vi.hoisted(() => ({
  getBudgetOptions: vi.fn(),
  getBudgetPlan: vi.fn(),
  saveBudgetPlan: vi.fn(),
  deleteBudgetPlan: vi.fn(),
}));
vi.mock("@/services/budget-planner", () => api);
const auth = vi.hoisted(() => ({ signedIn: false }));
vi.mock("@/hooks/use-auth", () => ({
  useAuth: () =>
    auth.signedIn
      ? { status: "authenticated", me: { user: { id: "u1" } } }
      : { status: "anonymous", me: null },
}));

const meal = (m: MealOptions["meal"], amount: number, patch: Partial<MealOptions> = {}) => ({
  meal: m,
  amount_bdt: amount,
  items_within: 0,
  places_within: 0,
  options: [],
  cheapest_bdt: null,
  shortfall_bdt: null,
  ...patch,
});

function options(q: BudgetPlanInput): BudgetOptions {
  const day = Math.floor(q.total_bdt / q.days);
  const amount = (pct: number) => Math.round((day * pct) / 100);
  return {
    plan: {
      saved: false,
      total_bdt: q.total_bdt,
      days: q.days,
      per_day_bdt: day,
      shares: q.shares,
      meals: (["breakfast", "lunch", "snacks", "dinner"] as const).map((m) => ({
        meal: m,
        share_pct: q.shares[m],
        amount_bdt: amount(q.shares[m]),
      })),
      updated_at: null,
    },
    meals: [
      meal("breakfast", amount(q.shares.breakfast)),
      meal("lunch", amount(q.shares.lunch), {
        items_within: 4,
        places_within: 2,
        options: [
          {
            item_id: "i1",
            item_name: "Bhuna khichuri",
            price_bdt: 75,
            place: {
              id: "p1",
              slug: "bhorer-alo",
              name: "Bhorer Alo",
              area_name: "TSC",
              rating_average: 4.3,
              rating_count: 12,
              synthetic_dataset: "demo",
            },
          },
        ],
      }),
      meal("snacks", amount(q.shares.snacks), { cheapest_bdt: 25, shortfall_bdt: 5 }),
      meal("dinner", amount(q.shares.dinner)),
    ],
    categories: {
      breakfast: ["breakfast"],
      lunch: ["rice-meals", "fast-food"],
      snacks: ["snacks", "beverages"],
      dinner: ["rice-meals", "fast-food"],
    },
  };
}

describe("meal budget planner", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    auth.signedIn = false;
    api.getBudgetOptions.mockImplementation((q: BudgetPlanInput) => Promise.resolve(options(q)));
  });

  it("rebalances the other meals so shares always add up to 100", () => {
    const base = { breakfast: 25, lunch: 40, snacks: 10, dinner: 25 };
    const more = setShare(base, "lunch", 60);
    expect(more).toEqual({ breakfast: 17, lunch: 60, snacks: 7, dinner: 16 });
    const skip = setShare(base, "breakfast", 0);
    expect(Object.values(skip).reduce((a, b) => a + b)).toBe(100);
    expect(skip.breakfast).toBe(0);
    expect(setShare({ breakfast: 0, lunch: 100, snacks: 0, dinner: 0 }, "lunch", 40)).toEqual({
      breakfast: 20,
      lunch: 40,
      snacks: 20,
      dinner: 20,
    });
  });

  it("shows the example plan, per-day amount and what each meal buys", async () => {
    render(<BudgetPlanner />);
    const form = within(screen.getByRole("form", { name: "Student meal budget planner" }));
    expect(await form.findByText("Available per day")).toBeTruthy();
    await waitFor(() =>
      expect(form.getByText("Available per day").nextElementSibling?.textContent).toBe("Tk200"),
    );
    const meals = within(form.getByRole("list", { name: "Per meal" }));
    expect(meals.getAllByRole("listitem").map((li) => li.textContent)).toEqual([
      "Breakfast25%Tk50",
      "Lunch40%Tk80",
      "Evening snacks10%Tk20",
      "Dinner25%Tk50",
    ]);
    expect(await screen.findByText("Bhuna khichuri")).toBeTruthy();
    expect(screen.getByText("4 items at 2 places within budget")).toBeTruthy();
    expect(screen.getByText(/the cheapest evening snacks item is Tk 25, Tk 5 more/)).toBeTruthy();
    expect(screen.getByText(/No menu item is recorded for breakfast yet/)).toBeTruthy();
    expect(screen.getByRole("link", { name: "Sign in" })).toBeTruthy();
  });

  it("asks the API again when days or shares change", async () => {
    render(<BudgetPlanner />);
    await screen.findByText("Bhuna khichuri");
    fireEvent.click(screen.getByLabelText("10 days"));
    fireEvent.change(screen.getByRole("slider", { name: /^Lunch/ }), { target: { value: "60" } });
    await waitFor(() =>
      expect(api.getBudgetOptions).toHaveBeenLastCalledWith(
        { total_bdt: 1400, days: 10, shares: { breakfast: 17, lunch: 60, snacks: 7, dinner: 16 } },
        expect.anything(),
      ),
    );
  });

  it("loads and saves a signed-in student's plan", async () => {
    auth.signedIn = true;
    const plan = {
      total_bdt: 500,
      days: 5,
      shares: { breakfast: 20, lunch: 50, snacks: 0, dinner: 30 },
    };
    api.getBudgetPlan.mockResolvedValue({ ...options(plan).plan, saved: true });
    api.saveBudgetPlan.mockImplementation((q: BudgetPlanInput) =>
      Promise.resolve({ ...options(q).plan, saved: true }),
    );
    render(<BudgetPlanner />);
    expect(await screen.findByRole("button", { name: "Saved" })).toBeTruthy();
    expect((screen.getByLabelText("5 days") as HTMLInputElement).checked).toBe(true);
    fireEvent.click(screen.getByLabelText("7 days"));
    fireEvent.click(screen.getByRole("button", { name: "Save my plan" }));
    await waitFor(() => expect(api.saveBudgetPlan).toHaveBeenCalledWith({ ...plan, days: 7 }));
    expect(await screen.findByText("Plan saved.")).toBeTruthy();
  });
});
