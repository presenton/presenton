// qa-assist flow: auth spec:26389669a0db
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

// Never a real password: 6+ characters so the form's client-side length check lets it through.
const WRONG_PASSWORD = "qa-not-the-password-1";

const signInHeading = (page) => page.getByRole("heading", { name: "Sign in to continue" });

async function authStatus() {
  return api.json("/api/v1/auth/status");
}

export default flow("Sign-in rejects a wrong password, accepts the right one, and sign-out locks the app again", async ({ page, context }) => {
  if (!env.has("AUTH_USERNAME", "AUTH_PASSWORD")) skip("AUTH_USERNAME / AUTH_PASSWORD not set");

  await step("open / while signed out", async () => {
    await page.goto(env.url("/"));
    await expect(signInHeading(page)).toBeVisible({ timeout: 30000 });
    await expect(page.locator("#username")).toBeVisible();
    await expect(page.locator("#password")).toBeVisible();
    expect((await authStatus()).authenticated, "auth status before sign-in").toBe(false);
  }, { expect: "'Sign in to continue' screen with Username and Password fields and a Sign in button" });

  await step("sign in with a wrong password", async () => {
    await page.locator("#username").fill(env.require("AUTH_USERNAME"));
    await page.locator("#password").fill(WRONG_PASSWORD);
    await page.locator('form button[type="submit"]').click();
    await expect(page.getByText("The username or password is incorrect. Please try again.")).toBeVisible({ timeout: 15000 });
    await expect(page.getByText("Sign-in failed").first()).toBeVisible();
    await expect(signInHeading(page)).toBeVisible();
    // The form keeps what was typed and is usable again (not stuck on "Signing in…").
    await expect(page.locator("#password")).toHaveValue(WRONG_PASSWORD);
    await expect(page.locator('form button[type="submit"]')).toBeEnabled();
    await expect(page.locator('form button[type="submit"]')).toHaveText("Sign in");
    expect((await authStatus()).authenticated, "auth status after a wrong password").toBe(false);
    const session = (await context.cookies()).filter((c) => c.name === "presenton_session");
    expect(session.length, "presenton_session cookies after a wrong password").toBe(0);
  }, { expect: "'Sign-in failed: The username or password is incorrect' toast; still on the sign-in screen; fields still filled and the button enabled" });

  await step("sign in with the right password", async () => {
    await page.locator("#password").fill(env.require("AUTH_PASSWORD"));
    await page.locator('form button[type="submit"]').click();
    // "The app opens": /upload for a configured instance, or the admin's provider onboarding at "/"
    // when no text provider is set (smoke is the flow that requires a configured instance).
    const prompt = page.getByPlaceholder("Describe your topic, audience, and key points, or attach supporting documents.");
    const onboarding = page.getByText("Choose how you want to create");
    await eitherVisible(prompt, onboarding);
    await expect(signInHeading(page)).toBeHidden();
    note((await onboarding.isVisible()) ? "landed on the provider onboarding at / (no text provider configured)" : `landed on ${page.url()}`);
    const status = await authStatus();
    expect(status.authenticated, "auth status after sign-in").toBe(true);
    note(`signed in as role=${status.role}`);
  }, { expect: "The app opens on the new-presentation page; no sign-in screen" });

  await step("sign out from /settings", async () => {
    await page.goto(env.url("/settings"));
    // Sidebar entry opens the "Sign out" panel; its LogoutButton is the one with a title attribute.
    await page.getByRole("button", { name: "Sign out" }).first().click();
    const logout = page.locator('main button[title="Sign out"]');
    await expect(logout).toBeVisible({ timeout: 15000 });
    await logout.click();
    await expect(signInHeading(page)).toBeVisible({ timeout: 30000 });
    expect((await authStatus()).authenticated, "auth status after sign-out").toBe(false);
  }, { expect: "Back on the 'Sign in to continue' screen" });

  await step("open /dashboard after sign-out", async () => {
    await page.goto(env.url("/dashboard"));
    await expect(signInHeading(page)).toBeVisible({ timeout: 30000 });
    await expect(page).not.toHaveURL(/\/dashboard/);
    await expect(page.locator('[aria-label="Dashboard sidebar"]')).toHaveCount(0);
    await expect(page.getByText("Decks")).toHaveCount(0);
  }, { expect: "Still the sign-in screen (an 'Unauthorized: Sign in to view this page.' toast is fine); no dashboard content, sidebar or decks" });
});
