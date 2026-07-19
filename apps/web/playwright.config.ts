import { defineConfig } from "@playwright/test";

import { resolveE2ePorts } from "./src/lib/e2e-config";

const mode = process.env.LINEAGEGUARD_E2E_MODE ?? "fixture";
const validModes = new Set(["fixture", "live", "live-write"]);

if (!validModes.has(mode)) {
  throw new Error("LINEAGEGUARD_E2E_MODE must be fixture, live, or live-write.");
}

const live = mode !== "fixture";
const { apiPort, webPort } = resolveE2ePorts(process.env);
const apiUrl = `http://127.0.0.1:${apiPort}`;
const webUrl = `http://127.0.0.1:${webPort}`;
const requiredLiveVariables = [
  "LINEAGEGUARD_DATAHUB_GMS_URL",
  "LINEAGEGUARD_DATAHUB_MCP_COMMAND",
  "LINEAGEGUARD_DATAHUB_MCP_PACKAGE",
] as const;

if (live && requiredLiveVariables.some((name) => !process.env[name])) {
  throw new Error("Live Playwright requires prefixed DataHub GMS and MCP connection variables.");
}

if (mode === "live-write" && process.env.LINEAGEGUARD_LIVE_WRITE_AUTHORIZED !== "true") {
  throw new Error("live-write Playwright requires explicit LINEAGEGUARD_LIVE_WRITE_AUTHORIZED=true authorization.");
}

const apiEnvironment: Record<string, string> = live
  ? {
      LINEAGEGUARD_GATEWAY_MODE: "mcp",
      LINEAGEGUARD_DATAHUB_GMS_URL: process.env.LINEAGEGUARD_DATAHUB_GMS_URL!,
      LINEAGEGUARD_DATAHUB_GMS_TOKEN: process.env.LINEAGEGUARD_DATAHUB_GMS_TOKEN ?? "",
      LINEAGEGUARD_DATAHUB_MCP_COMMAND: process.env.LINEAGEGUARD_DATAHUB_MCP_COMMAND!,
      LINEAGEGUARD_DATAHUB_MCP_PACKAGE: process.env.LINEAGEGUARD_DATAHUB_MCP_PACKAGE!,
      LINEAGEGUARD_DATAHUB_MCP_PARENT_TITLE: process.env.LINEAGEGUARD_DATAHUB_MCP_PARENT_TITLE ?? "LineageGuard Assessments",
      LINEAGEGUARD_ALLOWED_ORIGINS: JSON.stringify([webUrl]),
    }
  : {
      LINEAGEGUARD_GATEWAY_MODE: "fixture",
      LINEAGEGUARD_FIXTURE_PATH: "tests/fixtures/northstar_context.json",
      LINEAGEGUARD_ALLOWED_ORIGINS: JSON.stringify([webUrl]),
    };

export default defineConfig({
  testDir: "./tests",
  timeout: 30_000,
  expect: { timeout: 10_000 },
  fullyParallel: false,
  forbidOnly: Boolean(process.env.CI),
  reporter: [["list"]],
  use: {
    baseURL: webUrl,
    screenshot: "only-on-failure",
    trace: "retain-on-failure",
  },
  projects: live
    ? [{ name: mode, testMatch: mode === "live-write" ? "**/*.live-write.spec.ts" : "**/*.live.spec.ts" }]
    : [{ name: "fixture", testMatch: "**/*.fixture.spec.ts" }],
  webServer: [
    {
      command: `uv run uvicorn lineageguard_api.app:app --host 127.0.0.1 --port ${apiPort}`,
      cwd: "../../services/api",
      url: `${apiUrl}/api/health`,
      reuseExistingServer: false,
      timeout: 30_000,
      env: apiEnvironment,
    },
    {
      command: `npm run dev -- --hostname 127.0.0.1 --port ${webPort}`,
      cwd: ".",
      url: webUrl,
      reuseExistingServer: false,
      timeout: 30_000,
      env: { NEXT_PUBLIC_API_BASE_URL: apiUrl },
    },
  ],
});
