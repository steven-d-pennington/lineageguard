import { describe, expect, it } from "vitest";

import { resolveE2eMode, resolveE2ePorts } from "@/lib/e2e-config";

describe("resolveE2ePorts", () => {
  it("defaults fixture startup to the guarded local ports", () => {
    expect(resolveE2ePorts({})).toEqual({ apiPort: 8000, webPort: 3000 });
  });

  it("accepts explicit alternate ports for an isolated local browser gate", () => {
    expect(resolveE2ePorts({ LINEAGEGUARD_API_PORT: "8100", LINEAGEGUARD_WEB_PORT: "3100" })).toEqual({ apiPort: 8100, webPort: 3100 });
  });

  it("rejects invalid or colliding ports", () => {
    expect(() => resolveE2ePorts({ LINEAGEGUARD_API_PORT: "0" })).toThrow("LINEAGEGUARD_API_PORT");
    expect(() => resolveE2ePorts({ LINEAGEGUARD_API_PORT: "3100", LINEAGEGUARD_WEB_PORT: "3100" })).toThrow("must differ");
  });
});

describe("resolveE2eMode", () => {
  it("allows only fixture and read-only live browser projects", () => {
    expect(resolveE2eMode({})).toBe("fixture");
    expect(resolveE2eMode({ LINEAGEGUARD_E2E_MODE: "live" })).toBe("live");
  });

  it("fails closed for unimplemented live browser writes", () => {
    expect(() => resolveE2eMode({ LINEAGEGUARD_E2E_MODE: "live-write" })).toThrow(
      "controlled browser writes are unavailable until a dedicated isolated-target, document/search/property-readback harness is implemented and user-authorized",
    );
  });
});
