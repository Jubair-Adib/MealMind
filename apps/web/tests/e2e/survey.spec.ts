import { expect, test } from "@playwright/test";

test("the survey page shows aggregate results from the API with its caveat", async ({ page }) => {
  await page.goto("/about/survey");
  await expect(
    page.getByRole("heading", { level: 1, name: "What DU students told us" }),
  ).toBeVisible();
  await expect(page.getByText(/class survey, not a census/i)).toBeVisible();
  const importance = page.getByRole("list", { name: "Average importance of each factor" });
  await expect(importance.getByRole("listitem")).toHaveCount(10);
  await expect(page.getByText(/Default budget Tk 80/)).toBeVisible();
});

test("For You explains each mode with the survey share", async ({ page }) => {
  await page.goto("/recommendations?mode=best_value");
  await expect(page.getByText(/of surveyed DU students \(n = 51\) put this first/)).toBeVisible();
});
