import { expect, test } from "@playwright/test";
import { signInViaUi } from "./helpers";

test("a canteen manager sees only their canteen's dashboard", async ({ page }) => {
  const seedPassword = process.env.E2E_SEED_PASSWORD;
  test.skip(!seedPassword, "Run via `make e2e` (needs the synthetic seed canteen manager)");

  await signInViaUi(page, "dev-manager@mealmind.test", seedPassword!);
  await expect(page).toHaveURL(/\/(account|profile\/setup)$/);

  // "Manage" leads managers straight to their canteen dashboard.
  await page.goto("/");
  await page.getByRole("link", { name: "Manage", exact: true }).click();
  await expect(page).toHaveURL(/\/admin\/canteen-demand/);
  const sections = page.getByRole("navigation", { name: "Manage sections" });
  await expect(sections.getByRole("link")).toHaveText(["Canteen dashboard"]);

  const canteen = page.getByLabel("Canteen");
  await expect(canteen.locator("option")).toHaveCount(1);
  await expect(canteen.locator("option")).toContainText("[DEV] Synthetic Canteen Alpha");
  await expect(page.getByRole("tab", { name: "Dashboard" })).toHaveAttribute(
    "aria-selected",
    "true",
  );
  for (const label of ["Meals sold", "Estimated revenue", "Leftover meals", "Student rating"]) {
    await expect(page.getByText(label, { exact: true })).toBeVisible();
  }
  // Only admins get the managers panel.
  await expect(page.locator("#manager-email")).toHaveCount(0);

  // Other staff areas stay closed; the overview sends managers back to their canteen.
  await page.goto("/admin/places");
  await expect(page.getByText(/do not have permission/)).toBeVisible();
  await page.goto("/admin");
  await expect(page).toHaveURL(/\/admin\/canteen-demand/);
});
