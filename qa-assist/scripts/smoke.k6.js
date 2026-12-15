// qa-assist flow: smoke spec:fe0bdee1115e
import { flow, flowOptions, step, expect, env, skip, note, api } from "../lib/qa.js";

export const options = flowOptions({ timeout: "5m" });

// Resolves once one of the locators is visible (k6 has no locator.or()).
async function eitherVisible(a, b, timeout = 30000) {
  const end = Date.now() + timeout;
  while (Date.now() < end) {
    if ((await a.isVisible().catch(() => false)) || (await b.isVisible().catch(() => false))) return;
    await new Promise((r) => setTimeout(r, 250));
  }
  throw new Error("expected the new-presentation page or the provider onboarding after sign-in");
}

// Sign-in pattern shared by every flow (see NOTES.md → "Signing in").
async function signIn(page) {
  await page.goto(env.url("/"));
  // AuthGate shows a splash for a moment before the form.
  await expect(page.getByRole("heading", { name: "Sign in to continue" })).toBeVisible({ timeout: 30000 });
  await page.locator("#username").fill(env.require("AUTH_USERNAME"));
  await page.locator("#password").fill(env.require("AUTH_PASSWORD"));
  await page.locator('form button[type="submit"]').click();
  // Sets the presenton_session cookie, then location.replace("/") → /upload (or the onboarding on "/"
  // when no text provider is configured).
  await expect(page.locator("#password")).toBeHidden({ timeout: 30000 });
  const status = await api.json("/api/v1/auth/status");
  expect(status.authenticated, "auth status after sign-in").toBe(true);
  return status;
}

// <img> elements that finished loading but have no pixels (404, bad src).
async function brokenImages(page) {
  return page.evaluate(() =>
    Array.from(document.images)
      .filter((img) => img.complete && img.naturalWidth === 0 && img.getAttribute("src"))
      .map((img) => img.getAttribute("src"))
      .slice(0, 10),
  );
}

export default flow("A signed-in user can open every main page without errors", async ({ page }) => {
  if (!env.has("AUTH_USERNAME", "AUTH_PASSWORD")) skip("AUTH_USERNAME / AUTH_PASSWORD not set");

  await step("sign in", async () => {
    const status = await signIn(page);
    note(`signed in as role=${status.role}`);
    // A configured admin lands on /upload. Without a text provider the app holds an admin on the
    // provider onboarding at "/" and sends every other page back there: say so instead of timing out.
    const prompt = page.getByPlaceholder("Describe your topic, audience, and key points, or attach supporting documents.");
    const onboarding = page.getByText("Choose how you want to create");
    await eitherVisible(prompt, onboarding);
    if (await onboarding.isVisible()) {
      throw new Error("no text provider configured: the admin is held on the provider onboarding at / (environment, see NOTES.md)");
    }
    await expect(page).toHaveURL(/\/(upload|dashboard)/, { timeout: 30000 });
    await expect(page.getByRole("heading", { name: "Sign in to continue" })).toBeHidden();
  }, { expect: "The new-presentation page ('Turn Ideas into Slides', prompt box), not the sign-in screen; a 'Signed in' toast at most" });

  await step("open /dashboard", async () => {
    await page.goto(env.url("/dashboard"));
    await expect(page).toHaveURL(/\/dashboard/, { timeout: 20000 });
    await expect(page.locator('[aria-label="Dashboard sidebar"]')).toBeVisible({ timeout: 30000 });
    await expect(page.getByRole("link", { name: /Templates/ })).toBeVisible();
  }, { expect: "Dashboard with its sidebar (Dashboard, Templates, Settings…) and a deck list or the 'No presentations yet.' empty state" });

  await step("open /upload", async () => {
    await page.goto(env.url("/upload"));
    await expect(page).toHaveURL(/\/upload/, { timeout: 20000 });
    await expect(page.getByPlaceholder("Describe your topic, audience, and key points, or attach supporting documents.")).toBeVisible({ timeout: 30000 });
    await expect(page.locator('[role="combobox"]')).toHaveCount(2, { atLeast: true });
  }, { expect: "'Turn Ideas into Slides' with the prompt box, the slide-count and language controls" });

  await step("open /templates", async () => {
    await page.goto(env.url("/templates"));
    await expect(page).toHaveURL(/\/templates/, { timeout: 20000 });
    await expect(page.locator('section[aria-label="Template library"]')).toBeVisible({ timeout: 30000 });
    await expect(page.getByText("Built-In").first()).toBeVisible();
    // Let the preview thumbnails load before counting broken ones.
    await page.waitForTimeout(3000);
    const broken = await brokenImages(page);
    expect(broken, "broken images on /templates").toEqual([]);
  }, { expect: "Templates library with the built-in templates listed, each with a preview thumbnail" });

  await step("open /custom-template", async () => {
    await page.goto(env.url("/custom-template"));
    await expect(page).toHaveURL(/\/custom-template/, { timeout: 20000 });
    await expect(page.getByText("Create a New Template").first()).toBeVisible({ timeout: 30000 });
    await expect(page.locator('[aria-label="Upload PowerPoint"]')).toBeVisible();
  }, { expect: "'Create a New Template' with the PowerPoint upload (drag & drop) area" });

  await step("open /settings", async () => {
    await page.goto(env.url("/settings"));
    await expect(page).toHaveURL(/\/settings/, { timeout: 20000 });
    await expect(page.getByRole("button", { name: "Preferences" })).toBeVisible({ timeout: 30000 });
    await page.getByRole("button", { name: "Preferences" }).click();
    await expect(page.locator("#locale-heading")).toHaveText("Language");
  }, { expect: "Settings with the provider sections in the sidebar and the Preferences → Language section open" });

  await step("open /admin", async () => {
    await page.goto(env.url("/admin"));
    await expect(page).toHaveURL(/\/admin/, { timeout: 20000 });
    const users = page.locator('table[aria-label="User accounts"]');
    await expect(users).toBeVisible({ timeout: 30000 });
    await expect(users).toContainText(env.require("AUTH_USERNAME"));
  }, { expect: "Administration page with the Users table, the signed-in admin listed in it" });
});
