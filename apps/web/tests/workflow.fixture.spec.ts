import { expect, test } from "@playwright/test";

async function analyzeHero(page: import("@playwright/test").Page) {
  await page.goto("/");
  await page.getByRole("button", { name: "Dangerous column rename" }).click();
  await page.getByRole("button", { name: "Analyze change" }).click();
  await expect(page.getByRole("heading", { name: /high risk/i })).toBeVisible();
}

test("fixture path analyzes the Northstar rename and records only a simulated publication", async ({ page }) => {
  await analyzeHero(page);

  await expect(page.getByRole("heading", { name: "Affected assets by reported lineage distance" })).toBeVisible();
  await expect(page.getByText("Executive Revenue Dashboard", { exact: true })).toBeVisible();
  await expect(page.getByRole("heading", { name: "Evidence" })).toBeVisible();

  await page.getByRole("button", { name: "Review publication" }).click();
  await expect(page.getByText("Review-ready: no DataHub write has occurred.")).toBeVisible();
  await page.getByRole("checkbox", { name: /I reviewed these DataHub changes/i }).check();
  await page.getByRole("button", { name: "Publish assessment" }).click();

  await expect(page.getByRole("heading", { name: "Publication recorded in fixture mode" })).toBeVisible();
  await expect(page.getByText("No DataHub write occurred.")).toBeVisible();
});

test("fixture hero remains usable at 360px with an accessible list instead of the SVG ruler", async ({ page }) => {
  await page.setViewportSize({ width: 360, height: 800 });
  await analyzeHero(page);

  await expect(page.locator(".change-control-rail")).toBeVisible();
  await expect(page.locator(".asset-list")).toBeVisible();
  await expect(page.locator(".distance-ruler")).toBeHidden();
  expect(await page.locator("html").evaluate((element) => element.scrollWidth === element.clientWidth)).toBe(true);

  await page.getByRole("button", { name: "Review publication" }).focus();
  await expect(page.getByRole("button", { name: "Review publication" })).toBeFocused();
});

test("fixture hero honors reduced-motion preferences", async ({ page }) => {
  await page.emulateMedia({ reducedMotion: "reduce" });
  await analyzeHero(page);

  await expect(page.locator(".analysis-progress")).toBeVisible();
  await expect(page.locator(".distance-ruler")).toHaveCSS("animation-name", "none");
});
