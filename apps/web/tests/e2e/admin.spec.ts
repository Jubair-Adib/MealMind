import { expect, test } from "@playwright/test";
import { completeProfileViaUi, registerViaUi, signInViaUi, uniqueEmail } from "./helpers";

test("admin approves a DU verification request; students cannot access review", async ({
  browser,
}, info) => {
  const seedPassword = process.env.E2E_SEED_PASSWORD;
  test.skip(!seedPassword, "Run via `make e2e` (needs the synthetic seed admin)");

  const studentContext = await browser.newContext();
  const student = await studentContext.newPage();
  const email = uniqueEmail("approve", info.project.name);
  await registerViaUi(student, email, `Approve ${info.project.name}`);
  await completeProfileViaUi(student);
  await student.getByLabel("Evidence you will present").selectOption("student_id_card");
  await student
    .getByLabel("How and when can an administrator check it?")
    .fill("Will present my DU ID card in person at TSC.");
  await student.getByRole("button", { name: "Request verification" }).click();
  await expect(student.getByText("DU verification pending")).toBeVisible();

  // Students are forbidden from the review page.
  await student.goto("/admin/verifications");
  await expect(student.getByText(/do not have permission/)).toBeVisible();

  const adminContext = await browser.newContext();
  const admin = await adminContext.newPage();
  await signInViaUi(admin, "dev-admin@mealmind.test", seedPassword);
  await expect(admin).toHaveURL(/\/(account|profile\/setup)$/);
  await admin.goto("/admin/verifications");
  const card = admin.locator('[data-slot="card"]', { hasText: email });
  await expect(card).toBeVisible();
  await card.getByLabel("Decision note (required)").fill("DU ID card checked in person (E2E)");
  await card.getByRole("button", { name: "Approve" }).click();
  await expect(card).toHaveCount(0);

  await student.goto("/account/verification");
  await expect(student.getByText("Verified DU student")).toBeVisible();
  await studentContext.close();
  await adminContext.close();
});
