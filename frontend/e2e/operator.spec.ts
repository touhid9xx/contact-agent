import { expect, test, type Page } from "@playwright/test";

const TENANT_ID = "aec48d9e-81b2-5948-9322-8b64f06d5f47";
const UPLOADED_BY = "2b7cfb30-1c5b-4254-b5ef-0bd87f61e21f";
const ID_A = "0d7b9fe2-6d63-4d22-8a62-1d26c660e582";
const ID_B = "1e8c0af3-7e74-5e33-9b73-2e37d771f693";

interface MockContract {
  id: string;
  tenant_id: string;
  uploaded_by: string;
  status: string;
  pdf_sha256: string;
  pdf_path: string;
  start_date: string | null;
  end_date: string | null;
  version: number;
  created_at: string;
  updated_at: string;
}

// Stateful mock store: claim bumps version, approve removes from queue.
let store: MockContract[] = [];

function seedStore(): void {
  store = [
    {
      id: ID_A,
      tenant_id: TENANT_ID,
      uploaded_by: UPLOADED_BY,
      status: "needs_review",
      pdf_sha256: "a".repeat(64),
      pdf_path: "./data/raw/acme-services-2025.pdf",
      start_date: "2025-03-01",
      end_date: "2027-03-01",
      version: 1,
      created_at: "2026-11-02T00:00:00Z",
      updated_at: "2026-11-02T00:00:00Z",
    },
    {
      id: ID_B,
      tenant_id: TENANT_ID,
      uploaded_by: UPLOADED_BY,
      status: "needs_review",
      pdf_sha256: "b".repeat(64),
      pdf_path: "./data/raw/globex-warehouse-lease.pdf",
      start_date: "2025-01-15",
      end_date: "2027-01-15",
      version: 1,
      created_at: "2026-11-20T00:00:00Z",
      updated_at: "2026-11-20T00:00:00Z",
    },
  ];
}

const FIELDS = [
  {
    id: "aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa",
    contract_id: ID_A,
    field_name: "email",
    value: "ada@example.com",
    confidence: 0.95,
    method: "manual",
    source_span: "ada@example.com",
    needs_review: false,
    version: 2,
    created_at: "2026-11-02T00:00:00Z",
  },
  {
    id: "bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb",
    contract_id: ID_A,
    field_name: "address",
    value: "1 Corrected Road, London",
    confidence: 0.65,
    method: "manual",
    source_span: "12 Analytical Engine Way, London",
    needs_review: false,
    version: 2,
    created_at: "2026-11-02T00:00:00Z",
  },
];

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

  // Registration order matters (last registered wins in Playwright):
  // broad detail pattern first, specific action patterns after it.
  await page.route("**/api/v1/operator/contracts/*", async (route) => {
    const url = new URL(route.request().url());
    const id = url.pathname.split("/").pop();
    const found = store.find((c) => c.id === id) ?? store[0];
    await route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify({ contract: found, fields: FIELDS }),
    });
  });
  await page.route("**/api/v1/operator/contracts/*/audit", async (route) => {
    await route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify([
        {
          id: "cccccccc-cccc-4ccc-8ccc-cccccccccccc",
          tenant_id: TENANT_ID,
          actor: "op@example.com",
          action: "contract.claimed",
          entity: "contract",
          entity_id: ID_A,
          before: { status: "needs_review", version: 1 },
          after: { status: "needs_review", version: 2 },
          request_id: "test-claim-1",
          timestamp: "2026-12-07T00:00:00Z",
        },
      ]),
    });
  });
  await page.route("**/api/v1/operator/contracts/*/approve", async (route) => {
    const url = new URL(route.request().url());
    const parts = url.pathname.split("/");
    const id = parts[parts.length - 2];
    const found = store.find((c) => c.id === id);
    if (found) {
      found.status = "scheduled";
      found.version += 1;
    }
    await route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify(found ?? store[0]),
    });
  });
  await page.route("**/api/v1/operator/queue**", async (route) => {
    const queued = store.filter((c) => c.status === "needs_review");
    await route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify({ items: queued, total: queued.length, limit: 100, offset: 0 }),
    });
  });
  await page.route("**/api/v1/operator/queue/claim", async (route) => {
    const body = route.request().postDataJSON() as { contract_id: string; version: number };
    const found = store.find((c) => c.id === body.contract_id);
    if (!found || found.version !== body.version) {
      await route.fulfill({
        status: 409,
        contentType: "application/json",
        body: JSON.stringify({
          error: { code: "CONFLICT", message: "stale version", request_id: "test-claim" },
        }),
      });
      return;
    }
    found.version += 1;
    await route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify(found),
    });
  });
}

test("keyboard navigation, claim drawer, and approve flow", async ({ page }) => {
  await seedSession(page);
  await page.goto("/dashboard/review");

  const queue = page.getByTestId("operator-queue");
  await expect(queue).toBeVisible();
  await expect(page.getByTestId("operator-row")).toHaveCount(2);

  // j moves selection to the second row; k moves back to the first.
  await page.keyboard.press("j");
  await expect(page.getByTestId("operator-row").nth(1)).toHaveAttribute("data-selected", "true");
  await page.keyboard.press("k");
  await expect(page.getByTestId("operator-row").nth(0)).toHaveAttribute("data-selected", "true");

  // Enter opens the drawer (claim happens behind the scenes).
  await page.keyboard.press("Enter");
  const drawer = page.getByTestId("operator-detail-drawer");
  await expect(drawer).toBeVisible();
  await expect(page.getByTestId("operator-audit")).toContainText("contract.claimed");

  // Enter again approves from the drawer; queue refetches without the row.
  await page.keyboard.press("Enter");
  await expect(page.getByTestId("operator-row")).toHaveCount(1);
});
