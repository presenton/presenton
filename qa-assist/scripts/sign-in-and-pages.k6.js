// qa-assist flow: sign-in-and-pages spec:d55c0f8824dc
import { flow, flowOptions, step, expect, env, skip, note, api } from "../lib/qa.js";
// Not automated (judged on the screenshots): "built-in templates are listed with preview thumbnails"
// (thumbnails are checked for broken <img>, not for what they show); raw i18n keys / "undefined" on a
// page (a text check covers "undefined" and the settings.* keys, the screenshots the rest); error toasts.

export const options = flowOptions({ timeout: "5m" });

// Never a real password: 6+ characters so the form's client-side length check lets it through.
const WRONG_PASSWORD = "qa-not-the-password-1";
const PROMPT = "Describe your topic, audience, and key points, or attach supporting documents.";

const signInHeading = (page) => page.getByRole("heading", { name: "Sign in to continue" });
const authStatus = () => api.json("/api/v1/auth/status");

// Resolves with the first visible locator's key (k6 locators have no .or()).
async function firstVisible(locators, timeout = 30000) {
  const end = Date.now() + timeout;
  while (Date.now() < end) {
    for (const [key, loc] of Object.entries(locators)) {
      if (await loc.isVisible().catch(() => false)) return key;
    }
    await new Promise((r) => setTimeout(r, 250));
  }
  throw new Error(`none visible after ${timeout} ms: ${Object.keys(locators).join(", ")}`);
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

// "undefined", "NaN" or raw i18n keys in the visible text of the page.
async function expectNoRawText(page, where) {
  const text = await page.evaluate(() => document.body.innerText);
  const raw = text.match(/\bundefined\b|\bNaN\b|\b(?:settings|dashboard|upload|templates|admin|auth)\.[a-z][A-Za-z]+\b/g) || [];
  expect(raw, `raw text on ${where}`).toEqual([]);
}

// Opens a page by typing its URL, as a signed-in user would, and fails clearly if the app bounced
// to the provider onboarding or the sign-in screen.
async function openPage(page, path) {
  await page.goto(env.url(path));
  await expect(page).toHaveURL(new RegExp(`${path.replace("/", "\\/")}(\\?|$)`), { timeout: 20000 });
  if (await page.getByText("Choose how you want to create").isVisible().catch(() => false)) {
    throw new Error("no text provider configured: the admin is held on the provider onboarding (see NOTES.md)");
  }
  await expect(signInHeading(page)).toBeHidden();
}

export default flow("A wrong password is rejected, the right one signs in, every main page opens without errors, and sign-out locks the app again", async ({ page, context }) => {
  if (!env.has("AUTH_USERNAME", "AUTH_PASSWORD")) skip("AUTH_USERNAME / AUTH_PASSWORD not set");

  await step("1. Open / while signed out", async () => {
    await page.goto(env.url("/"));
    // AuthGate shows a ~1 s "Loading Presenton…" splash before the form.
    await expect(signInHeading(page)).toBeVisible({ timeout: 30000 });
    await expect(page.locator("#username")).toBeVisible();
    await expect(page.locator("#password")).toBeVisible();
    await expect(page.locator('form button[type="submit"]')).toHaveText("Sign in");
    expect((await authStatus()).authenticated, "auth status before sign-in").toBe(false);
  }, { expect: "'Sign in to continue' screen with Username and Password fields and a Sign in button" });

  await step("2. Sign in with the QA username and a wrong password", async () => {
    await page.locator("#username").fill(env.require("AUTH_USERNAME"));
    await page.locator("#password").fill(WRONG_PASSWORD);
    await page.locator('form button[type="submit"]').click();
    // A credentials error, not a generic "something went wrong".
    await expect(page.getByText("The username or password is incorrect. Please try again.")).toBeVisible({ timeout: 15000 });
    await expect(page.getByText("Sign-in failed").first()).toBeVisible();
    await expect(signInHeading(page)).toBeVisible();
    // The form keeps what was typed and is usable again (not stuck on "Signing in…").
    await expect(page.locator("#username")).toHaveValue(env.require("AUTH_USERNAME"));
    await expect(page.locator("#password")).toHaveValue(WRONG_PASSWORD);
    await expect(page.locator('form button[type="submit"]')).toBeEnabled();
    await expect(page.locator('form button[type="submit"]')).toHaveText("Sign in");
    // Not signed in anyway.
    expect((await authStatus()).authenticated, "auth status after a wrong password").toBe(false);
    const session = (await context.cookies()).filter((c) => c.name === "presenton_session");
    expect(session.length, "presenton_session cookies after a wrong password").toBe(0);
  }, { expect: "'Sign-in failed: The username or password is incorrect' toast; still on the sign-in screen; both fields still filled, button enabled" });

  await step("3. Sign in with the QA username and password", async () => {
    await page.locator("#password").fill(env.require("AUTH_PASSWORD"));
    await page.locator('form button[type="submit"]').click();
    // location.replace("/") → a configured admin lands on /upload; with no text provider the admin is
    // held on the onboarding at "/" (then steps 4–9 can't run: say so).
    const landed = await firstVisible({
      upload: page.getByPlaceholder(PROMPT),
      dashboard: page.locator('[aria-label="Dashboard sidebar"]'),
      onboarding: page.getByText("Choose how you want to create"),
    });
    if (landed === "onboarding") {
      throw new Error("no text provider configured: the admin is held on the provider onboarding at / (see NOTES.md)");
    }
    await expect(page).toHaveURL(/\/(upload|dashboard)/, { timeout: 30000 });
    await expect(signInHeading(page)).toBeHidden();
    const status = await authStatus();
    expect(status.authenticated, "auth status after sign-in").toBe(true);
    expect(status.username, "signed-in username").toBe(env.require("AUTH_USERNAME"));
    // k6 has no URL global: strip the origin by hand.
    note(`landed on ${page.url().replace(/^https?:\/\/[^/]+/, "")}, role=${status.role}`);
  }, { expect: "The app opens on the new-presentation page (or the dashboard), not the sign-in screen" });

  await step("4. Open /dashboard", async () => {
    await openPage(page, "/dashboard");
    await expect(page.locator('[aria-label="Dashboard sidebar"]')).toBeVisible({ timeout: 30000 });
    await expect(page.getByRole("link", { name: /Templates/ }).first()).toBeVisible();
    await expectNoRawText(page, "/dashboard");
  }, { expect: "Dashboard with its sidebar (Dashboard, Templates, Settings…) and a deck list or the 'No presentations yet.' empty state" });

  await step("5. Open /upload (start a new presentation)", async () => {
    await openPage(page, "/upload");
    await expect(page.getByPlaceholder(PROMPT)).toBeVisible({ timeout: 30000 });
    // Slide-count and language controls.
    await expect(page.locator('[data-testid="language-select"]')).toBeVisible();
    await expect(page.locator('[role="combobox"]')).toHaveCount(2, { atLeast: true });
    await expectNoRawText(page, "/upload");
  }, { expect: "'Turn Ideas into Slides' with the prompt box, the slide-count and language controls (a first-visit user guide may cover part of it)" });

  await step("6. Open /templates", async () => {
    await openPage(page, "/templates");
    await expect(page.locator('section[aria-label="Template library"]')).toBeVisible({ timeout: 30000 });
    await expect(page.getByText("Built-In").first()).toBeVisible();
    const thumbs = page.locator('section[aria-label="Template library"] img');
    await expect(thumbs).toHaveCount(1, { atLeast: true, timeout: 30000 });
    note(`${await thumbs.count()} template thumbnails`);
    // Let the preview thumbnails load before counting broken ones.
    await page.waitForTimeout(3000);
    expect(await brokenImages(page), "broken images on /templates").toEqual([]);
    await expectNoRawText(page, "/templates");
  }, { expect: "Template library with the built-in templates listed, each with a preview thumbnail" });

  await step("7. Open /custom-template", async () => {
    await openPage(page, "/custom-template");
    await expect(page.getByText("Create a New Template").first()).toBeVisible({ timeout: 30000 });
    await expect(page.locator('[aria-label="Upload PowerPoint"]')).toBeVisible();
    await expectNoRawText(page, "/custom-template");
  }, { expect: "'Create a New Template' with the PowerPoint upload (drag & drop) area; a 'Template model warning' banner is fine" });

  await step("8. Open /settings", async () => {
    await openPage(page, "/settings");
    await expect(page.getByRole("button", { name: "Text Provider" }).first()).toBeVisible({ timeout: 30000 });
    await expect(page.getByText("Select Text Provider").first()).toBeVisible();
    await page.getByRole("button", { name: "Preferences" }).click();
    await expect(page.locator("#locale-heading")).toHaveText("Language");
    await expect(page.locator('button[role="combobox"][aria-labelledby="locale-heading"]')).toHaveText("English");
    await expectNoRawText(page, "/settings");
  }, { expect: "Settings with the provider sections in its sidebar and Preferences → Language open, showing English" });

  await step("9. Open /admin", async () => {
    await openPage(page, "/admin");
    const users = page.locator('table[aria-label="User accounts"]');
    await expect(users).toBeVisible({ timeout: 30000 });
    await expect(users).toContainText(env.require("AUTH_USERNAME"));
    await expectNoRawText(page, "/admin");
  }, { expect: "Administration page with the Users table, the signed-in admin listed in it" });

  await step("10. Go to /settings and click Sign out", async () => {
    await openPage(page, "/settings");
    // The sidebar entry opens the "Sign out" panel; its LogoutButton is the one with a title.
    await page.getByRole("button", { name: "Sign out" }).first().click();
    const logout = page.locator('main button[title="Sign out"]');
    await expect(logout).toBeVisible({ timeout: 15000 });
    await logout.click();
    await expect(signInHeading(page)).toBeVisible({ timeout: 30000 });
    await expect(page.locator("#username")).toBeVisible();
    expect((await authStatus()).authenticated, "auth status after sign-out").toBe(false);
  }, { expect: "Back on the 'Sign in to continue' screen" });

  await step("11. Open /dashboard directly", async () => {
    await page.goto(env.url("/dashboard"));
    await expect(signInHeading(page)).toBeVisible({ timeout: 30000 });
    await expect(page).not.toHaveURL(/\/dashboard/);
    await expect(page.locator('[aria-label="Dashboard sidebar"]')).toHaveCount(0);
    await expect(page.getByText("No presentations yet.")).toHaveCount(0);
    expect((await authStatus()).authenticated, "auth status on /dashboard after sign-out").toBe(false);
  }, { expect: "Still the sign-in screen (an 'Unauthorized: Sign in to view this page.' toast is fine); no dashboard sidebar, decks or other app content" });
});
