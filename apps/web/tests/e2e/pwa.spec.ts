import { expect, test, type Page } from "@playwright/test";

/** Installable PWA and responsive layout checks (production build served by `make e2e`). */

test("manifest, icons and theme are valid for Android installation", async ({ page, request }) => {
  const res = await request.get("/manifest.webmanifest");
  expect(res.ok()).toBeTruthy();
  const manifest = (await res.json()) as {
    display: string;
    start_url: string;
    background_color: string;
    theme_color: string;
    icons: { src: string; sizes: string; type: string; purpose?: string }[];
  };
  expect(manifest.display).toBe("standalone");
  expect(manifest.start_url).toBe("/?source=pwa");
  for (const icon of manifest.icons.filter((i) => i.type === "image/png")) {
    const r = await request.get(icon.src);
    expect(r.ok(), icon.src).toBeTruthy();
    expect(r.headers()["content-type"]).toContain("image/png");
  }
  expect(manifest.icons.some((i) => i.purpose === "maskable")).toBe(true);
  await page.goto("/");
  await expect(page.locator('meta[name="theme-color"]').first()).toHaveAttribute("content", /#/);
  await expect(page.locator('link[rel="manifest"]')).toHaveAttribute("href", /manifest/);
  const viewport = await page.locator('meta[name="viewport"]').getAttribute("content");
  expect(viewport).toContain("viewport-fit=cover");
});

test("service worker controls the app and shows the offline page without caching data", async ({
  page,
  context,
}) => {
  await page.goto("/");
  await page.evaluate(async () => {
    await navigator.serviceWorker.ready;
  });
  await page.reload(); // now controlled by the service worker
  await expect
    .poll(() => page.evaluate(() => Boolean(navigator.serviceWorker.controller)))
    .toBe(true);
  // Live data is fetched while online…
  expect(await page.evaluate(async () => (await fetch("/api/v1/health/live")).ok)).toBe(true);

  await context.setOffline(true);
  // …and never served from a cache once offline.
  const apiOffline = await page.evaluate(async () => {
    try {
      await fetch("/api/v1/health/live", { cache: "no-store" });
      return "served";
    } catch {
      return "failed";
    }
  });
  expect(apiOffline).toBe("failed");
  await page.goto("/places").catch(() => undefined);
  await expect(page.getByRole("heading", { name: "You are offline" })).toBeVisible();
  await page.waitForLoadState("domcontentloaded");
  await expect(page.getByRole("main")).toContainText("We never show saved copies");
  const cached = await page.evaluate(async () => {
    const names = await caches.keys();
    const urls: string[] = [];
    for (const n of names) {
      for (const req of await (await caches.open(n)).keys()) urls.push(new URL(req.url).pathname);
    }
    return urls;
  });
  expect(cached).toContain("/offline.html");
  expect(cached.filter((u) => u.startsWith("/api/"))).toEqual([]);
  expect(cached.filter((u) => /^\/(places|account|admin|recommendations)/.test(u))).toEqual([]);
  await context.setOffline(false);
});

test("skip link moves keyboard users to the main content", async ({ page }) => {
  await page.goto("/");
  await page.keyboard.press("Tab");
  const skip = page.getByRole("link", { name: "Skip to content" });
  await expect(skip).toBeFocused();
  await skip.press("Enter");
  await expect(page.locator("#main")).toBeFocused();
});

const WIDTHS = [360, 390, 412, 768, 1280, 1440];

async function overflow(page: Page) {
  return page.evaluate(
    () => document.documentElement.scrollWidth - document.documentElement.clientWidth,
  );
}

test("main pages have no horizontal overflow from 360 px to 1440 px", async ({ page }, info) => {
  test.skip(info.project.name !== "chromium-desktop", "Viewport sweep runs once");
  test.setTimeout(240_000); // 6 widths x 8 pages
  await page.route(/tile\.openstreetmap\.org/, (r) => r.abort());
  await page.goto("/places");
  const firstPlace = await page
    .getByRole("link")
    .filter({ hasText: /Synthetic Canteen Alpha/ })
    .first()
    .getAttribute("href");
  const paths = [
    "/",
    "/places",
    "/recommendations",
    firstPlace ?? "/places",
    "/crowd",
    "/assistant",
    "/about/credits",
    "/about/survey",
  ];
  for (const width of WIDTHS) {
    await page.setViewportSize({ width, height: 900 });
    for (const path of paths) {
      await page.goto(path);
      await page.waitForLoadState("networkidle").catch(() => undefined);
      expect(await overflow(page), `${path} at ${width}px`).toBeLessThanOrEqual(0);
    }
  }
});
