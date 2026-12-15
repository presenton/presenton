import { test, expect } from "@playwright/test";

// Free: no LLM or image calls. Runs with the stored admin session.
test("core endpoints respond through nginx", async ({ request }) => {
  const status = await request.get("/api/v1/auth/status");
  expect(status.status()).toBe(200);
  expect(await status.json()).toMatchObject({ configured: true, authenticated: true, role: "admin" });

  const templates = await request.get("/api/v1/ppt/template/all");
  expect(templates.status()).toBe(200);

  expect((await request.get("/api/v1/ppt/icons/search?query=chart&limit=3")).status()).toBe(200);
  expect((await request.get("/api/v1/ppt/presentation/all")).status()).toBe(200);
  expect((await request.get("/")).status()).toBe(200);
});
