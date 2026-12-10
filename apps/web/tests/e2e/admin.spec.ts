import { expect, test } from "@playwright/test";
import { completeProfileViaUi, registerViaUi, signInViaUi, uniqueEmail } from "./helpers";

test("there is no document verification queue for anyone", async ({ browser }, info) => {
  const seedPassword = process.env.E2E_SEED_PASSWORD;
  test.skip(!seedPassword, "Run via `make e2e` (needs the synthetic seed admin)");

  const studentContext = await browser.newContext();
  const student = await studentContext.newPage();
  await registerViaUi(student, uniqueEmail("noqueue", info.project.name), "No Queue");
  await completeProfileViaUi(student);
  const gone = await student.goto("/admin/verifications");
  expect(gone?.status()).toBe(404);

  const adminContext = await browser.newContext();
  const admin = await adminContext.newPage();
  await signInViaUi(admin, "dev-admin@mealmind.test", seedPassword);
  await expect(admin).toHaveURL(/\/admin$/);
  await expect(admin.getByRole("link", { name: /DU verification/ })).toHaveCount(0);
  await expect(admin.getByText(/verification requests pending/)).toHaveCount(0);
  expect((await admin.goto("/admin/verifications"))?.status()).toBe(404);
  await studentContext.close();
  await adminContext.close();
});
