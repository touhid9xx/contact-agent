import { expect, test } from "@playwright/test";

test("home page renders hero and theme toggle", async ({ page }) => {
  await page.goto("/");
  await expect(page.getByTestId("hero")).toBeVisible();
  await expect(page.getByTestId("theme-toggle")).toBeVisible();
});

test("theme toggle switches the document theme class", async ({ page }) => {
  await page.goto("/");
  const toggle = page.getByTestId("theme-toggle");
  await expect(toggle).toBeVisible();
  const before = await page.evaluate(() => document.documentElement.className);
  const colorBefore = await page.evaluate(() => {
    const el = document.querySelector('[data-testid="hero"]');
    return el ? getComputedStyle(el).color : "";
  });
  await toggle.click();
  await expect
    .poll(() => page.evaluate(() => document.documentElement.className))
    .not.toBe(before);
  // The landing hero must VISIBLY respond to the theme (not just flip a class).
  await expect
    .poll(() =>
      page.evaluate(() => {
        const el = document.querySelector('[data-testid="hero"]');
        return el ? getComputedStyle(el).color : "";
      }),
    )
    .not.toBe(colorBefore);
});
