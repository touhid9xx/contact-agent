import { expect, test, type Page } from "@playwright/test";

const OPERATOR_ID = "2b7cfb30-1c5b-4254-b5ef-0bd87f61e21f";

interface MockEscalation {
  id: string;
  contract_id: string;
  triggered_at: string;
  resolved_at: string | null;
  resolved_by: string | null;
  status: string;
  reason: string;
}

let store: MockEscalation[] = [];
let scanned = false;

function hoursAgo(hours: number): string {
  return new Date(Date.now() - hours * 3_600_000).toISOString();
}

function seedStore(): void {
  scanned = false;
  const resolvedTriggered = hoursAgo(50);
  store = [
    {
      id: "11111111-1111-4111-8111-111111111111",
      contract_id: "aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa",
      triggered_at: hoursAgo(30),
      resolved_at: null,
      resolved_by: null,
      status: "open",
      reason: "no customer response within 14 days of T-14 notification via email",
    },
    {
      id: "22222222-2222-4222-8222-222222222222",
      contract_id: "bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb",
      triggered_at: hoursAgo(3),
      resolved_at: null,
      resolved_by: null,
      status: "open",
      reason: "no customer response within 14 days of T-30 notification via sms",
    },
    {
      id: "33333333-3333-4333-8333-333333333333",
      contract_id: "cccccccc-cccc-4ccc-8ccc-cccccccccccc",
      triggered_at: resolvedTriggered,
      resolved_at: new Date(Date.parse(resolvedTriggered) + 2 * 3_600_000).toISOString(),
      resolved_by: OPERATOR_ID,
      status: "resolved",
      reason: "no customer response within 14 days of T-60 notification via email",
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
  // "**" (not "*") so sub-paths like /scan and /{id}/resolve match too.
  await page.route("**/api/v1/escalations**", async (route) => {
    const url = new URL(route.request().url());
    const method = route.request().method();

    if (url.pathname === "/api/v1/escalations/scan" && method === "POST") {
      if (!scanned) {
        scanned = true;
        store.push({
          id: "44444444-4444-4444-8444-444444444444",
          contract_id: "dddddddd-dddd-4ddd-8ddd-dddddddddddd",
          triggered_at: new Date().toISOString(),
          resolved_at: null,
          resolved_by: null,
          status: "open",
          reason: "no customer response within 14 days of T-14 notification via email",
        });
      }
      await route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify({ scanned: 3, created: 1, already_open: 1 }),
      });
      return;
    }

    const resolveMatch = url.pathname.match(/^\/api\/v1\/escalations\/([^/]+)\/resolve$/);
    if (method === "PATCH" && resolveMatch) {
      const found = store.find((e) => e.id === resolveMatch[1]);
      if (found) {
        found.status = "resolved";
        found.resolved_at = new Date(Date.parse(found.triggered_at) + 5 * 3_600_000).toISOString();
        found.resolved_by = OPERATOR_ID;
      }
      await route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify(found ?? store[0]),
      });
      return;
    }

    const status = url.searchParams.get("status");
    const limit = Number(url.searchParams.get("limit") ?? "100");
    const offset = Number(url.searchParams.get("offset") ?? "0");
    const filtered = store.filter((e) => !status || e.status === status);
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

test("list, SLA badges, status filter, and resolve with confirmation", async ({ page }) => {
  await seedSession(page);
  await page.goto("/dashboard/escalations");

  await expect(page.getByTestId("escalations-sla-summary")).toBeVisible();
  const table = page.getByTestId("escalations-table");
  await expect(table).toBeVisible();
  const rows = table.locator("tbody tr");
  await expect(rows).toHaveCount(3);

  // SLA indicator: 30h open is breached (>24h), 3h open is within, resolved shows time-to-resolve.
  await expect(rows.nth(0).getByTestId("escalation-sla-badge")).toHaveText("SLA breached · 1d 6h open");
  await expect(rows.nth(1).getByTestId("escalation-sla-badge")).toHaveText("Within SLA · 3h open");
  await expect(rows.nth(2).getByTestId("escalation-sla-badge")).toHaveText("Resolved in 2h");

  await page.getByTestId("escalations-filter-status").selectOption("open");
  await expect(rows).toHaveCount(2);

  await page.getByTestId("escalations-filter-status").selectOption("all");
  await expect(rows).toHaveCount(3);

  await rows.nth(0).getByTestId("escalation-resolve").click();
  await page.getByTestId("escalation-resolve-confirm").click();
  await expect(rows.nth(0).getByTestId("escalation-sla-badge")).toHaveText("Resolved in 5h");
});

test("manual scan creates an escalation and shows the scan summary", async ({ page }) => {
  await seedSession(page);
  await page.goto("/dashboard/escalations");

  const table = page.getByTestId("escalations-table");
  await expect(table.locator("tbody tr")).toHaveCount(3);

  await page.getByTestId("escalations-scan").click();
  await expect(page.getByTestId("escalations-scan-result")).toHaveText(
    "Scanned 3 · created 1 · already open 1",
  );
  await expect(table.locator("tbody tr")).toHaveCount(4);
});
