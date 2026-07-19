import { expect, test } from "@playwright/test";

test("live MCP unavailability returns a typed DataHub error without fixture evidence", async ({ page }) => {
  await page.goto("/");
  await page.getByRole("button", { name: "Dangerous column rename" }).click();
  await page.getByRole("button", { name: "Analyze change" }).click();

  await expect(page.getByRole("alert")).toHaveText("DataHub could not be reached. Check the configured connection and try again.");
  await expect(page.getByText(/fixture mode|No DataHub write occurred/i)).toHaveCount(0);
});
