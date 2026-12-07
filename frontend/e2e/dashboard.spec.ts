import { expect, test, type Page } from "@playwright/test";

const KPIS = {
  contracts_by_status: {
    uploaded: 1,
    extracting: 0,
    needs_review: 2,
    scheduled: 3,
    notified: 1,
    responded: 1,
    escalated: 0,
    expired: 0,
    deleted: 0,
  },
  notifications_by_status: { scheduled: 1, sent: 5, failed: 2, skipped: 1 },
  notifications_by_channel: { email: 6, sms: 3, voice: 0 },
  escalations_by_status: { open: 2, resolved: 1 },
  agent_decisions_total: 6,
  agent_decisions_llm: 4,
  agent_decisions_fallback: 2,
  voice_calls_by_amd: { HUMAN: 2, VOICEMAIL: 1, IVR: 0 },
  fields_needs_review: 4,
};

async function seedSession(page: Page): Promise<void> {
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
  await page.route("**/api/v1/dashboard/kpis", async (route) => {
    await route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify(KPIS),
    });
  });
}

test("kpi cards show totals, review backlog, escalations, and llm rate", async ({ page }) => {
  await seedSession(page);
  await page.goto("/dashboard");

  await expect(page.getByTestId("dashboard-kpis")).toBeVisible();
  await expect(page.getByTestId("dashboard-kpi-total")).toContainText("8");
  await expect(page.getByTestId("dashboard-kpi-review")).toContainText("4");
  await expect(page.getByTestId("dashboard-kpi-escalations")).toContainText("2");
  await expect(page.getByTestId("dashboard-kpi-agent")).toContainText("4 (67%)");
});

test("contracts and notifications charts render with breakdown", async ({ page }) => {
  await seedSession(page);
  await page.goto("/dashboard");

  await expect(page.getByTestId("dashboard-contracts-chart")).toBeVisible();
  await expect(page.getByTestId("dashboard-notifications-chart")).toBeVisible();
  await expect(page.getByTestId("dashboard-notifications-chart")).toContainText(
    "Notifications by channel",
  );

  const breakdown = page.getByTestId("dashboard-breakdown");
  await expect(breakdown).toContainText("Sent notifications: 5");
  await expect(breakdown).toContainText("Failed: 2");
  await expect(breakdown).toContainText("Agent fallback");
  await expect(breakdown).toContainText("HUMAN: 2");
});
