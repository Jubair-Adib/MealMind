import { readdirSync, readFileSync } from "node:fs";
import { join } from "node:path";
import { expect, type Page } from "@playwright/test";

export const PASSWORD = "e2e-password-long-enough";

export function uniqueEmail(prefix: string, projectName: string, domain = "example.com"): string {
  const id = `${Date.now().toString(36)}${Math.random().toString(36).slice(2, 7)}`;
  return `${prefix}-${projectName}-${id}@${domain}`;
}

export async function registerViaUi(page: Page, email: string, name = "E2E Student") {
  await page.goto("/register");
  await page.getByLabel("Display name").fill(name);
  await page.getByLabel("Email").fill(email);
  await page.getByLabel("Password", { exact: true }).fill(PASSWORD);
  await page.getByLabel("Confirm password").fill(PASSWORD);
  await page.getByRole("button", { name: "Create account" }).click();
  await expect(page).toHaveURL(/\/profile\/setup$/);
}

export async function completeProfileViaUi(page: Page) {
  await expect(page.getByLabel("Department or institute")).toBeVisible();
  await page.getByLabel("Department or institute").selectOption({ index: 1 });
  await page.getByLabel("Residency").selectOption("resident");
  await page.getByLabel("Residential hall").selectOption({ index: 1 });
  await page.getByLabel("Admission session").fill("2023-24");
  await page.getByRole("button", { name: "Save profile" }).click();
  await expect(page).toHaveURL(/\/account\/verification$/);
}

export async function signInViaUi(page: Page, email: string, password = PASSWORD) {
  await page.goto("/login");
  await page.getByLabel("Email").fill(email);
  await page.getByLabel("Password").fill(password);
  await page.getByRole("button", { name: "Sign in" }).click();
}

/** Read the newest dev-outbox message for a recipient (development/test email backend). */
export async function latestVerificationLink(to: string): Promise<string> {
  const dir = process.env.E2E_MAIL_DIR;
  if (!dir) throw new Error("E2E_MAIL_DIR is not set (run via `make e2e`)");
  let link: string | undefined;
  await expect
    .poll(() => {
      const messages = readdirSync(dir)
        .filter((f) => f.endsWith(".json"))
        .sort()
        .map((f) => JSON.parse(readFileSync(join(dir, f), "utf8")) as { to: string; body: string })
        .filter((m) => m.to === to.toLowerCase());
      link = messages.at(-1)?.body.match(/https?:\/\/\S+verify-email\?token=\S+/)?.[0];
      return link;
    })
    .toBeTruthy();
  return link as string;
}
