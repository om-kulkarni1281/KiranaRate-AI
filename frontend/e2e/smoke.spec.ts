import { expect, test } from "@playwright/test";

const OWNER_EMAIL = process.env.E2E_OWNER_EMAIL || "";
const OWNER_PASSWORD = process.env.E2E_OWNER_PASSWORD || "";
const ADMIN_EMAIL = process.env.E2E_ADMIN_EMAIL || "";
const ADMIN_PASSWORD = process.env.E2E_ADMIN_PASSWORD || "";

test.describe("KiranaIQ V2 Smoke Suite", () => {
  test("health endpoint and login screen load cleanly", async ({ page, request }) => {
    const readyRes = await request.get("/ready");
    expect(readyRes.status()).toBe(200);

    await page.goto("/login");
    await expect(page.getByRole("heading", { name: /sign in/i })).toBeVisible();
    await expect(page.getByRole("button", { name: /sign in/i })).toBeVisible();
  });

  test("store owner core navigation flow (Overview -> Invoices -> Ledger -> Settings)", async ({
    page,
  }) => {
    test.skip(!OWNER_EMAIL || !OWNER_PASSWORD, "Set E2E_OWNER_EMAIL and E2E_OWNER_PASSWORD to run authenticated owner E2E.");

    await page.goto("/login");
    await page.getByLabel(/email|username/i).fill(OWNER_EMAIL);
    await page.getByLabel(/password/i).fill(OWNER_PASSWORD);
    await page.getByRole("button", { name: /sign in/i }).click();

    await expect(page).toHaveURL(/\/$/);
    await expect(page.getByRole("heading").first()).toBeVisible();

    await page.getByRole("link", { name: /invoices/i }).click();
    await expect(page).toHaveURL(/\/invoices/);
    await expect(page.getByRole("button", { name: /upload/i })).toBeVisible();

    await page.getByRole("link", { name: /ledger|purchases/i }).click();
    await expect(page).toHaveURL(/\/purchases/);

    await page.getByRole("link", { name: /settings/i }).click();
    await expect(page).toHaveURL(/\/settings/);
  });

  test("super admin console smoke check", async ({ page }) => {
    test.skip(!ADMIN_EMAIL || !ADMIN_PASSWORD, "Set E2E_ADMIN_EMAIL and E2E_ADMIN_PASSWORD to run Super Admin E2E.");

    await page.goto("/login");
    await page.getByLabel(/email|username/i).fill(ADMIN_EMAIL);
    await page.getByLabel(/password/i).fill(ADMIN_PASSWORD);
    await page.getByRole("button", { name: /sign in/i }).click();

    await page.goto("/super-admin");
    await expect(page).toHaveURL(/\/super-admin/);
    await expect(page.getByRole("link", { name: /shops/i })).toBeVisible();
  });
});
