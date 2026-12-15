// qa-assist flow: load spec:cb73fa7adee5
// qa-assist flow: load
import { flow, flowOptions, step, expect, env, skip, note, api } from "../lib/qa.js";
// Step → element map (from the source):
//   1 sign-in form at / (#username, #password, form submit); GET /api/v1/auth/status → authenticated.
//   2 /dashboard: heading/cards of the dashboard (the page's own main content).
//   3 /templates: search box placeholder "Search by title or keyword".
//   4 GET /api/v1/ppt/icons/search?query=chart&limit=20.
//   5 GET /api/v1/ppt/presentation/all and GET /api/v1/ppt/template/all.
// Only GETs and page loads: no saves, uploads or generation. Status checks are soft (k6 checks for the load
// thresholds), so one slow VU doesn't stop the others. Not automated: response times vs the last load run
// (compared in the report from the -load run summaries).

export const options = flowOptions({ timeout: "5m" });

async function getOk(path, what) {
  const started = Date.now();
  const r = await api.get(path);
  const ms = Date.now() - started;
  expect(r.status, `${what} HTTP status`).toBe(200);
  return { r, ms };
}

export default flow("Free pages and APIs stay fast and error-free under light load (5 users, 1 minute)", async ({ page }) => {
  if (!env.has("AUTH_USERNAME", "AUTH_PASSWORD")) skip("AUTH_USERNAME / AUTH_PASSWORD not set");

  await step("1. Sign in", async () => {
    await page.goto(env.url("/"));
    await expect(page.getByRole("heading", { name: "Sign in to continue" })).toBeVisible({ timeout: 30000 });
    await page.locator("#username").fill(env.require("AUTH_USERNAME"));
    await page.locator("#password").fill(env.require("AUTH_PASSWORD"));
    await page.locator('form button[type="submit"]').click();
    await expect(page.locator("#password")).toBeHidden({ timeout: 30000 });
    expect((await api.json("/api/v1/auth/status")).authenticated, "auth status after sign-in").toBe(true);
  }, { expect: "Signed in (the app's start page)", soft: true });

  await step("2. Open /dashboard", async () => {
    const r = await page.goto(env.url("/dashboard"));
    expect(r ? r.status() : 0, "/dashboard HTTP status").toBe(200);
    await expect(page).toHaveURL(/\/dashboard/, { timeout: 20000 });
    await expect(page.locator("main").first()).toBeVisible({ timeout: 20000 });
  }, { expect: "The dashboard with the deck list, no error", soft: true });

  await step("3. Open /templates", async () => {
    const r = await page.goto(env.url("/templates"));
    expect(r ? r.status() : 0, "/templates HTTP status").toBe(200);
    await expect(page.getByPlaceholder("Search by title or keyword")).toBeVisible({ timeout: 20000 });
  }, { expect: "/templates with the template cards and the search box", soft: true });

  await step("4. Search icons", async () => {
    const { r, ms } = await getOk("/api/v1/ppt/icons/search?query=chart&limit=20", "icon search");
    const body = JSON.parse(r.body || "null");
    const n = Array.isArray(body) ? body.length : Array.isArray(body?.icons) ? body.icons.length : -1;
    note(`icon search: ${n} results in ${ms} ms`);
    expect(n > 0, "icon search returned icons").toBe(true);
  }, { expect: "API only: 200 with icons for 'chart'", screenshot: false, soft: true });

  await step("5. List presentations and templates", async () => {
    const a = await getOk("/api/v1/ppt/presentation/all", "presentation list");
    const b = await getOk("/api/v1/ppt/template/all", "template list");
    note(`presentation/all ${a.ms} ms, template/all ${b.ms} ms`);
  }, { expect: "API only: both lists answer 200", screenshot: false, soft: true });
});
