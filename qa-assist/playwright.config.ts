import { defineConfig, devices } from "@playwright/test";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { env } from "./lib/env";

const here = path.dirname(fileURLToPath(import.meta.url));
/** Logged-in admin session written by tests/auth.setup.ts. Keep in sync with lib/state.ts. */
const storageStatePath = path.join(here, ".state", "admin.json");

export default defineConfig({
  testDir: "./tests",
  workers: 1,
  fullyParallel: false,
  retries: 0, // paid calls: never auto-retry
  timeout: 8 * 60_000,
  expect: { timeout: 15_000 },
  reporter: [
    ["list"],
    ["json", { outputFile: path.join(env.runDir, "results.json") }],
    ["html", { outputFolder: path.join(env.runDir, "html"), open: "never" }],
  ],
  outputDir: path.join(env.runDir, "test-results"),
  // API traces would record PUT provider-settings bodies, which hold API keys.
  use: { baseURL: env.baseURL, trace: "off", screenshot: "only-on-failure" },
  projects: [
    // Free, no login: is the isolated container answering? Everything else waits on it.
    { name: "stack", testMatch: /stack\.spec\.ts/ },
    { name: "setup-auth", testMatch: /auth\.setup\.ts/, dependencies: ["stack"] },
    {
      name: "setup-providers",
      testMatch: /providers\.setup\.ts/,
      dependencies: ["setup-auth"],
      use: { storageState: storageStatePath },
    },
    {
      name: "setup-deck",
      testMatch: /deck\.setup\.ts/,
      dependencies: ["setup-providers"],
      use: { storageState: storageStatePath },
    },
    {
      name: "api",
      testDir: "./tests/api",
      dependencies: ["setup-deck"],
      use: { storageState: storageStatePath },
    },
    {
      name: "ui",
      testDir: "./tests/ui",
      dependencies: ["setup-providers"],
      use: { ...devices["Desktop Chrome"], storageState: storageStatePath, trace: "retain-on-failure" },
    },
  ],
});
