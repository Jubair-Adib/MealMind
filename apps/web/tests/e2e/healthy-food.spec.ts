import { expect, test } from "@playwright/test";

test("a student filters healthy food and sees labelled nutrition", async ({ page }) => {
  test.skip(!process.env.E2E_SEED_PASSWORD, "Run via `make e2e` (needs the synthetic seed menu)");

  await page.goto("/");
  await page.getByRole("link", { name: "Healthy food" }).click();
  await expect(page).toHaveURL(/\/healthy$/);
  await expect(page.getByText("At least 20 g protein per serving.")).toBeVisible();

  await page.getByRole("button", { name: /High protein/ }).click();
  await page.getByRole("button", { name: /Balanced meal/ }).click();
  const results = page.getByRole("heading", { name: /items?: high protein \+ balanced meal/ });
  await expect(results).toBeVisible();
  const egg = page.locator("article", { hasText: "Egg curry meal" });
  await expect(egg).toBeVisible();
  await expect(egg.getByText("720 kcal")).toBeVisible();
  await expect(egg.getByText("Nutrition estimate")).toBeVisible();
  await expect(egg.getByText(/Synthetic test value/)).toBeVisible();
  // Chicken meal has 35.6 % of its energy from fat: high protein, but not balanced.
  await expect(page.locator("article", { hasText: "Chicken meal" })).toHaveCount(0);

  // The place menu shows the same values with their label.
  await egg.getByRole("link", { name: /Canteen Alpha/ }).click();
  await expect(page.getByText(/720 kcal · 24 g protein/)).toBeVisible();
});
