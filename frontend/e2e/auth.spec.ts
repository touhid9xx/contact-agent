import { expect, test, type Page } from "@playwright/test";

const TENANT_ID = "11111111-1111-1111-1111-111111111111";
const USER = {
  id: "99999999-9999-9999-9999-999999999999",
  tenant_id: TENANT_ID,
  email: "ada@example.com",
  role: "viewer",
  is_active: true,
  created_at: "2026-12-07T00:00:00.000Z",
};

async function mockLoginBackend(page: Page): Promise<void> {
  await page.route("**/api/v1/auth/login", (route) =>
    route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify({
        access_token: "mock-access-token",
        refresh_token: "mock-refresh-token",
        token_type: "bearer",
        expires_in: 900,
      }),
    }),
  );
  await page.route("**/api/v1/auth/me", (route) =>
    route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify(USER),
    }),
  );
}

test("login flow redirects to the dashboard", async ({ page }) => {
  await mockLoginBackend(page);
  await page.goto("/login");
  await page.getByTestId("login-tenant").fill(TENANT_ID);
  await page.getByTestId("login-email").fill("ada@example.com");
  await page.getByTestId("login-password").fill("Str0ng!Passw0rd");
  await page.getByTestId("login-submit").click();
  await expect(page).toHaveURL(/\/dashboard$/);
  await expect(page.getByTestId("dashboard-shell")).toBeVisible();
  await expect(page.getByTestId("mode-toggle")).toBeVisible();
});

test("dashboard redirects to login when unauthenticated", async ({ page }) => {
  await page.goto("/dashboard");
  await expect(page).toHaveURL(/\/login/);
  await expect(page.getByTestId("login-form")).toBeVisible();
});

test("register flow redirects to login", async ({ page }) => {
  await page.route("**/api/v1/auth/register", (route) =>
    route.fulfill({
      status: 201,
      contentType: "application/json",
      body: JSON.stringify(USER),
    }),
  );
  await page.goto("/register");
  await page.getByTestId("register-tenant").fill(TENANT_ID);
  await page.getByTestId("register-email").fill("ada@example.com");
  await page.getByTestId("register-password").fill("Str0ng!Passw0rd");
  await page.getByTestId("register-submit").click();
  await expect(page).toHaveURL(/\/login$/);
});
