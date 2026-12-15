import { test, expect, request as pwRequest } from "@playwright/test";
import { env } from "../../lib/env";

// Free: no LLM or image calls. Uses a fresh cookie jar, not the stored session.
// Login answers 428 only when no account exists; the auth setup project has
// already created one, so that case isn't reachable here.
test("bad password -> 401, good -> 200 + httponly cookie, logout -> 401", async () => {
  // Inside a test, newContext() inherits the project's storageState (the admin
  // session), so pass an empty one explicitly.
  const api = await pwRequest.newContext({ baseURL: env.baseURL, storageState: { cookies: [], origins: [] } });
  try {
    expect((await api.get("/api/v1/auth/verify")).status()).toBe(401);

    // Keep the wrong password long enough to pass schema validation (short ones get 422).
    const bad = await api.post("/api/v1/auth/login", {
      data: { username: env.adminUser, password: "wrong-password-123" },
    });
    expect(bad.status()).toBe(401);
    expect((await api.get("/api/v1/auth/verify")).status()).toBe(401);

    const good = await api.post("/api/v1/auth/login", {
      data: { username: env.adminUser, password: env.adminPassword },
    });
    expect(good.status()).toBe(200);
    expect(await good.json()).toMatchObject({ authenticated: true, role: "admin" });
    const setCookie = good.headersArray().find((h) => h.name.toLowerCase() === "set-cookie")?.value ?? "";
    expect(setCookie, "login sets a session cookie").not.toBe("");
    expect(setCookie.toLowerCase()).toContain("httponly");

    expect((await api.get("/api/v1/auth/verify")).status()).toBe(200);
    expect((await api.get("/api/v1/ppt/presentation/all")).status()).toBe(200);

    expect((await api.post("/api/v1/auth/logout")).ok()).toBeTruthy();
    expect((await api.get("/api/v1/auth/verify")).status()).toBe(401);
    // Logged out, protected endpoints answer 401 (not 403).
    expect((await api.get("/api/v1/ppt/presentation/all")).status()).toBe(401);
    expect((await api.get("/api/v1/admin/provider-settings")).status()).toBe(401);
  } finally {
    await api.dispose();
  }
});
