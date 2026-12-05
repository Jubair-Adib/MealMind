import { expect, test } from "@playwright/test";
import { signInViaUi } from "./helpers";

test("canteen staff update the live crowd and students see it on the monitor", async ({ page }) => {
  const seedPassword = process.env.E2E_SEED_PASSWORD;
  test.skip(!seedPassword, "Run via `make e2e` (needs the synthetic seed canteen manager)");

  // Signed out: the place shows the crowd section and asks to sign in to report.
  await page.goto("/places/dev-synthetic-canteen-alpha");
  const crowd = page.getByRole("region", { name: "Crowd right now" });
  await expect(crowd.getByRole("link", { name: "Sign in" })).toBeVisible();

  await signInViaUi(page, "dev-manager@mealmind.test", seedPassword!);
  await expect(page).toHaveURL(/\/(account|profile\/setup)$/);
  await page.goto("/places/dev-synthetic-canteen-alpha");
  await crowd.getByRole("button", { name: "Update crowd (staff)" }).click();
  await crowd.getByLabel(/^Low/).check();
  await crowd.getByLabel("Under 5 min").check();
  await crowd.getByRole("button", { name: "Send report" }).click();
  await expect(crowd.getByRole("status")).toContainText("your report is live");
  await expect(crowd.getByText("Updated by canteen staff")).toBeVisible();
  await expect(crowd.getByText("under 5 min")).toBeVisible();

  await page.goto("/crowd");
  await expect(page.getByRole("heading", { name: "Campus crowd monitor" })).toBeVisible();
  const card = page
    .getByRole("listitem")
    .filter({ has: page.getByRole("link", { name: "[DEV] Synthetic Canteen Alpha" }) });
  await expect(card.getByText("Low", { exact: true })).toBeVisible();
  await expect(card.getByText("under 5 min")).toBeVisible();
  await expect(card.getByText(/Updated by canteen staff/)).toBeVisible();
});
