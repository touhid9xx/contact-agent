import { expect, test, type Page } from "@playwright/test";

const CONTRACT_ID = "aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa";
const NO_CONSENT_ID = "cccccccc-cccc-4ccc-8ccc-cccccccccccc";

interface MockVoiceCall {
  id: string;
  contract_id: string;
  call_id: string;
  amd_result: string;
  tts_used: boolean;
  duration_seconds: number;
  recording_path: string;
  dnc_checked: boolean;
  consent_checked: boolean;
  created_at: string;
}

let store: MockVoiceCall[] = [];

function hoursAgo(hours: number): string {
  return new Date(Date.now() - hours * 3_600_000).toISOString();
}

function seedStore(): void {
  store = [
    {
      id: "11111111-1111-4111-8111-111111111111",
      contract_id: CONTRACT_ID,
      call_id: "mock-111111111111",
      amd_result: "HUMAN",
      tts_used: true,
      duration_seconds: 42,
      recording_path: "",
      dnc_checked: true,
      consent_checked: true,
      created_at: hoursAgo(2),
    },
    {
      id: "22222222-2222-4222-8222-222222222222",
      contract_id: CONTRACT_ID,
      call_id: "mock-222222222222",
      amd_result: "VOICEMAIL",
      tts_used: false,
      duration_seconds: 5,
      recording_path: "",
      dnc_checked: true,
      consent_checked: true,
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
  await page.route("**/api/v1/voice/call", async (route) => {
    const body = route.request().postDataJSON() as { contract_id?: string };
    if (body.contract_id === NO_CONSENT_ID) {
      await route.fulfill({
        status: 403,
        contentType: "application/json",
        body: JSON.stringify({
          error: {
            code: "COMPLIANCE_ERROR",
            message: "voice consent missing or revoked",
            request_id: "mock-req",
          },
        }),
      });
      return;
    }
    const call: MockVoiceCall = {
      id: "44444444-4444-4444-8444-444444444444",
      contract_id: body.contract_id ?? CONTRACT_ID,
      call_id: "mock-abc123abc123",
      amd_result: "HUMAN",
      tts_used: true,
      duration_seconds: 42,
      recording_path: "",
      dnc_checked: true,
      consent_checked: true,
      created_at: new Date().toISOString(),
    };
    store.unshift(call);
    await route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify(call),
    });
  });
  await page.route("**/api/v1/voice/calls**", async (route) => {
    const url = new URL(route.request().url());
    const contractId = url.searchParams.get("contract_id") ?? "";
    await route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify({
        items: store.filter((call) => call.contract_id === contractId),
      }),
    });
  });
}

test("load calls by contract with labelled controls and table semantics", async ({ page }) => {
  await seedSession(page);
  await page.goto("/dashboard/voice");

  await page.getByLabel("Contract ID").fill(CONTRACT_ID);
  await page.getByTestId("voice-load").click();

  const table = page.getByTestId("voice-calls-table");
  await expect(table).toBeVisible();
  const rows = table.locator("tbody tr");
  await expect(rows).toHaveCount(2);
  await expect(rows.nth(0)).toContainText("HUMAN");
  await expect(rows.nth(1)).toContainText("VOICEMAIL");

  // a11y: every column header is a scoped columnheader, caption present.
  await expect(table.getByRole("columnheader")).toHaveCount(7);
  await expect(table.locator("caption")).toContainText("Voice call history");
});

test("place call announces result and refreshes; no-consent surfaces an alert", async ({ page }) => {
  await seedSession(page);
  await page.goto("/dashboard/voice");

  await page.getByTestId("voice-contract-id").fill(CONTRACT_ID);
  await page.getByTestId("voice-place").click();

  await expect(page.getByTestId("voice-result")).toContainText("mock-abc123abc123");
  const table = page.getByTestId("voice-calls-table");
  await expect(table.locator("tbody tr")).toHaveCount(3);

  await page.getByTestId("voice-contract-id").fill(NO_CONSENT_ID);
  await page.getByTestId("voice-place").click();
  await expect(page.getByTestId("voice-error")).toContainText("voice consent missing or revoked");
});
