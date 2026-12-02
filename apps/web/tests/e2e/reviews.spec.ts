import { expect, test, type Page } from "@playwright/test";
import { latestVerificationLink, registerViaUi, signInViaUi, uniqueEmail } from "./helpers";

/**
 * Review workflow on the seeded dev fixtures ([DEV] Synthetic … places) with freshly registered,
 * email-confirmed students. Real (non-synthetic) accounts may review synthetic fixture places;
 * synthetic accounts can never review real places (pytest covers that rule).
 */

const PLACE = "/places/dev-synthetic-restaurant-gamma";

async function confirmedStudent(page: Page, prefix: string, project: string): Promise<string> {
  const email = uniqueEmail(prefix, project);
  await registerViaUi(page, email);
  const link = await latestVerificationLink(email);
  await page.goto(new URL(link).pathname + new URL(link).search);
  await page.getByRole("button", { name: "Confirm my email" }).click();
  await expect(page.getByText("Your email address is confirmed.")).toBeVisible();
  return email;
}

async function rate(page: Page, label: RegExp, stars: number) {
  await page
    .getByRole("radiogroup", { name: label })
    .getByRole("radio", { name: new RegExp(`^${stars} star`) })
    .click();
}

test("anonymous visitors see ratings and are invited to sign in", async ({ page }) => {
  await page.goto(PLACE);
  await expect(page.getByRole("heading", { name: "Student reviews" })).toBeVisible();
  await expect(page.getByText(/not an official food-safety inspection/)).toBeVisible();
  await expect(page.getByText(/to rate .*It takes about 30 seconds/)).toBeVisible();
  await expect(page.getByRole("button", { name: "Write a review" })).toHaveCount(0);
});

test("a student writes, edits and withdraws a review in about 30 seconds", async ({
  page,
}, info) => {
  await confirmedStudent(page, "reviewer", info.project.name);
  await page.goto(PLACE);
  await page.getByRole("button", { name: "Write a review" }).click();
  const form = page.getByRole("form", { name: "Your review" });
  // Required ratings are validated before anything is sent.
  await form.getByRole("button", { name: "Publish review" }).click();
  await expect(form.getByText("Choose an overall rating.")).toBeVisible();

  await rate(page, /^Overall/, 4);
  await rate(page, /^Food quality/, 5);
  await rate(page, /^Hygiene/, 3);
  await form.getByLabel("Comment (optional)").fill(`Kacchi was great (${info.project.name}).`);
  await form.getByRole("button", { name: "Publish review" }).click();
  await expect(page.getByText("Thanks! Your review is published.")).toBeVisible();
  const mine = page.getByRole("article", { name: /^Review by/ }).filter({ hasText: "Your review" });
  await expect(mine).toContainText(`Kacchi was great (${info.project.name}).`);
  await expect(mine).toContainText("4/5");
  await expect(page.getByTestId("overall-mean")).not.toHaveText("—");

  await page.getByRole("button", { name: "Edit your review" }).click();
  await rate(page, /^Overall/, 2);
  await page.getByRole("button", { name: "Update review" }).click();
  await expect(page.getByText("Your review was updated.")).toBeVisible();
  await expect(
    page.getByRole("article", { name: /^Review by/ }).filter({ hasText: "Your review" }),
  ).toContainText("2/5");

  await page.goto("/account/reviews");
  await expect(page.getByRole("heading", { name: "My reviews" })).toBeVisible();
  await expect(page.getByText("[DEV] Synthetic Restaurant Gamma")).toBeVisible();
  await expect(page.getByText("Published", { exact: true })).toBeVisible();

  await page.goto(PLACE);
  await page.getByRole("button", { name: "Edit your review" }).click();
  await page.getByRole("button", { name: "Withdraw review" }).click();
  await expect(page.getByText(/Your review was withdrawn/)).toBeVisible();
  await expect(
    page.getByRole("article", { name: /^Review by/ }).filter({ hasText: "Your review" }),
  ).toHaveCount(0);

  const overflow = await page.evaluate(
    () => document.documentElement.scrollWidth - document.documentElement.clientWidth,
  );
  expect(overflow).toBeLessThanOrEqual(0);
});

test("reports reach the moderation queue and hiding removes the review", async ({
  browser,
}, info) => {
  const password = process.env.E2E_SEED_PASSWORD;
  test.skip(!password, "Run via `make e2e` (needs the synthetic seed moderator)");
  const comment = `Moderate me ${info.project.name} ${Date.now().toString(36)}`;

  const author = await browser.newPage();
  await confirmedStudent(author, "author", info.project.name);
  await author.goto("/places/dev-synthetic-cafe-delta");
  await author.getByRole("button", { name: "Write a review" }).click();
  await rate(author, /^Overall/, 1);
  await rate(author, /^Food quality/, 1);
  await author.getByLabel("Comment (optional)").fill(comment);
  await author.getByRole("button", { name: "Publish review" }).click();
  await expect(author.getByText("Thanks! Your review is published.")).toBeVisible();

  const reporter = await browser.newPage();
  await confirmedStudent(reporter, "reporter", info.project.name);
  await reporter.goto("/places/dev-synthetic-cafe-delta");
  const target = reporter.getByRole("article", { name: /^Review by/ }).filter({ hasText: comment });
  await target.getByRole("button", { name: "Report" }).click();
  await target.getByRole("radio", { name: "Offensive or abusive" }).check();
  await target.getByRole("button", { name: "Send report" }).click();
  await expect(target.getByText("Thanks — moderators will look at this review.")).toBeVisible();

  const moderator = await browser.newPage();
  await signInViaUi(moderator, "dev-moderator@mealmind.test", password);
  await expect(moderator).toHaveURL(/\/(account|profile\/setup)$/);
  await moderator.goto("/admin/moderation");
  const card = moderator.getByRole("listitem").filter({ hasText: comment });
  await expect(card).toContainText("Offensive or abusive");
  await card.getByRole("button", { name: "Hide review" }).click();
  await expect(card.getByRole("alert")).toContainText("Write a short reason");
  await card.getByLabel("Reason for your decision").fill("Abusive language (E2E).");
  await card.getByRole("button", { name: "Hide review" }).click();
  await expect(moderator.getByRole("listitem").filter({ hasText: comment })).toHaveCount(0);

  await author.goto("/places/dev-synthetic-cafe-delta");
  await expect(author.getByText(comment)).toHaveCount(0);
  await author.goto("/account/reviews");
  const item = author.getByRole("listitem").filter({ hasText: "Hidden by a moderator" });
  await expect(item).toContainText("Abusive language (E2E).");

  // Restore from the hidden tab.
  await moderator.getByRole("tab", { name: "Hidden reviews" }).click();
  const hidden = moderator.getByRole("listitem").filter({ hasText: comment });
  await hidden.getByLabel("Reason for your decision").fill("Reconsidered (E2E).");
  await hidden.getByRole("button", { name: "Restore review" }).click();
  await expect(moderator.getByRole("listitem").filter({ hasText: comment })).toHaveCount(0);
  await author.goto("/places/dev-synthetic-cafe-delta");
  await expect(author.getByText(comment)).toBeVisible();
});

test("students cannot open the moderation queue", async ({ page }, info) => {
  await registerViaUi(page, uniqueEmail("nomod", info.project.name));
  await page.goto("/admin/moderation");
  await expect(page.getByText(/do not have permission/)).toBeVisible();
});

test("mobile bottom navigation reaches the main sections", async ({ page }, info) => {
  test.skip(info.project.name !== "chromium-mobile", "Bottom navigation is phone-only");
  await page.goto("/");
  const nav = page.getByRole("navigation", { name: "Quick navigation" });
  await expect(nav).toBeVisible();
  await nav.getByRole("link", { name: "Explore" }).click();
  await expect(page).toHaveURL(/\/places$/);
  await expect(nav.getByRole("link", { name: "Explore" })).toHaveAttribute("aria-current", "page");
  await nav.getByRole("link", { name: "Sign in" }).click();
  await expect(page).toHaveURL(/\/login/);
});
