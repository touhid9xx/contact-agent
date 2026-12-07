import { expect, test } from "@playwright/test";

const TENANT_ID = "aec48d9e-81b2-5948-9322-8b64f06d5f47";
const UPLOADED_BY = "2b7cfb30-1c5b-4254-b5ef-0bd87f61e21f";

function contract(overrides: Record<string, unknown>): Record<string, unknown> {
  return {
    id: "0d7b9fe2-6d63-4d22-8a62-1d26c660e582",
    tenant_id: TENANT_ID,
    uploaded_by: UPLOADED_BY,
    status: "uploaded",
    pdf_sha256: "a".repeat(64),
    pdf_path: "./data/raw/acme.pdf",
    start_date: "2025-03-01",
    end_date: "2027-03-01",
    version: 1,
    created_at: "2026-11-02T00:00:00Z",
    updated_at: "2026-11-02T00:00:00Z",
    ...overrides,
  };
}

const CONTRACTS = [
  contract({ id: "0d7b9fe2-6d63-4d22-8a62-1d26c660e582", pdf_path: "./data/raw/acme-services-2025.pdf" }),
  contract({
    id: "1e8c0af3-7e74-5e33-9b73-2e37d771f693",
    pdf_path: "./data/raw/globex-warehouse-lease.pdf",
    pdf_sha256: "b".repeat(64),
  }),
  contract({
    id: "2f9d1ba4-8f85-6f44-8c84-3f48e8820704",
    status: "needs_review",
    pdf_path: "./data/raw/initech-master-services.pdf",
    pdf_sha256: "c".repeat(64),
  }),
  contract({
    id: "3a0e2cb5-9086-7055-9d95-4059f993815e",
    status: "needs_review",
    pdf_path: "./data/raw/umbrella-supply-agreement.pdf",
    pdf_sha256: "d".repeat(64),
  }),
  contract({
    id: "4b1f3dc6-0197-8166-8ea6-516a0aa42692",
    status: "scheduled",
    pdf_path: "./data/raw/soylent-distribution.pdf",
    pdf_sha256: "e".repeat(64),
  }),
  contract({
    id: "5c204ed7-12a8-9277-9fb7-627b1bb53703",
    status: "notified",
    pdf_path: "./data/raw/hooli-cloud-credits.pdf",
    pdf_sha256: "f".repeat(64),
  }),
  contract({
    id: "6d315fe8-23b9-0388-8ac8-738c2cc64814",
    status: "responded",
    pdf_path: "./data/raw/stark-procurement.pdf",
    pdf_sha256: "0".repeat(64),
  }),
];

// The /dashboard/* proxy guard reads the cookie; hooks read the zustand store.
test.beforeEach(async ({ page }) => {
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
            email: "ada@example.com",
            role: "viewer",
          },
          accessToken: "mock-access-token",
          refreshToken: "mock-refresh-token",
        },
        version: 0,
      }),
    );
  });
  await page.route("**/api/v1/contracts*", async (route) => {
    const url = new URL(route.request().url());
    if (url.pathname === "/api/v1/contracts") {
      const status = url.searchParams.get("status");
      const limit = Number(url.searchParams.get("limit") ?? "100");
      const offset = Number(url.searchParams.get("offset") ?? "0");
      const filtered = CONTRACTS.filter((c) => !status || c["status"] === status);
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
      return;
    }
    const id = url.pathname.split("/").pop();
    const found = CONTRACTS.find((c) => c["id"] === id) ?? CONTRACTS[0];
    await route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify(found),
    });
  });
  await page.route("**/api/v1/extraction/fields*", (route) =>
    route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify([
        {
          id: "aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa",
          contract_id: CONTRACTS[0]["id"],
          field_name: "email",
          value: "ada@example.com",
          confidence: 0.95,
          method: "regex",
          source_span: "ada@example.com",
          needs_review: false,
          version: 1,
          created_at: "2026-11-02T00:00:00Z",
        },
        {
          id: "bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb",
          contract_id: CONTRACTS[0]["id"],
          field_name: "address",
          value: "12 Analytical Engine Way, London",
          confidence: 0.65,
          method: "regex",
          source_span: "12 Analytical Engine Way, London",
          needs_review: true,
          version: 1,
          created_at: "2026-11-02T00:00:00Z",
        },
      ]),
    }),
  );
});

test("live list renders rows and opens the detail skeleton", async ({ page }) => {
  await page.goto("/dashboard/contracts");
  const table = page.getByTestId("contracts-table");
  await expect(table).toBeVisible();
  await expect(page.getByTestId("contracts-row")).toHaveCount(5);

  await page.getByTestId("contracts-row").first().locator("a").click();
  await expect(page).toHaveURL(/\/dashboard\/contracts\/[0-9a-f-]{36}$/);
  await expect(page.getByTestId("contracts-detail")).toBeVisible();
  await expect(page.getByTestId("field-card")).toHaveCount(2);
});

test("live list status filter hits the api and toggles the empty state", async ({ page }) => {
  await page.goto("/dashboard/contracts");
  await expect(page.getByTestId("contracts-table")).toBeVisible();
  await page.getByTestId("contracts-status-filter").selectOption("escalated");
  await expect(page.getByTestId("contracts-empty")).toBeVisible();
});
