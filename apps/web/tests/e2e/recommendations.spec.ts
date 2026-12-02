import { expect, test, type Page } from "@playwright/test";
import { registerViaUi, uniqueEmail } from "./helpers";

/** Recommendations on the seeded [DEV] fixtures (test database, DEMO_MODE off). */

const AREA = "[DEV] Synthetic Area North (DEV data)";

/** On phones the location/budget panel is collapsed behind a summary button. */
async function openSituation(page: Page) {
  const toggle = page.getByRole("button", { name: /Change location, budget or walking limit/ });
  if (await toggle.isVisible()) await toggle.click();
}

async function results(page: Page) {
  const list = page.getByRole("list", { name: "Ranked recommendations" });
  await expect(list.getByTestId("recommendation").first()).toBeVisible();
  return list;
}

test("anonymous students get explained recommendations and can switch modes", async ({ page }) => {
  await page.route(/tile\.openstreetmap\.org/, (r) => r.abort());
  await page.goto("/recommendations");
  await expect(page.getByRole("heading", { level: 1, name: "Recommended for you" })).toBeVisible();
  const list = await results(page);
  await expect(page.getByText(/distance not used \(no starting point\)/)).toBeVisible();

  const first = list.getByTestId("recommendation").first();
  await expect(first.getByLabel(/^Match \d+ out of 100$/)).toBeVisible();
  await first.getByRole("button", { name: "Why this place?" }).click();
  const table = first.getByRole("table", { name: "Score by factor" });
  await expect(table).toBeVisible();
  await expect(table.getByRole("row", { name: /Distance/ })).toContainText("not used");
  await expect(first.getByText(/not an official inspection/)).toBeVisible();

  // A distance-based mode needs a starting point.
  await page.getByRole("radio", { name: "Closest acceptable" }).click();
  await expect(page).toHaveURL(/mode=closest_acceptable/);
  await expect(page.getByText("Choose a starting point")).toBeVisible();
  await openSituation(page);
  await page.getByLabel("Or choose an area").selectOption({ label: AREA });
  const near = await results(page);
  await expect(near.getByTestId("recommendation").first()).toContainText("(estimate)");
  await expect(page.getByText(/Rule:.*70 % distance/)).toBeVisible();

  // Hard limits remove places and the empty state says why.
  await page.getByRole("button", { name: "≤ 5 min" }).click();
  await expect(page).toHaveURL(/walk=5/);
  await expect(page.getByText("No places fit these limits")).toBeVisible();
  await expect(page.getByText(/beyond your walking limit/)).toBeVisible();

  const overflow = await page.evaluate(
    () => document.documentElement.scrollWidth - document.documentElement.clientWidth,
  );
  expect(overflow).toBeLessThanOrEqual(0);
});

test("signed-in students save preferences, allow history and give feedback", async ({
  page,
}, info) => {
  await registerViaUi(page, uniqueEmail("recs", info.project.name));
  await page.goto("/account/preferences");
  await expect(page.getByRole("heading", { name: "Recommendation preferences" })).toBeVisible();
  await expect(page.getByText("Currently the student defaults.")).toBeVisible();
  await page.getByLabel("Price").fill("5");
  await page.getByLabel("Distance").fill("0");
  await page.getByLabel("Usual budget per item (Tk)").fill("100");
  await page.getByRole("button", { name: "Save preferences" }).click();
  await expect(page.getByText("Preferences saved.")).toBeVisible();
  await expect(page.getByText("Your own weights.")).toBeVisible();

  await page.goto("/recommendations");
  await results(page);
  await expect(page.getByText("Your saved preferences")).toBeVisible();
  await expect(page.getByText(/budget Tk 100/)).toBeVisible();

  // Feedback only after explicit consent to store recommendation history.
  await expect(page.getByRole("button", { name: "Good pick" })).toHaveCount(0);
  const consent = page.getByRole("checkbox", { name: /Save my recommendations and feedback/ });
  await consent.click();
  await expect(consent).toBeChecked();
  const card = (await results(page)).getByTestId("recommendation").first();
  await card.getByRole("button", { name: "Good pick" }).click();
  await expect(card.getByText("Thanks for the feedback.")).toBeVisible();

  // Temporary adjustments do not overwrite saved preferences.
  await page.getByRole("button", { name: /Adjust what matters/ }).click();
  await page.getByLabel("Hygiene").fill("5");
  await page.getByRole("button", { name: "Update results" }).click();
  await expect(page.getByText("Custom for this view")).toBeVisible();
});

test("place pages show how the place matches the student", async ({ page }) => {
  await page.goto("/places/dev-synthetic-canteen-alpha");
  const match = page.getByRole("region", { name: "How it matches you" });
  await expect(match).toBeVisible();
  await match.getByRole("button", { name: "Show score breakdown" }).click();
  await expect(match.getByRole("table", { name: "Score by factor" })).toBeVisible();
  await page.goto("/places/dev-synthetic-restaurant-gamma");
  await expect(page.getByRole("region", { name: "How it matches you" })).toContainText(
    "Not recommended right now: nothing within your budget",
  );
});

test("home page shows recommendations and phones can reach them", async ({ page }, info) => {
  await page.goto("/");
  const teaser = page.getByRole("region", { name: "Recommended for you" });
  await expect(teaser.getByRole("listitem").first()).toBeVisible();
  if (info.project.name === "chromium-mobile") {
    await page
      .getByRole("navigation", { name: "Quick navigation" })
      .getByRole("link", { name: "For you" })
      .click();
  } else {
    await page
      .getByRole("navigation", { name: "Main" })
      .getByRole("link", { name: "For you" })
      .click();
  }
  await expect(page).toHaveURL(/\/recommendations$/);
});
