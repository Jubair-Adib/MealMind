import { expect, test, type Page } from "@playwright/test";

/**
 * Maps, location and walking estimates against the synthetic fixtures seeded by `make e2e`.
 * Synthetic distances from "[DEV] Synthetic Area North" (23.7335, 90.3925), straight line:
 *   Alpha ≈ 385 m (~7 min est.), Zeta ≈ 458 m (~8), Gamma ≈ 625 m (~11), Delta ≈ 644 m (~12).
 * The API runs with ROUTING_PROVIDER=test_fixture, so no routing request leaves the machine,
 * and every map-tile request is intercepted here: no traffic reaches OpenStreetMap.
 */

const ALPHA = "[DEV] Synthetic Canteen Alpha";
const ZETA = "[DEV] Synthetic Street Food Zeta";
const GAMMA = "[DEV] Synthetic Restaurant Gamma";
const AREA = "[DEV] Synthetic Area North (DEV data)";

async function blockTiles(page: Page): Promise<string[]> {
  const requested: string[] = [];
  await page.route(/tile\.openstreetmap\.org/, (route) => {
    requested.push(route.request().url());
    return route.abort();
  });
  return requested;
}

async function openFilters(page: Page) {
  const toggle = page.getByRole("button", { name: /^Filters/ });
  if (await toggle.isVisible()) await toggle.click();
}

test("choosing an area sorts nearest first, filters by estimated walk and labels estimates", async ({
  page,
}) => {
  await blockTiles(page);
  await page.goto("/places");
  await expect(page.getByRole("link", { name: /Synthetic Canteen Alpha/ })).toBeVisible();
  await expect(page.getByRole("button", { name: "≤ 10 min" })).toHaveCount(0);

  await page.getByLabel("Or choose an area").selectOption({ label: AREA });
  await expect(page.getByRole("status").filter({ hasText: "From:" })).toContainText(AREA);
  await openFilters(page);
  await expect(page.getByLabel("Sort by")).toHaveValue("nearest");

  const rows = page.getByRole("list").last().getByRole("link");
  await expect(rows.first()).toContainText(ALPHA);
  await expect(rows.first()).toContainText(/≈ 3[89]0 m away · ~7 min walk/);
  await expect(rows.first()).toContainText("(straight-line estimate)");
  // Places without surveyed coordinates cannot be placed within a radius; the page says so.
  await expect(page.getByText(/within 1\.5 km \(straight line\)/)).toBeVisible();
  await expect(page.getByText(/no surveyed location yet, so they are not included/)).toBeVisible();

  await page.getByRole("button", { name: "≤ 10 min" }).click();
  await expect(page).toHaveURL(/walk=10/);
  await expect(page.getByRole("link", { name: /Synthetic Street Food Zeta/ })).toBeVisible();
  await expect(page.getByRole("link", { name: new RegExp(escape(GAMMA)) })).toHaveCount(0);
  await expect(page.getByText(/within an estimated 10-minute walk/)).toBeVisible();

  await page.getByRole("button", { name: "≤ 5 min" }).click();
  await expect(page.getByText("No places match")).toBeVisible();
  await expect(page.getByText(/Nothing within an estimated 5-minute walk/)).toBeVisible();
});

test("map view asks before loading tiles, survives tile failure and previews markers", async ({
  page,
}) => {
  const tiles = await blockTiles(page);
  await page.goto("/places?view=map");
  await expect(page.getByText("Map is off")).toBeVisible();
  expect(tiles).toHaveLength(0); // nothing requested before consent

  await page.getByRole("button", { name: "Show map" }).click();
  const map = page.getByTestId("place-map");
  await expect(map).toBeVisible();
  await expect(page.getByText(/Map background unavailable/)).toBeVisible();
  await expect(page.getByText("© OpenStreetMap contributors", { exact: false })).toBeVisible();
  await expect(page.getByText(/Grey dashed markers are synthetic development data/)).toBeVisible();
  await expect(page.getByText(/have no surveyed location and are not on the map/)).toBeVisible();
  // The map shows every matching place, not just the current page of the list.
  await expect(page.getByText(/The map shows all \d+ matching places\./)).toBeVisible();

  // The four synthetic places with coordinates (plus any parallel admin-test places).
  const markers = page.locator("path.leaflet-interactive");
  await expect(markers.first()).toBeVisible();
  expect(await markers.count()).toBeGreaterThanOrEqual(4);
  // Leaflet handles clicks on the SVG path; dispatching avoids overlapping tooltips/banners.
  await markers.first().dispatchEvent("click");
  const preview = page.getByTestId("map-preview");
  await expect(preview).toBeVisible();
  await expect(preview.getByRole("link", { name: "View details" })).toBeVisible();

  await page.getByRole("button", { name: "List", exact: true }).click();
  await expect(page).not.toHaveURL(/view=map/);
  await expect(page.getByTestId("place-map")).toHaveCount(0);
});

test("browser geolocation is used only after a click and can be replaced by a map pin", async ({
  page,
  context,
}) => {
  await blockTiles(page);
  await context.grantPermissions(["geolocation"]);
  await context.setGeolocation({ latitude: 23.733512, longitude: 90.392498, accuracy: 15 });
  await page.goto("/places");
  await page.getByRole("button", { name: "Use my location" }).click();
  await expect(page.getByRole("status").filter({ hasText: "From:" })).toContainText(
    "Your current location (±15 m)",
  );
  await expect(page.getByRole("link", { name: /Synthetic Canteen Alpha/ })).toContainText(
    "~7 min walk",
  );

  // Pick a point on the map instead (switches to map view).
  await page.getByRole("button", { name: "Pick on map" }).click();
  await expect(page).toHaveURL(/view=map/);
  await page.getByRole("button", { name: "Show map" }).click();
  const map = page.getByTestId("place-map");
  await expect(page.getByRole("button", { name: "Tap the map…" })).toBeVisible();
  await expect(page.locator(".leaflet-container")).toBeVisible();
  const box = await map.boundingBox();
  if (!box) throw new Error("map not laid out");
  // Bottom-left corner: inside the padded bounds, away from markers and map controls.
  await page.mouse.click(box.x + 30, box.y + box.height - 30);
  await expect(page.getByRole("status").filter({ hasText: "From:" })).toContainText(
    "Point picked on the map",
  );
});

test("a denied location permission explains the manual alternatives", async ({ page }) => {
  await blockTiles(page);
  await page.goto("/places");
  // No permission granted: Chromium denies automatically in automation.
  await page.getByRole("button", { name: "Use my location" }).click();
  await expect(page.getByRole("alert").filter({ hasText: /\w/ })).toContainText(
    /denied|unavailable|too long/,
  );
  await expect(page.getByLabel("Or choose an area")).toBeEnabled();
});

test("detail page draws a routed path only for a routed result and labels the provider", async ({
  page,
}) => {
  await blockTiles(page);
  await page.goto("/places/dev-synthetic-canteen-alpha");
  await expect(page.getByRole("heading", { name: "Getting there" })).toBeVisible();
  await expect(
    page.getByText(/synthetic development coordinates — not a real location/),
  ).toBeVisible();
  await expect(page.getByRole("button", { name: "Show walking route" })).toBeDisabled();
  await expect(page.getByText(/a local test fixture/)).toBeVisible();

  await page.getByLabel("Or choose an area").selectOption({ label: AREA });
  await page.getByRole("button", { name: "Show map" }).click();
  await page.getByRole("button", { name: "Show walking route" }).click();
  const summary = page.getByTestId("route-summary");
  await expect(summary).toContainText("Walking route:");
  await expect(summary).toContainText("Deterministic test fixture — not a real walking route");
  // Origin marker, destination marker and the route polyline.
  await expect(page.locator("path.leaflet-interactive")).toHaveCount(3);

  const overflow = await page.evaluate(
    () => document.documentElement.scrollWidth - document.documentElement.clientWidth,
  );
  expect(overflow).toBeLessThanOrEqual(0);
});

test("places without coordinates explain that routes are unavailable", async ({ page }) => {
  await page.goto("/places/dev-synthetic-hall-dining-beta");
  await expect(page.getByText(/location has not been surveyed yet/)).toBeVisible();
  await expect(page.getByRole("button", { name: "Show walking route" })).toHaveCount(0);
});

test("location never reaches the URL or browser storage", async ({ page }) => {
  await blockTiles(page);
  await page.goto("/places");
  await page.getByLabel("Or choose an area").selectOption({ label: AREA });
  await expect(page.getByRole("link", { name: new RegExp(escape(ZETA)) })).toContainText(
    "min walk",
  );
  expect(page.url()).not.toMatch(/lat|lon|near/);
  const stored = await page.evaluate(() => [localStorage.length, sessionStorage.length]);
  expect(stored).toEqual([0, 0]);
});

function escape(text: string): string {
  return text.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
}
