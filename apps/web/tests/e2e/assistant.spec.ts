import { expect, test } from "@playwright/test";

test("the food assistant reads Banglish questions and answers from the database", async ({
  page,
}) => {
  await page.goto("/assistant");
  await expect(page.getByRole("heading", { name: "Ask MealMind" })).toBeVisible();

  // Dish question: filters are shown back and the item comes from the seeded menu.
  await page
    .getByLabel("Your question", { exact: true })
    .fill("TSC er kache 60 takar moddhe fuchka");
  await page.getByRole("button", { name: "Ask", exact: true }).click();
  const chips = page.getByRole("list", { name: "Filters from your question" });
  await expect(chips.getByText("Tk 60 or less")).toBeVisible();
  await expect(chips.getByText("Fuchka")).toBeVisible();
  await expect(page.getByText("Filters read by MealMind's built-in rules")).toBeVisible();
  const dishes = page.getByRole("list", { name: "Where to find it" });
  const fuchka = dishes.getByRole("listitem").filter({ hasText: "Fuchka" });
  await expect(
    fuchka.getByRole("link", { name: "[DEV] Synthetic Street Food Zeta" }),
  ).toBeVisible();
  await expect(fuchka.getByLabel("Tk 50")).toBeVisible();

  // An example question goes through the recommendation engine.
  await page
    .getByRole("button", { name: "TSC er ashepashe ৮০ takar moddhe bhalo khabar dekhao" })
    .click();
  await expect(chips.getByText("Tk 80 or less")).toBeVisible();
  await expect(page.getByText(/Distances from TSC/)).toBeVisible();
  await expect(page.getByRole("list", { name: "Ranked places" })).toBeVisible();

  // Nothing is invented: an unknown dish budget gives an honest empty answer.
  await page.getByLabel("Your question", { exact: true }).fill("10 takar moddhe biryani");
  await page.getByRole("button", { name: "Ask", exact: true }).click();
  await expect(page.getByText("Nothing in MealMind matches yet")).toBeVisible();
});
