import { expect, test, type Page } from "@playwright/test";
import { registerViaUi, signInViaUi, uniqueEmail } from "./helpers";

/**
 * Discovery uses the synthetic fixtures seeded into the test database by `make e2e`
 * ([DEV] Synthetic … places). Admin tests create uniquely named records.
 */

const ALPHA = "[DEV] Synthetic Canteen Alpha";
const GAMMA = "[DEV] Synthetic Restaurant Gamma";
const ZETA = "[DEV] Synthetic Street Food Zeta";

async function signInAsAdmin(page: Page) {
  const password = process.env.E2E_SEED_PASSWORD;
  test.skip(!password, "Run via `make e2e` (needs the synthetic seed admin)");
  await signInViaUi(page, "dev-admin@mealmind.test", password);
  await expect(page).toHaveURL(/\/(account|profile\/setup)$/);
}

test("students browse, filter by budget, search dishes and read menus without signing in", async ({
  page,
}) => {
  await page.goto("/places");
  await expect(page.getByRole("heading", { name: "Find food near campus" })).toBeVisible();
  await expect(page.getByRole("link", { name: new RegExp(escape(ALPHA)) })).toBeVisible();
  // Drafts and permanently closed places are not listed.
  await expect(page.getByText("[DEV] Synthetic Draft Kitchen Theta")).toHaveCount(0);
  await expect(page.getByText("[DEV] Synthetic Closed Eatery Eta")).toHaveCount(0);

  // On phones the filters are collapsed behind a toggle (results stay above the fold).
  const toggle = page.getByRole("button", { name: /^Filters/ });
  if (await toggle.isVisible()) {
    await expect(page.getByRole("button", { name: "≤ Tk 80" })).toBeHidden();
    await toggle.click();
  }
  await page.getByRole("button", { name: "≤ Tk 80" }).click();
  await expect(page).toHaveURL(/budget=80/);
  await expect(page.getByRole("link", { name: new RegExp(escape(GAMMA)) })).toHaveCount(0);
  const alpha = page.getByRole("link", { name: new RegExp(escape(ALPHA)) });
  await expect(alpha).toContainText("3 items within budget");
  await expect(alpha).toContainText("1 with unknown price");

  await page.getByLabel("Search places or dishes").fill("fuchka");
  await page.getByRole("button", { name: "Search", exact: true }).click();
  await expect(page).toHaveURL(/q=fuchka/);
  await expect(page.getByRole("link", { name: new RegExp(escape(ZETA)) })).toBeVisible();
  await expect(page.getByRole("link", { name: new RegExp(escape(ALPHA)) })).toHaveCount(0);

  await page.getByRole("link", { name: new RegExp(escape(ZETA)) }).click();
  await expect(page.getByRole("heading", { level: 1, name: ZETA })).toBeVisible();
  await expect(page.getByText("DEV data", { exact: true })).toBeVisible();
  await expect(page.getByRole("heading", { name: "Menu and prices" })).toBeVisible();
  const jhalmuri = page.getByRole("listitem").filter({ hasText: "Jhalmuri" });
  await expect(jhalmuri).toContainText("Price unknown");
  await expect(jhalmuri).toContainText("Not available now");
  await expect(page.getByRole("listitem").filter({ hasText: "Fuchka" })).toContainText("Tk 50");
  await expect(page.getByText("No field observations recorded yet.")).toBeVisible();

  const overflow = await page.evaluate(
    () => document.documentElement.scrollWidth - document.documentElement.clientWidth,
  );
  expect(overflow).toBeLessThanOrEqual(0);
});

test("unpublished places are not reachable and empty results explain the budget rule", async ({
  page,
}) => {
  await page.goto("/places/dev-synthetic-draft-kitchen-theta");
  await expect(page.getByText("Place not found")).toBeVisible();
  await page.goto("/places?budget=3");
  await expect(page.getByText("No places match")).toBeVisible();
  await expect(page.getByText(/only items with a confirmed price can match/)).toBeVisible();
});

test("admin creates a draft, adds priced menu, publishes, updates price and archives", async ({
  page,
}, info) => {
  await signInAsAdmin(page);
  const name = `E2E Canteen ${info.project.name} ${Date.now().toString(36)}`;

  await page.goto("/admin/places/new");
  await page.getByLabel("Name").fill(name);
  await page.getByLabel("Type").selectOption("canteen");
  await page.getByLabel("Campus area").selectOption("nilkhet");
  await page.getByLabel("Information source").selectOption("field_survey");
  await page.getByLabel("Latitude").fill("23.7330");
  await page.getByLabel("Longitude").fill("90.3870");
  await page.getByLabel("How the location was measured").selectOption("gps_phone");
  await page.getByLabel("GPS accuracy (m)").fill("8");
  await page.getByRole("button", { name: "Create draft" }).click();
  await expect(page.getByRole("heading", { level: 1, name })).toBeVisible();
  await expect(page.getByText("Draft", { exact: true })).toBeVisible();

  const addForm = page.getByRole("form", { name: "Add menu item" });
  await addForm.getByLabel("Item name").fill("E2E Khichuri");
  await addForm.getByLabel("Price (Tk, empty = unknown)").fill("55");
  await addForm.getByRole("button", { name: "Add item" }).click();
  const row = page
    .getByRole("list", { name: "Menu items" })
    .getByRole("listitem")
    .filter({ hasText: "E2E Khichuri" });
  await expect(row).toContainText("Tk 55");

  await page.getByRole("button", { name: "Publish place" }).click();
  await expect(page.getByText("Published", { exact: true })).toBeVisible();

  await row.getByRole("button", { name: "Record price" }).click();
  await row.getByLabel("Price (Tk)").fill("60");
  await row.getByRole("button", { name: "Save price" }).click();
  await expect(row).toContainText("Tk 60");
  await expect(row).toContainText("2 price records");

  const adminUrl = page.url();
  await page.getByRole("link", { name: "View public page" }).click();
  // The admin page shares the <h1> and menu text, so wait for the public URL first.
  await expect(page).toHaveURL(/^https?:\/\/[^/]+\/places\/[a-z0-9-]+$/);
  await expect(page.getByRole("heading", { name: "Menu and prices" })).toBeVisible();
  await expect(page.getByRole("heading", { level: 1, name })).toBeVisible();
  await expect(page.getByRole("listitem").filter({ hasText: "E2E Khichuri" })).toContainText(
    "Tk 60",
  );
  const publicUrl = page.url();

  await page.goto(adminUrl);
  await page.getByRole("button", { name: "Archive place" }).click();
  await expect(page.getByText("Archived", { exact: true })).toBeVisible();
  await page.goto(publicUrl);
  await expect(page.getByText("Place not found")).toBeVisible();
});

test("admin import preview reports row errors and blocks the import", async ({ page }, info) => {
  await signInAsAdmin(page);
  await page.goto("/admin/imports");
  await page.getByLabel("Dataset type (import in this order)").selectOption("food_places");
  const ref = `E2E-${info.project.name}-${Date.now().toString(36)}`;
  const header =
    "place_ref,name,category,area,address,latitude,longitude,coordinate_method,coordinate_accuracy_m,opening_hours,contact_phone,operational_status,description,data_source,source_note,collected_at,collector_code,verified,publish";
  const csv = `${header}\n${ref},E2E Import ${ref},pizzeria,tsc,,,,,,,,active,,field_survey,,2026-11-20,C01,no,no\n`;
  await page.getByLabel("CSV file (UTF-8, max 1 MB / 5,000 rows)").setInputFiles({
    name: "e2e_places.csv",
    mimeType: "text/csv",
    buffer: Buffer.from(csv),
  });
  await page.getByRole("button", { name: "Preview" }).click();
  await expect(page.getByText("Unknown category 'pizzeria'.")).toBeVisible();
  await expect(page.getByRole("button", { name: "Import" })).toBeDisabled();

  const fixed = csv.replace("pizzeria", "canteen");
  await page.getByLabel("CSV file (UTF-8, max 1 MB / 5,000 rows)").setInputFiles({
    name: "e2e_places_fixed.csv",
    mimeType: "text/csv",
    buffer: Buffer.from(fixed),
  });
  await page.getByRole("button", { name: "Preview" }).click();
  await expect(page.getByText("1 new", { exact: true })).toBeVisible();
  await page.getByRole("button", { name: "Import" }).click();
  await expect(
    page.getByRole("heading", { name: /Imported: e2e_places_fixed\.csv/ }),
  ).toBeVisible();
  await expect(page.getByRole("list").filter({ hasText: "e2e_places_fixed.csv" })).toBeVisible();
});

test("students cannot open catalogue administration", async ({ page }, info) => {
  await registerViaUi(page, uniqueEmail("noadmin", info.project.name));
  await page.goto("/admin/places");
  await expect(page.getByText(/do not have permission/)).toBeVisible();
  const status = await page.evaluate(async () => (await fetch("/api/v1/admin/places")).status);
  expect(status).toBe(403);
});

function escape(text: string): string {
  return text.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
}
