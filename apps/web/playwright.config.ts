import { defineConfig, devices } from "@playwright/test";

/**
 * Self-contained E2E run (use `make e2e`): Playwright starts
 *  1. the FastAPI API on E2E_API_PORT against the TEST database (never the dev database), and
 *  2. `next start` on WEB_PORT from the `.next-e2e` build that proxies /api/v1 to that API.
 */
const port = Number(process.env.WEB_PORT ?? 3100);
const apiPort = Number(process.env.E2E_API_PORT ?? 8100);
const baseURL = `http://127.0.0.1:${port}`;

const apiEnv: Record<string, string> = {
  ...(process.env as Record<string, string>),
  DATABASE_URL: process.env.E2E_DATABASE_URL ?? "",
  ENVIRONMENT: "test",
  CORS_ORIGINS: baseURL,
  PUBLIC_WEB_URL: baseURL,
  DEV_MAIL_OUTBOX_DIR: process.env.E2E_MAIL_DIR ?? "",
  EMAIL_BACKEND: "dev_outbox",
  // Many accounts are registered from 127.0.0.1 in parallel; limits are tested in pytest.
  REGISTRATIONS_PER_IP: "10000",
  LOGIN_ATTEMPTS_PER_IP: "10000",
  LOGIN_ATTEMPTS_PER_ACCOUNT: "1000",
  // Deterministic local routing (allowed only with ENVIRONMENT=test): never calls the network.
  ROUTING_PROVIDER: "test_fixture",
  ROUTING_API_KEY: "",
};

export default defineConfig({
  testDir: "./tests/e2e",
  outputDir: "../../.tmp/playwright/results",
  fullyParallel: true,
  forbidOnly: !!process.env.CI,
  retries: process.env.CI ? 1 : 0,
  reporter: [["list"], ["html", { outputFolder: "../../.tmp/playwright/report", open: "never" }]],
  // The first parallel wave starts several browsers plus cold API/Next servers on one machine;
  // measured API latency is ~60 ms (200 ms at 6 concurrent), but cold starts can exceed 5 s.
  expect: { timeout: 10_000 },
  use: { baseURL, trace: "retain-on-failure" },
  projects: [
    { name: "chromium-desktop", use: { ...devices["Desktop Chrome"] } },
    { name: "chromium-mobile", use: { ...devices["Pixel 7"] } },
  ],
  webServer: [
    {
      // The Next.js /api proxy reuses idle keep-alive sockets for about 5 s, the same as
      // uvicorn's default idle timeout; a socket closed by uvicorn just as Node reuses it gives
      // `ECONNRESET` and a 500 (seen intermittently on /budget-plan/options). Keep the server's
      // idle timeout well above the proxy's.
      command: `uv run uvicorn mealmind_api.main:app --host 127.0.0.1 --port ${apiPort} --timeout-keep-alive 65`,
      cwd: "../../services/api",
      url: `http://127.0.0.1:${apiPort}/api/v1/health`,
      env: apiEnv,
      reuseExistingServer: false,
      timeout: 120_000,
    },
    {
      command: `pnpm exec next start --hostname 127.0.0.1 --port ${port}`,
      url: baseURL,
      env: { ...(process.env as Record<string, string>), NEXT_DIST_DIR: ".next-e2e" },
      reuseExistingServer: false,
      timeout: 120_000,
    },
  ],
});
