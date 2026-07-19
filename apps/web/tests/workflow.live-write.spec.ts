import { expect, test } from "@playwright/test";

test("authorized live-write verifies the returned document and structured-property readback", async ({ page }) => {
  test.skip(process.env.LINEAGEGUARD_LIVE_WRITE_AUTHORIZED !== "true", "requires explicit live-write authorization");

  await page.goto("/");
  await page.getByRole("button", { name: "Dangerous column rename" }).click();
  await page.getByRole("button", { name: "Analyze change" }).click();
  await page.getByRole("button", { name: "Review publication" }).click();
  await page.getByRole("checkbox", { name: /I reviewed these DataHub changes/i }).check();
  await page.getByRole("button", { name: "Publish assessment" }).click();

  await expect(page.getByRole("heading", { name: "Published to DataHub" })).toBeVisible();
  // Exact document discovery and three-property GMS readback are asserted by
  // services/api/tests/integration/test_datahub_live.py against the isolated target.
});
