import { expect, test, type Page } from "@playwright/test";

const TENANT_ID = "aec48d9e-81b2-5948-9322-8b64f06d5f47";
const CONTRACT_ID = "0d7b9fe2-6d63-4d22-8a62-1d26c660e582";
const EMAIL_FIELD_ID = "aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa";
const ADDRESS_FIELD_ID = "bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb";

const CONTRACT = {
  id: CONTRACT_ID,
  tenant_id: TENANT_ID,
  uploaded_by: "2b7cfb30-1c5b-4254-b5ef-0bd87f61e21f",
  status: "needs_review",
  pdf_sha256: "a".repeat(64),
  pdf_path: "./data/raw/acme-services-2025.pdf",
  start_date: "2025-03-01",
  end_date: "2027-03-01",
  version: 1,
  created_at: "2026-11-02T00:00:00Z",
  updated_at: "2026-11-02T00:00:00Z",
};

const FIELDS = [
  {
    id: EMAIL_FIELD_ID,
    contract_id: CONTRACT_ID,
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
    id: ADDRESS_FIELD_ID,
    contract_id: CONTRACT_ID,
    field_name: "address",
    value: "12 Analytical Engine Way, London",
    confidence: 0.65,
    method: "regex",
    source_span: "12 Analytical Engine Way, London",
    needs_review: true,
    version: 1,
    created_at: "2026-11-02T00:00:00Z",
  },
];

// Mutable mock store: a successful PATCH updates it, so the post-save
// refetch (query invalidation) returns the edited field, not the original.
let storedFields = FIELDS.map((field) => ({ ...field }));

async function seedSession(page: Page): Promise<void> {
  storedFields = FIELDS.map((field) => ({ ...field }));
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
  await page.route(`**/api/v1/contracts/${CONTRACT_ID}`, (route) =>
    route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify(CONTRACT),
    }),
  );
  await page.route("**/api/v1/extraction/fields?*", (route) =>
    route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify(storedFields),
    }),
  );
  await page.route("**/api/v1/extraction/run", (route) =>
    route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify({
        contract_id: CONTRACT_ID,
        fields_extracted: 2,
        needs_review_count: 1,
      }),
    }),
  );
}

test("optimistic edit rolls back on 409, then succeeds on retry", async ({ page }) => {
  await seedSession(page);
  let patchAttempts = 0;
  await page.route(`**/api/v1/extraction/fields/${ADDRESS_FIELD_ID}`, async (route) => {
    patchAttempts += 1;
    if (patchAttempts === 1) {
      await route.fulfill({
        status: 409,
        contentType: "application/json",
        body: JSON.stringify({
          error: {
            code: "CONFLICT",
            message: "field was modified concurrently; reload and retry",
            request_id: "test-409",
          },
        }),
      });
      return;
    }
    const body = route.request().postDataJSON() as { value: string };
    const updated = {
      ...FIELDS[1],
      value: body.value,
      needs_review: false,
      method: "manual",
      version: 2,
    };
    storedFields = storedFields.map((field) =>
      field.id === ADDRESS_FIELD_ID ? updated : field,
    );
    await route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify(updated),
    });
  });

  await page.goto(`/dashboard/contracts/${CONTRACT_ID}`);
  await expect(page.getByTestId("field-card")).toHaveCount(2);
  await expect(page.getByTestId("field-confidence-badge").first()).toBeVisible();

  const addressCard = page.getByTestId("field-card").filter({ hasText: "Analytical" });
  await addressCard.getByRole("button", { name: /edit address/i }).click();
  await addressCard.getByTestId("field-edit-input").fill("1 Corrected Road, London");
  await addressCard.getByTestId("field-save").click();

  // 409 rollback: the card shows the server value again, editor closed.
  await expect(addressCard).toContainText("12 Analytical Engine Way, London");

  await addressCard.getByRole("button", { name: /edit address/i }).click();
  await addressCard.getByTestId("field-edit-input").fill("1 Corrected Road, London");
  await addressCard.getByTestId("field-save").click();
  await expect(addressCard).toContainText("1 Corrected Road, London");
});

test("run extraction button triggers the run endpoint", async ({ page }) => {
  await seedSession(page);
  await page.goto(`/dashboard/contracts/${CONTRACT_ID}`);
  await expect(page.getByTestId("field-card")).toHaveCount(2);
  await page.getByTestId("extraction-run-button").click();
  await expect(page.getByTestId("field-card")).toHaveCount(2);
  await expect(page.getByTestId("extraction-run-button")).toBeEnabled();
});
