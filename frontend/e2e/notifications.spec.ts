import { expect, test, type Page } from "@playwright/test";

const TENANT_ID = "aec48d9e-81b2-5948-9322-8b64f06d5f47";
const UPLOADED_BY = "2b7cfb30-1c5b-4254-b5ef-0bd87f61e21f";
const CONTRACT_ID = "0d7b9fe2-6d63-4d22-8a62-1d26c660e582";

interface MockNotification {
  id: string;
  contract_id: string;
  template: string;
  channel: string;
  scheduled_date: string;
  status: string;
  sent_at: string | null;
  version: number;
}

let store: MockNotification[] = [];

function seedStore(): void {
  const today = new Date().toISOString().slice(0, 10);
  store = [
    {
      id: "aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa",
      contract_id: CONTRACT_ID,
      template: "T-30",
      channel: "email",
      scheduled_date: today,
      status: "sent",
      sent_at: `${today}T09:00:00Z`,
      version: 2,
    },
    {
      id: "bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb",
      contract_id: CONTRACT_ID,
      template: "T-14",
      channel: "sms",
      scheduled_date: today,
      status: "failed",
      sent_at: null,
      version: 3,
    },
    {
      id: "cccccccc-cccc-4ccc-8ccc-cccccccccccc",
      contract_id: CONTRACT_ID,
      template: "T-60",
      channel: "email",
      scheduled_date: today,
      status: "scheduled",
      sent_at: null,
      version: 1,
    },
  ];
}

async function seedSession(page: Page): Promise<void> {
  seedStore();
  await page.context().addCookies([
    { name: "access_token", value: "mock-access-token", domain: "localhost", path: "/" },
  ]);
  await page.addInitScript(() => {
    localStorage.setItem(
      "contract-agent-auth",
      JSON.stringify({
        state: {
          user: {
            id: "2b7cfb30-1c5b-4254-b5ef-0bd87f61e21f",
            email: "op@example.com",
            role: "operator",
          },
          accessToken: "mock-access-token",
          refreshToken: "mock-refresh-token",
        },
        version: 0,
      }),
    );
  });
  // "**" (not "*") so sub-paths like /stats/daily and /{id}/send match too:
  // a single "*" does not cross "/" in Playwright globs.
  await page.route("**/api/v1/notifications**", async (route) => {
    const url = new URL(route.request().url());
    const method = route.request().method();
    if (url.pathname === "/api/v1/notifications/stats/daily") {
      const today = new Date();
      const day = (offset: number): string => {
        const d = new Date(today);
        d.setDate(d.getDate() - offset);
        return d.toISOString().slice(0, 10);
      };
      await route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify([
          { date: day(2), sent: 2, failed: 0, skipped: 0 },
          { date: day(1), sent: 1, failed: 1, skipped: 0 },
          { date: day(0), sent: 3, failed: 1, skipped: 1 },
        ]),
      });
      return;
    }
    const sendMatch = url.pathname.match(/^\/api\/v1\/notifications\/([^/]+)\/send$/);
    if (method === "POST" && sendMatch) {
      const found = store.find((n) => n.id === sendMatch[1]);
      if (found) {
        found.status = "sent";
        found.sent_at = new Date().toISOString();
        found.version += 1;
      }
      await route.fulfill({
        status: 202,
        contentType: "application/json",
        body: JSON.stringify(found ?? store[0]),
      });
      return;
    }
    const status = url.searchParams.get("status");
    const limit = Number(url.searchParams.get("limit") ?? "100");
    const offset = Number(url.searchParams.get("offset") ?? "0");
    const filtered = store.filter((n) => !status || n.status === status);
    await route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify({
        items: filtered.slice(offset, offset + limit),
        total: filtered.length,
        limit,
        offset,
      }),
    });
  });
}

test("history table, status filter, chart, and resend with confirmation", async ({ page }) => {
  await seedSession(page);
  await page.goto("/dashboard/notifications");

  await expect(page.getByTestId("notifications-trend-chart")).toBeVisible();
  const table = page.getByTestId("notifications-table");
  await expect(table).toBeVisible();
  await expect(table.locator("tbody tr")).toHaveCount(3);

  await page.getByTestId("notifications-filter-status").selectOption("failed");
  await expect(table.locator("tbody tr")).toHaveCount(1);

  await page.getByTestId("notification-resend").click();
  await page.getByTestId("notification-resend-confirm").click();
  await expect(table.locator("tbody tr")).toHaveCount(0);
});
