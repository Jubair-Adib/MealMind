import { expect, test } from "@playwright/test";

test("home page introduces MealMind and links into discovery", async ({ page }) => {
  await page.goto("/");
  await expect(
    page.getByRole("heading", { level: 1, name: "Eat well near campus, on a student budget" }),
  ).toBeVisible();
  await page
    .getByRole("navigation", { name: "Browse by budget" })
    .getByRole("link", { name: "Meals under Tk 80" })
    .click();
  await expect(page).toHaveURL(/\/places\?budget=80$/);
  await page.goto("/");
  await expect(page.getByRole("heading", { name: "System status" })).toBeVisible();
});

test("page has no horizontal overflow", async ({ page }) => {
  await page.goto("/");
  const overflow = await page.evaluate(
    () => document.documentElement.scrollWidth - document.documentElement.clientWidth,
  );
  expect(overflow).toBeLessThanOrEqual(0);
});

test("web app manifest is served", async ({ request }) => {
  const response = await request.get("/manifest.webmanifest");
  expect(response.ok()).toBeTruthy();
  const manifest = (await response.json()) as { name: string; display: string };
  expect(manifest).toMatchObject({ name: "MealMind", display: "standalone" });
});
