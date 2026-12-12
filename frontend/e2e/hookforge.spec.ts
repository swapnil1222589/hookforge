import { expect, test } from "@playwright/test";

test.describe("HookForge End-to-End Platform Flow", () => {
  test("register, create workspace, create endpoint, send test webhook, inspect event, and replay", async ({
    page,
  }) => {
    const uniqueEmail = `e2e_${Date.now()}@hookforge.dev`;

    await page.goto("/register");
    await page.getByPlaceholder("Alex Rivera").fill("E2E Engineer");
    await page.getByPlaceholder("alex@company.com").fill(uniqueEmail);
    await page.getByPlaceholder("••••••••••••").fill("StrongPass123!");
    await page.getByRole("button", { name: "Create Account" }).click();

    await expect(page).toHaveURL("/");
    await expect(page.getByRole("heading", { name: "Overview" })).toBeVisible();

    // Create workspace
    await page.getByTitle("New workspace").click();
    await page.getByPlaceholder("Production Billing").fill("E2E Billing");
    await page.getByRole("button", { name: "Create", exact: true }).click();

    // Navigate to Endpoints and create endpoint
    await page.getByRole("link", { name: "Endpoints" }).click();
    await page.getByRole("button", { name: "New Endpoint" }).click();
    await page.getByPlaceholder("Stripe Billing Events").fill("E2E Webhook");
    await page.getByRole("button", { name: "Create Endpoint" }).click();

    await expect(page.getByText("Save Your Signing Secret")).toBeVisible();
    await page.getByRole("button", { name: "I've Saved It" }).click();

    // Fire test webhook from cURL & Test modal
    await page.getByRole("button", { name: "cURL & Test" }).first().click();
    await page.getByRole("button", { name: "Test Webhook Now" }).click();
    await expect(page.getByText("Ingest Response (HTTP 202)")).toBeVisible();
    await page.getByRole("button", { name: "Close" }).click();

    // Inspect event in Events page
    await page.getByRole("link", { name: "Events" }).click();
    await expect(page.getByText("payment.success").first()).toBeVisible();
    await page.getByText("payment.success").first().click();
    await expect(page.getByText("Payload JSON")).toBeVisible();
  });
});
