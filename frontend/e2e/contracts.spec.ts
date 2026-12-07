import { expect, test } from "@playwright/test";

// The /dashboard/* guard (src/proxy.ts) reads the access_token cookie:
// seed it so these specs exercise the contracts UI, not the redirect.
test.beforeEach(async ({ page }) => {
  await page.context().addCookies([
    { name: "access_token", value: "mock-access-token", domain: "localhost", path: "/" },
  ]);
});

test("contracts list renders rows and filters by status", async ({ page }) => {
  await page.goto("/dashboard/contracts");
  const table = page.getByTestId("contracts-table");
  await expect(table).toBeVisible();
  await expect(table.locator("tbody tr")).toHaveCount(5);

  await page.getByTestId("contracts-status-filter").selectOption("escalated");
  await expect(page.getByTestId("contracts-empty")).toBeVisible();

  await page.getByTestId("contracts-status-filter").selectOption("all");
  await expect(page.getByTestId("contracts-table")).toBeVisible();
  await expect(page.getByTestId("contracts-table").locator("tbody tr")).toHaveCount(5);
});

test("upload flow accepts a pdf and confirms receipt", async ({ page }) => {
  await page.goto("/dashboard/contracts/new");
  await expect(page.getByTestId("contracts-upload-dropzone")).toBeVisible();
  await page
    .locator('[data-testid="contracts-upload-dropzone"] input[type="file"]')
    .setInputFiles({
      name: "sample-contract.pdf",
      mimeType: "application/pdf",
      buffer: Buffer.from("%PDF-1.4 mock-contract"),
    });
  const submit = page.getByTestId("contracts-upload-submit");
  await expect(submit).toBeEnabled();
  await submit.click();
  await expect(page.getByTestId("contracts-upload-success")).toBeVisible();
});
