import { expect, test } from "@playwright/test";
import { signInViaUi } from "./helpers";

const ALPHA = "[DEV] Synthetic Canteen Alpha";
const ZETA = "[DEV] Synthetic Street Food Zeta";

test("department and hall picks, with hard walking limits", async ({ page }) => {
  const seedPassword = process.env.E2E_SEED_PASSWORD;
  test.skip(!seedPassword, "Run via `make e2e` (needs the synthetic peers and their reviews)");

  await page.goto("/campus");
  await expect(page.getByText("Sign in to see your campus picks")).toBeVisible();

  await signInViaUi(page, "dev-student@mealmind.test", seedPassword!);
  await expect(page).toHaveURL(/\/(account|profile\/setup)$/);
  await page.goto("/campus");

  const dept = page.getByRole("region", { name: "Popular among DEV-DA students" });
  await expect(dept.getByRole("link", { name: ALPHA })).toBeVisible();
  await expect(dept.getByText("4 DEV-DA students rated it 4★+")).toBeVisible();
  await expect(dept.getByLabel(/^Match \d+ out of 100$/)).toBeVisible();

  const hall = page.getByRole("region", { name: /^Popular among \[DEV\] Synthetic Hall A/ });
  await expect(hall.getByRole("link", { name: ALPHA })).toBeVisible();

  const near = page.getByRole("region", {
    name: "Popular near [DEV] Synthetic Department A building",
  });
  await expect(near.getByRole("link", { name: ALPHA })).toBeVisible();
  await expect(near.getByText(/from \[DEV\] Synthetic Department A building/)).toBeVisible();

  const gems = page.getByRole("region", { name: "Hidden gems near your department" });
  await expect(gems.getByRole("link", { name: ZETA })).toBeVisible();
  await expect(gems.getByText(/from only 3 reviews/)).toBeVisible();

  // Starting from Azimpur, Alpha is ~25 min away: popular, but beyond the 15-min walking limit.
  await page.getByLabel("Or choose an area").selectOption({ label: "Azimpur" });
  await expect(dept.getByText(/Nothing here yet within your budget/)).toBeVisible();
  await expect(dept.getByRole("link", { name: ALPHA })).toHaveCount(0);
  await expect(page.getByRole("region", { name: "Trending near Azimpur" })).toBeVisible();
});
