import { test, expect } from "@playwright/test";
import { env } from "../lib/env";

// Free and login-free: fails fast when the isolated container is not running.
test("QA container answers auth status with JSON", async ({ request }) => {
  const res = await request.get("/api/v1/auth/status");
  expect(res.status(), `is ${env.container} up on ${env.baseURL}? run scripts/stack-up.sh`).toBe(200);
  const body = await res.json();
  expect(typeof body.configured).toBe("boolean");
  expect(typeof body.authenticated).toBe("boolean");
});
