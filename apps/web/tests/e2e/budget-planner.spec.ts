import { expect, test } from "@playwright/test";
import { registerViaUi, uniqueEmail } from "./helpers";

test("a student plans a weekly food budget and saves it", async ({ page }, info) => {
  test.skip(!process.env.E2E_SEED_PASSWORD, "Run via `make e2e` (needs the synthetic menus)");

  await page.goto("/budget");
  const form = page.getByRole("form", { name: "Student meal budget planner" });
  const perDay = form.getByText("Available per day").locator("xpath=following-sibling::*[1]");
  await expect(perDay).toHaveText("Tk200");
  const meals = form.getByRole("list", { name: "Per meal" }).getByRole("listitem");
  await expect(meals).toHaveText([
    "Breakfast25%Tk50",
    "Lunch40%Tk80",
    "Evening snacks10%Tk20",
    "Dinner25%Tk50",
  ]);

  // What the money buys, from the [DEV] menus; no fixture item is a breakfast item.
  const lunch = page
    .getByRole("article")
    .filter({ has: page.getByRole("heading", { name: "Lunch" }) });
  await expect(lunch.getByText(/within budget/)).toBeVisible();
  await expect(
    lunch.getByRole("list", { name: "Lunch options" }).getByRole("listitem").first(),
  ).toBeVisible();
  const breakfast = page
    .getByRole("article")
    .filter({ has: page.getByRole("heading", { name: "Breakfast" }) });
  await expect(breakfast.getByText(/No menu item is recorded for breakfast yet/)).toBeVisible();
  await expect(form.getByRole("link", { name: "Sign in" })).toBeVisible();

  // Ten days of the same total: Tk 140 a day; more for lunch.
  await form.getByText("10 days", { exact: true }).click();
  await expect(perDay).toHaveText("Tk140");
  await form.getByRole("slider", { name: /^Lunch/ }).fill("60");
  await expect(meals.nth(1)).toHaveText("Lunch60%Tk84");

  // Signed in, the plan is saved and comes back.
  await registerViaUi(page, uniqueEmail("budget", info.project.name));
  await page.goto("/budget");
  await form.getByText("5 days", { exact: true }).click();
  await expect(perDay).toHaveText("Tk280");
  await form.getByRole("button", { name: "Save my plan" }).click();
  await expect(form.getByRole("status")).toHaveText("Plan saved.");
  await page.reload();
  await expect(form.getByRole("button", { name: "Saved", exact: true })).toBeVisible();
  await expect(perDay).toHaveText("Tk280");
});
