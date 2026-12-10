import { expect, test } from "@playwright/test";
import {
  PASSWORD,
  completeProfileViaUi,
  latestVerificationLink,
  registerViaUi,
  signInViaUi,
  uniqueEmail,
} from "./helpers";

test("a DU student is verified by confirming their DU email, with no document", async ({
  page,
  context,
}, info) => {
  const email = uniqueEmail("flow", info.project.name, "cse.du.ac.bd");
  await registerViaUi(page, email);

  // Session cookie is HttpOnly + SameSite; nothing is kept in web storage.
  const cookies = await context.cookies();
  const session = cookies.find((c) => c.name === "mm_session");
  const csrf = cookies.find((c) => c.name === "mm_csrf");
  expect(session?.httpOnly).toBe(true);
  expect(session?.sameSite).toBe("Lax");
  expect(csrf?.httpOnly).toBe(false);
  expect(csrf?.sameSite).toBe("Strict");
  const storage = await page.evaluate(() => [localStorage.length, sessionStorage.length]);
  expect(storage).toEqual([0, 0]);

  await completeProfileViaUi(page);
  await expect(page.getByText("DU email not verified")).toBeVisible();
  await expect(page.getByTestId("student-email-explanation")).toContainText(
    "Confirm it with the link",
  );
  // There is no document, upload or request form anywhere on the page.
  await expect(page.locator('input[type="file"]')).toHaveCount(0);
  await expect(page.getByRole("button", { name: /Request verification/ })).toHaveCount(0);

  const link = await latestVerificationLink(email);
  await page.goto(new URL(link).pathname + new URL(link).search);
  await expect(page).toHaveURL(/\/verify-email$/); // token removed from the address bar
  await page.getByRole("button", { name: "Confirm my email" }).click();
  await expect(page.getByText("Your email address is confirmed.")).toBeVisible();

  await page.goto("/account/verification");
  await expect(page.getByText("Email confirmed").first()).toBeVisible();
  await expect(page.getByText("Verified DU email")).toBeVisible();
});

test("other email addresses work but never get the DU badge", async ({ page }, info) => {
  const email = uniqueEmail("other", info.project.name);
  await registerViaUi(page, email);
  await completeProfileViaUi(page);
  const link = await latestVerificationLink(email);
  await page.goto(new URL(link).pathname + new URL(link).search);
  await page.getByRole("button", { name: "Confirm my email" }).click();
  await expect(page.getByText("Your email address is confirmed.")).toBeVisible();
  await page.goto("/account/verification");
  await expect(page.getByText("Email confirmed").first()).toBeVisible();
  await expect(page.getByText("DU email not verified")).toBeVisible();
  await expect(page.getByTestId("student-email-explanation")).toContainText(
    "not a University of Dhaka address",
  );
});

test("protected pages redirect to sign in and return afterwards", async ({ page }, info) => {
  const email = uniqueEmail("redirect", info.project.name);
  await registerViaUi(page, email);
  await page.getByRole("button", { name: "Sign out" }).click();
  await expect(page).toHaveURL(/\/$/);

  await page.goto("/account/verification");
  await expect(page).toHaveURL(/\/login\?next=%2Faccount%2Fverification$/);
  await page.getByLabel("Email").fill(email);
  await page.getByLabel("Password").fill(PASSWORD);
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page).toHaveURL(/\/account\/verification$/);
});

test("invalid credentials and duplicate registration show clear errors", async ({ page }, info) => {
  const email = uniqueEmail("dup", info.project.name);
  await registerViaUi(page, email);
  await page.getByRole("button", { name: "Sign out" }).click();

  await signInViaUi(page, email, "definitely-wrong-password");
  await expect(page.getByText("Invalid email or password.")).toBeVisible();

  await page.goto("/register");
  await page.getByLabel("Display name").fill("Someone Else");
  await page.getByLabel("Email").fill(email.toUpperCase());
  await page.getByLabel("Password", { exact: true }).fill(PASSWORD);
  await page.getByLabel("Confirm password").fill(PASSWORD);
  await page.getByRole("button", { name: "Create account" }).click();
  await expect(page.getByText(/already exists/).first()).toBeVisible();
});

test("signing out revokes the session server-side", async ({ page, context, browser }, info) => {
  await registerViaUi(page, uniqueEmail("logout", info.project.name));
  const token = (await context.cookies()).find((c) => c.name === "mm_session")?.value;
  expect(token).toBeTruthy();
  await page.getByRole("button", { name: "Sign out" }).click();
  await expect(
    page.getByRole("navigation", { name: "Account" }).getByRole("link", { name: "Sign in" }),
  ).toBeVisible();

  // Replaying the old cookie value in a fresh browser context is rejected.
  const replay = await browser.newContext();
  await replay.addCookies([
    { name: "mm_session", value: token as string, url: info.project.use.baseURL ?? "" },
  ]);
  const response = await replay.request.get("/api/v1/auth/me");
  expect(response.status()).toBe(401);
  await replay.close();
});

test("state-changing API calls without a CSRF token are rejected", async ({ page }, info) => {
  await registerViaUi(page, uniqueEmail("csrf", info.project.name));
  const status = await page.evaluate(async () => {
    const r = await fetch("/api/v1/auth/logout", { method: "POST", credentials: "include" });
    return r.status;
  });
  expect(status).toBe(403);
  await page.goto("/account");
  await expect(page.getByRole("heading", { name: "Account settings" })).toBeVisible();
});
