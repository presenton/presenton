import { test as setup, expect } from "@playwright/test";
import { env } from "../lib/env";
import { storageStatePath } from "../lib/state";

// stack-up.sh seeds the admin from AUTH_USERNAME / AUTH_PASSWORD. On an empty DB
// without those, login answers 428 and we create the first admin instead.
setup("admin account exists and session is stored", async ({ request }) => {
  const credentials = { username: env.adminUser, password: env.adminPassword };
  let res = await request.post("/api/v1/auth/login", { data: credentials });
  if (res.status() === 428) {
    const created = await request.post("/api/v1/auth/setup", { data: credentials });
    expect(created.ok(), `auth/setup: ${await created.text()}`).toBeTruthy();
    res = await request.post("/api/v1/auth/login", { data: credentials });
  }
  expect(res.status(), `login as ${env.adminUser}: ${await res.text()}`).toBe(200);
  expect((await res.json()).role, "QA user must be an admin (provider settings are admin-only)").toBe("admin");

  expect((await request.get("/api/v1/auth/verify")).status()).toBe(200);
  await request.storageState({ path: storageStatePath });
});
