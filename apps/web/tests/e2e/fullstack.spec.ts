import { expect, test } from "@playwright/test";

/** `make e2e` starts the FastAPI service (test database) and PostgreSQL/PostGIS. */

test("browser reaches FastAPI through the Next.js /api/v1 rewrite", async ({ page, request }) => {
  const response = await request.get("/api/v1/health");
  expect(response.status()).toBe(200);
  expect(await response.json()).toMatchObject({
    status: "ok",
    checks: { database: "ok", postgis: "ok" },
  });

  await page.goto("/");
  await expect(page.getByText(/API ok/)).toBeVisible();
  await expect(page.getByText(/Database: ok · PostGIS: ok/)).toBeVisible();
});
