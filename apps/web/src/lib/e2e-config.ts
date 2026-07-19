type PortEnvironment = Record<string, string | undefined>;

export type E2eMode = "fixture" | "live";

export function resolveE2eMode(environment: PortEnvironment): E2eMode {
  const mode = environment.LINEAGEGUARD_E2E_MODE ?? "fixture";
  if (mode === "fixture" || mode === "live") return mode;
  if (mode === "live-write") {
    throw new Error(
      "LINEAGEGUARD_E2E_MODE=live-write is disabled: controlled browser writes are unavailable until a dedicated isolated-target, document/search/property-readback harness is implemented and user-authorized.",
    );
  }
  throw new Error("LINEAGEGUARD_E2E_MODE must be fixture or live.");
}

function readPort(environment: PortEnvironment, name: "LINEAGEGUARD_API_PORT" | "LINEAGEGUARD_WEB_PORT", fallback: number) {
  const value = environment[name];
  if (value === undefined || value === "") return fallback;
  if (!/^\d+$/.test(value)) throw new Error(`${name} must be an integer from 1 through 65535.`);
  const port = Number(value);
  if (port < 1 || port > 65535) throw new Error(`${name} must be an integer from 1 through 65535.`);
  return port;
}

export function resolveE2ePorts(environment: PortEnvironment) {
  const apiPort = readPort(environment, "LINEAGEGUARD_API_PORT", 8000);
  const webPort = readPort(environment, "LINEAGEGUARD_WEB_PORT", 3000);
  if (apiPort === webPort) throw new Error("LINEAGEGUARD_API_PORT and LINEAGEGUARD_WEB_PORT must differ.");
  return { apiPort, webPort };
}
