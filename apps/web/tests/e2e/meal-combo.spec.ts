import { expect, test } from "@playwright/test";

test("a student builds a meal within a budget without signing in", async ({ page }) => {
  test.skip(!process.env.E2E_SEED_PASSWORD, "Run via `make e2e` (needs the synthetic seed menu)");

  await page.goto("/");
  await page.getByRole("link", { name: "Build a meal for Tk 100" }).click();
  await expect(page).toHaveURL(/\/combo$/);

  // Tk 100: the seed canteen's rice and dal set fits; the egg curry would go over budget.
  const best = page.locator("article", { hasText: "Best combo" });
  await expect(best.getByText("[DEV] Synthetic Canteen Alpha")).toBeVisible();
  const items = best.getByRole("list", { name: "Items in this combo" }).getByRole("listitem");
  await expect(items).toHaveCount(1);
  await expect(items.first()).toContainText("Rice and dal set");
  const [total, saved] = [
    best.getByRole("definition").first(),
    best.getByRole("definition").nth(1),
  ];
  await expect(total).toHaveText("Tk60");
  await expect(saved).toHaveText("Tk40");
  await expect(best.getByText(/over Tk 100: meat, fish or egg · vegetables/)).toBeVisible();

  // Tk 150: egg curry joins the plate (60 + 80 = 140, Tk 10 saved).
  const slider = page.getByLabel("Your budget");
  await slider.focus();
  await page.keyboard.press("End");
  await expect(items).toHaveCount(2);
  await expect(items.nth(1)).toContainText("Egg curry meal");
  await expect(total).toHaveText("Tk140");
  await expect(saved).toHaveText("Tk10");
  // Both items have (synthetic) nutrition recorded: 16 g + 24 g, labelled an estimate.
  await expect(best.getByText("Est. protein")).toBeVisible();
  await expect(best.getByText("40 g")).toBeVisible();
});
