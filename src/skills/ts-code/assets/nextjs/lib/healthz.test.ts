import { expect, test } from "vitest";
import { buildHealthz, environmentName } from "./healthz";

const REQUIRED = [
  "status", "service_name", "env_name", "node_name", "api_versions", "service_version",
  "started_at", "checked_at", "uptime_seconds", "config", "checks",
];

test("reads the environment's name in the contract's order; a blank value counts as not set", () => {
  const all = { DEVELOPMENT_ENVIRONMENT: "dev", ENV_NAME: "stg", RUN_ENV: "prod" };
  expect(environmentName(all)).toBe("dev");
  expect(environmentName({ ...all, DEVELOPMENT_ENVIRONMENT: "" })).toBe("stg");
  expect(environmentName({ RUN_ENV: "prod" })).toBe("prod");
  expect(environmentName({})).toBe("local");
});

test("has every field the api-contract healthz schema requires", () => {
  const body = buildHealthz(
    { serviceName: "web", envName: "local", nodeName: "n1", serviceVersion: "1.0.0", startedAt: new Date("2026-01-01T00:00:00Z") },
    new Date("2026-01-01T00:01:30Z"),
  );
  expect(Object.keys(body).sort()).toEqual([...REQUIRED].sort());
  expect(body.uptime_seconds).toBe(90);
  expect(body.status).toBe("ok");
});
