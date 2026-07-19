import { expect, test } from "@playwright/test";

test("live MCP path analyzes the hero migration and stops at a read-only publication preview", async ({ page }) => {
  await page.goto("/");
  await page.getByRole("button", { name: "Dangerous column rename" }).click();
  await page.getByRole("button", { name: "Analyze change" }).click();
  await expect(page.getByRole("heading", { name: /high risk/i })).toBeVisible();
  await expect(page.getByText("Executive Revenue Dashboard")).toBeVisible();
  await page.getByRole("button", { name: "Review publication" }).click();
  await expect(page.getByText("save_document")).toBeVisible();
  await expect(page.getByText(/fixture mode|no DataHub write occurred/i)).toHaveCount(0);
  await expect(page.getByRole("button", { name: "Publish assessment" })).toBeVisible();
  // This test deliberately does not click Publish: live mode is read-only.
});
