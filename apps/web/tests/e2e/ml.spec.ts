import { expect, test } from "@playwright/test";
import { registerViaUi, signInViaUi, uniqueEmail } from "./helpers";

/**
 * Learned ranking (Phase 7). `make e2e` runs `make ml-train-e2e`: it trains and evaluates the
 * synthetic ranker for the TEST database, then always turns learned ranking off. With the
 * survey-derived weights (ADR 0022) the gate result on synthetic data is within noise and flips
 * with small data changes, so E2E pins one state: For You must say plainly that no model is
 * active and use the formula. The ML-ranked card UI is covered by tests/unit/ml-ranking.test.tsx.
 */

async function noHorizontalOverflow(page: import("@playwright/test").Page) {
  const overflow = await page.evaluate(
    () => document.documentElement.scrollWidth - document.documentElement.clientWidth,
  );
  expect(overflow).toBeLessThanOrEqual(0);
}

test("without an active model For You says so and ranks with the weighted formula", async ({
  page,
}) => {
  await page.route(/tile\.openstreetmap\.org/, (r) => r.abort());
  await page.goto("/recommendations");
  const status = page.getByTestId("ranker-status");
  const fallback = page.getByTestId("ranker-fallback");
  await expect(fallback.getByText("Personalised model unavailable")).toBeVisible();
  await expect(fallback.getByText(/No personalised model is active yet|turned off/)).toBeVisible();
  await expect(status.getByText("Ranked by a learned model")).toHaveCount(0);

  const list = page.getByRole("list", { name: "Ranked recommendations" });
  const first = list.getByTestId("recommendation").first();
  await expect(first).toBeVisible();
  await expect(list.getByText("ML-ranked")).toHaveCount(0);
  await first.getByRole("button", { name: "Why this place?" }).click();
  await expect(first.getByRole("table", { name: "Score by factor" })).toBeVisible();

  // Choosing the formula explicitly removes the fallback notice.
  await page.getByRole("radio", { name: "Weighted formula" }).click();
  await expect(page).toHaveURL(/ranker=weighted/);
  await expect(fallback).toHaveCount(0);

  // Rule-based modes keep their documented formula.
  await page.getByRole("radio", { name: "Hygiene-focused" }).click();
  await expect(page.getByText(/uses its documented weighted formula/)).toBeVisible();
  await noHorizontalOverflow(page);
});

test("signed-in students give visit-intention feedback on weighted recommendations", async ({
  page,
}, info) => {
  await registerViaUi(page, uniqueEmail("mlfb", info.project.name));
  await page.goto("/recommendations");
  const consent = page.getByRole("checkbox", { name: /Save my recommendations and feedback/ });
  await consent.click();
  await expect(consent).toBeChecked();
  const first = page.getByTestId("recommendation").first();
  await expect(first.getByText("ML-ranked")).toHaveCount(0);
  await first.getByRole("button", { name: "I'll go here" }).click();
  await expect(first.getByText("Thanks for the feedback.")).toBeVisible();
});

test("admins see the synthetic-data research dashboard; students cannot", async ({
  browser,
}, info) => {
  const seedPassword = process.env.E2E_SEED_PASSWORD;
  test.skip(!seedPassword, "Run via `make e2e` (needs the synthetic seed admin)");

  const studentContext = await browser.newContext();
  const student = await studentContext.newPage();
  await registerViaUi(student, uniqueEmail("mlstudent", info.project.name));
  await student.goto("/admin/ml");
  await expect(student.getByText(/do not have permission/)).toBeVisible();
  await studentContext.close();

  const context = await browser.newContext();
  const admin = await context.newPage();
  await signInViaUi(admin, "dev-admin@mealmind.test", seedPassword);
  await expect(admin).toHaveURL(/\/(account|profile\/setup)$/);
  await admin.goto("/admin");
  await admin.getByRole("link", { name: /Learned ranking/ }).click();
  await expect(admin).toHaveURL(/\/admin\/ml$/);
  await expect(admin.getByTestId("synthetic-experiment-banner")).toBeVisible();
  await expect(admin.getByRole("heading", { name: /Model versions/ })).toBeVisible();
  // No version passed the promotion gate, so none carries the "Active" badge.
  await expect(admin.getByText("Active", { exact: true })).toHaveCount(0);
  await expect(admin.getByText(/fold user-grouped cross-validation/)).toBeVisible();
  await expect(admin.getByRole("heading", { name: "Feature-group importance" })).toBeVisible();
  await admin.getByRole("tab", { name: "Warm start" }).click();
  await expect(admin.getByRole("list", { name: "Warm start results" })).toBeVisible();
  await expect(admin.getByTestId("serving-fallback")).toBeVisible();
  // Roll back and Turn off need a reason. They are not clicked here: the activation log is
  // shared by every test and persists in the test database, so a rollback could re-activate
  // an earlier version mid-run. Rollback itself is covered by tests/integration/test_ml_api.py.
  const rollBack = admin.getByRole("button", { name: /Roll back/ });
  await expect(rollBack).toBeDisabled();
  await admin.getByLabel(/Reason/).fill("E2E rollback check");
  await expect(rollBack).toBeEnabled();
  await expect(admin.getByRole("button", { name: /Turn off/ })).toBeDisabled();
  await context.close();
});
