import { expect, test, type Page } from "@playwright/test";

interface MockDecision {
  id: string;
  contract_id: string;
  chosen_channel: string;
  reasoning: string;
  tool_calls: Record<string, unknown>[];
  outcome: string;
  prompt_version: string;
  llm_model: string;
  temperature: number;
  llm_base_url: string;
  mlflow_run_id: string;
  created_at: string;
}

let store: MockDecision[] = [];

function hoursAgo(hours: number): string {
  return new Date(Date.now() - hours * 3_600_000).toISOString();
}

function seedStore(): void {
  store = [
    {
      id: "11111111-1111-4111-8111-111111111111",
      contract_id: "aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa",
      chosen_channel: "email",
      reasoning: "email preferred for long lead time",
      tool_calls: [{ tool: "llm_chat", prompt_version: "channel-v1", template: "T-60" }],
      outcome: "llm",
      prompt_version: "channel-v1",
      llm_model: "fake",
      temperature: 0,
      llm_base_url: "fake://local",
      mlflow_run_id: "",
      created_at: hoursAgo(2),
    },
    {
      id: "22222222-2222-4222-8222-222222222222",
      contract_id: "bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb",
      chosen_channel: "sms",
      reasoning: "urgent T-14 favors sms",
      tool_calls: [{ tool: "llm_chat", prompt_version: "channel-v2", template: "T-14" }],
      outcome: "llm",
      prompt_version: "channel-v2",
      llm_model: "deepseek-v4.1-flash-free",
      temperature: 0,
      llm_base_url: "https://opencode.ai/inference/openai/v1",
      mlflow_run_id: "",
      created_at: hoursAgo(5),
    },
    {
      id: "33333333-3333-4333-8333-333333333333",
      contract_id: "cccccccc-cccc-4ccc-8ccc-cccccccccccc",
      chosen_channel: "email",
      reasoning: "fallback: llm http 503",
      tool_calls: [{ tool: "llm_chat", prompt_version: "channel-v1", template: "T-30" }],
      outcome: "fallback",
      prompt_version: "channel-v1",
      llm_model: "deepseek-v4.1-flash-free",
      temperature: 0,
      llm_base_url: "https://opencode.ai/inference/openai/v1",
      mlflow_run_id: "",
      created_at: hoursAgo(26),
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
  await page.route("**/api/v1/agent/decide", async (route) => {
    const body = route.request().postDataJSON() as { contract_id?: string; template?: string };
    const decision: MockDecision = {
      id: "44444444-4444-4444-8444-444444444444",
      contract_id: body.contract_id ?? "dddddddd-dddd-4ddd-8ddd-dddddddddddd",
      chosen_channel: "email",
      reasoning: "fake adapter deterministic choice",
      tool_calls: [
        { tool: "llm_chat", prompt_version: "channel-v1", template: body.template ?? "T-14" },
      ],
      outcome: "llm",
      prompt_version: "channel-v1",
      llm_model: "fake",
      temperature: 0,
      llm_base_url: "fake://local",
      mlflow_run_id: "",
      created_at: new Date().toISOString(),
    };
    store.unshift(decision);
    await route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify(decision),
    });
  });
  await page.route("**/api/v1/agent/decisions**", async (route) => {
    const url = new URL(route.request().url());
    const limit = Number(url.searchParams.get("limit") ?? "100");
    await route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify({ items: store.slice(0, limit), limit }),
    });
  });
}

test("summary cards and decisions table render llm/fallback outcomes", async ({ page }) => {
  await seedSession(page);
  await page.goto("/dashboard/agent");

  const summary = page.getByTestId("agent-summary");
  await expect(summary).toBeVisible();
  await expect(summary).toContainText("2 (67%)");

  const table = page.getByTestId("agent-decisions-table");
  await expect(table).toBeVisible();
  const rows = table.locator("tbody tr");
  await expect(rows).toHaveCount(3);
  await expect(rows.nth(0)).toContainText("channel-v1");
  await expect(rows.nth(0)).toContainText("email preferred for long lead time");
  await expect(rows.nth(1)).toContainText("channel-v2");
  await expect(rows.nth(2)).toContainText("Fallback");
  await expect(rows.nth(2)).toContainText("fallback: llm http 503");
});

test("run decision form posts and shows the new decision", async ({ page }) => {
  await seedSession(page);
  await page.goto("/dashboard/agent");

  const table = page.getByTestId("agent-decisions-table");
  await expect(table.locator("tbody tr")).toHaveCount(3);

  await page.getByTestId("agent-decide-contract").fill("dddddddd-dddd-4ddd-8ddd-dddddddddddd");
  await page.getByTestId("agent-decide-template").selectOption("T-30");
  await page.getByTestId("agent-decide-submit").click();

  await expect(page.getByTestId("agent-decide-result")).toHaveText(
    "Channel: email · Outcome: llm · Prompt: channel-v1 · Model: fake",
  );
  await expect(table.locator("tbody tr")).toHaveCount(4);
  await expect(table.locator("tbody tr").nth(0)).toContainText("dddddddd");
});
