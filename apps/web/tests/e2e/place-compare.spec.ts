import { expect, test } from "@playwright/test";

test("a student compares two places side by side", async ({ page }) => {
  test.skip(!process.env.E2E_SEED_PASSWORD, "Run via `make e2e` (needs the synthetic seed places)");

  await page.goto("/places/dev-synthetic-canteen-alpha");
  await page.getByRole("link", { name: "Compare", exact: true }).click();
  await expect(page).toHaveURL(/\/compare\?places=dev-synthetic-canteen-alpha$/);
  await expect(page.getByText("Choose at least two places")).toBeVisible();
  await expect(
    page.getByRole("button", { name: /Remove \[DEV\] Synthetic Canteen Alpha/ }),
  ).toBeVisible();

  await page.getByLabel("Add a place").fill("Gamma");
  await page.getByRole("button", { name: "Add [DEV] Synthetic Restaurant Gamma" }).click();
  await expect(page).toHaveURL(/places=dev-synthetic-canteen-alpha,dev-synthetic-restaurant-gamma/);

  const table = page.getByRole("table");
  await expect(table.getByRole("columnheader", { name: /Canteen Alpha/ })).toBeVisible();
  await expect(table.getByRole("columnheader", { name: /Restaurant Gamma/ })).toBeVisible();
  for (const row of [
    "Typical price",
    "Walking time",
    "Taste",
    "Hygiene",
    "Environment",
    "Reviews",
    "Match score",
  ]) {
    await expect(table.getByRole("rowheader", { name: new RegExp(`^${row}`) })).toBeVisible();
  }
  // Gamma's cheapest item is over the default budget: it is shown, but left out of the match.
  const match = table.getByRole("row", { name: /^Match score/ });
  await expect(match).toContainText("Left out: nothing within your budget");
  await expect(page.getByRole("status")).toContainText(
    /budget excludes \[DEV\] Synthetic Restaurant Gamma/,
  );
});
