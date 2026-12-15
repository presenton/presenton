import { defineConfig, devices } from "@playwright/test";
import path from "node:path";
import { env } from "./lib/env";
import { storageStatePath } from "./lib/state";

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
  // QA_HEADED=1 (run-all.sh --headed) opens real browser windows; QA_SLOWMO slows each action (ms).
  // `||`, not `??`: an empty QA_SLOWMO= in .env.qa means "default".
  use: {
    baseURL: env.baseURL,
    trace: "off",
    screenshot: "only-on-failure",
    headless: process.env.QA_HEADED !== "1",
    launchOptions: { slowMo: Number(process.env.QA_SLOWMO || (process.env.QA_HEADED === "1" ? 300 : 0)) },
  },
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
      // Desktop Chrome sets viewport/userAgent only, so headless and launchOptions above still apply.
      // Evidence comes from snap() (lib/ui.ts): masked step screenshots plus a masked "final" one after
      // every test. Playwright's own screenshot:"on" can't mask and would capture keys on /settings.
      use: { ...devices["Desktop Chrome"], storageState: storageStatePath, trace: "retain-on-failure", screenshot: "off" },
    },
  ],
});
