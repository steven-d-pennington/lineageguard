import { expect, test } from "@playwright/test";

async function analyze(page: import("@playwright/test").Page, sql: string) {
  await page.goto("/");
  await page.getByLabel("Migration SQL").fill(sql);
  await page.getByRole("button", { name: "Analyze change" }).click();
}

test("fixture ambiguity requires a user to select the intended DataHub asset", async ({ page }) => {
  await analyze(page, "ALTER TABLE orders RENAME COLUMN customer_id TO buyer_id;");

  await expect(page.getByRole("group", { name: "Confirm DataHub asset" })).toBeVisible();
  await expect(page.getByText("Select the asset before LineageGuard can assess its evidence.")).toBeVisible();
  await expect(page.getByRole("button", { name: "Confirm asset and analyze" })).toBeDisabled();
});

test("fixture unsupported SQL states the supported next action", async ({ page }) => {
  await analyze(page, "CREATE TABLE commerce.new_orders (id bigint);");

  await expect(page.locator(".analysis-error")).toHaveText("Supported SQL operations: add, rename, drop, and change-type.");
});

test("fixture zero lineage stays uncertain rather than claiming a safe result", async ({ page }) => {
  await analyze(page, "ALTER TABLE northstar.archive.orders RENAME COLUMN order_id TO legacy_order_id;");

  await expect(page.getByText("Zero descendants are still uncertain evidence, not a safe result.")).toBeVisible();
  await expect(page.getByRole("heading", { name: /low risk/i })).not.toBeVisible();
});

test("fixture partial publication remains explicitly simulated and names the failed tool", async ({ page }) => {
  await page.route("**/api/assessments/*/publish", async (route) => {
    await route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify({
        status: "partial",
        simulation: true,
        results: [
          { tool: "save_document", success: true, skipped: false, response: {}, error: null },
          { tool: "add_structured_properties", success: false, skipped: false, response: null, error: "fixture test failure" },
        ],
      }),
    });
  });
  await page.goto("/");
  await page.getByRole("button", { name: "Dangerous column rename" }).click();
  await page.getByRole("button", { name: "Analyze change" }).click();
  await expect(page.getByRole("heading", { name: /high risk/i })).toBeVisible();
  await page.getByRole("button", { name: "Review publication" }).click();
  await page.getByRole("checkbox", { name: /I reviewed these DataHub changes/i }).check();
  await page.getByRole("button", { name: "Publish assessment" }).click();

  await expect(page.getByRole("heading", { name: "Fixture publication partially simulated" })).toBeVisible();
  await expect(page.getByText("No DataHub write occurred.")).toBeVisible();
  await expect(page.getByText("add_structured_properties: fixture test failure")).toBeVisible();
});
