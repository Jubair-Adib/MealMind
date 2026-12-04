import { expect, test } from "@playwright/test";
import { registerViaUi, signInViaUi, uniqueEmail } from "./helpers";

/**
 * Learned ranking (Phase 7). `make e2e` runs `make ml-train-test`, which activates the
 * synthetic-trained ranker for the TEST database; these tests never change the activation.
 */

async function noHorizontalOverflow(page: import("@playwright/test").Page) {
  const overflow = await page.evaluate(
    () => document.documentElement.scrollWidth - document.documentElement.clientWidth,
  );
  expect(overflow).toBeLessThanOrEqual(0);
}

test("For You is ML-ranked with measured reasons and a formula switch", async ({ page }) => {
  await page.route(/tile\.openstreetmap\.org/, (r) => r.abort());
  await page.goto("/recommendations");
  const status = page.getByTestId("ranker-status");
  await expect(status.getByText("Ranked by a learned model")).toBeVisible();
  await expect(status.getByText(/synthetic demonstration data only/)).toBeVisible();
  await expect(status.getByText(/cold start/)).toBeVisible();

  const list = page.getByRole("list", { name: "Ranked recommendations" });
  const first = list.getByTestId("recommendation").first();
  await expect(first.getByText("ML-ranked")).toBeVisible();
  await expect(first.getByText("Why it matches you")).toBeVisible();
  await expect(first.getByLabel(/^Match \d+ out of 100$/)).toBeVisible();
  await expect(first.getByText(/by the weighted formula/)).toBeVisible();
  await first.getByRole("button", { name: "Why this place?" }).click();
  await expect(
    first.getByRole("region", { name: "What moved this place in the personalised ranking" }),
  ).toBeVisible();
  await expect(first.getByRole("table", { name: "Score by factor" })).toBeVisible();

  // Students can always switch to the transparent formula.
  await page.getByRole("radio", { name: "Weighted formula" }).click();
  await expect(page).toHaveURL(/ranker=weighted/);
  await expect(list.getByText("ML-ranked")).toHaveCount(0);
  await expect(page.getByTestId("ranker-fallback")).toHaveCount(0);
  await page.getByRole("radio", { name: "Personalised (ML)" }).click();
  await expect(list.getByText("ML-ranked").first()).toBeVisible();

  // Rule-based modes keep their documented formula.
  await page.getByRole("radio", { name: "Hygiene-focused" }).click();
  await expect(page.getByText(/uses its documented weighted formula/)).toBeVisible();
  await expect(list.getByText("ML-ranked")).toHaveCount(0);
  await noHorizontalOverflow(page);
});

test("signed-in students give visit-intention feedback on ML recommendations", async ({
  page,
}, info) => {
  await registerViaUi(page, uniqueEmail("mlfb", info.project.name));
  await page.goto("/recommendations");
  const consent = page.getByRole("checkbox", { name: /Save my recommendations and feedback/ });
  await consent.click();
  await expect(consent).toBeChecked();
  const first = page.getByTestId("recommendation").first();
  await expect(first.getByText("ML-ranked")).toBeVisible();
  await first.getByRole("button", { name: "I'll go here" }).click();
  await expect(first.getByText("Thanks for the feedback.")).toBeVisible();
  // The next request uses that history (personalised, not cold start).
  await page.reload();
  await expect(page.getByTestId("ranker-status").getByText(/earlier session/)).toBeVisible();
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
  await expect(admin.getByText("Active").first()).toBeVisible();
  await expect(admin.getByText(/fold user-grouped cross-validation/)).toBeVisible();
  await expect(admin.getByRole("heading", { name: "Feature-group importance" })).toBeVisible();
  await admin.getByRole("tab", { name: "Warm start" }).click();
  await expect(admin.getByRole("list", { name: "Warm start results" })).toBeVisible();
  // Roll back needs a reason; with only one version there is nothing to roll back to.
  await admin.getByLabel(/Reason/).fill("E2E rollback check");
  await admin.getByRole("button", { name: /Roll back/ }).click();
  await expect(admin.getByText(/no earlier model version/)).toBeVisible();
  await context.close();
});
