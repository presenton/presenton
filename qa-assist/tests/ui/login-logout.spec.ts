import { env } from "../../lib/env";
import { acceptBeforeUnload, expect, messages, snap, test } from "../../lib/ui";

const en = messages("en");

test.use({ storageState: { cookies: [], origins: [] } }); // start logged out

test("login with wrong then right password, then sign out", async ({ page }) => {
  acceptBeforeUnload(page);
  await page.goto("/");
  const signIn = page.getByRole("button", { name: en.auth.signIn, exact: true });
  await expect(signIn).toBeVisible({ timeout: 30_000 }); // splash first
  await snap(page, "login page");

  await page.getByLabel(en.auth.username).fill(env.adminUser);
  await page.getByLabel(en.auth.password).fill("wrong-password-qa");
  await signIn.click();
  await expect(page.getByText(en.auth.toast.invalidCredentials)).toBeVisible();
  await snap(page, "bad password error");
  expect((await page.request.get("/api/v1/auth/verify")).status()).toBe(401);

  await page.getByLabel(en.auth.password).fill(env.adminPassword);
  await signIn.click();
  // Signed in: the gate goes away (dashboard, or onboarding when no provider is saved).
  await expect(signIn).toBeHidden({ timeout: 30_000 });
  await expect.poll(async () => (await page.request.get("/api/v1/auth/verify")).status()).toBe(200);
  // Evidence should show the app (/upload, or onboarding), not the two splash screens before it.
  // Any button will do: the splashes have none, and /upload may open its user-guide dialog.
  await expect(page.getByRole("button").first()).toBeVisible({ timeout: 30_000 });
  await snap(page, "after login");

  await page.goto("/settings");
  await page.getByRole("button", { name: en.settings.signOut }).first().click(); // sidebar section
  await page.getByTitle(en.settings.signOut).click(); // LogoutButton in the session panel
  await expect(page.getByRole("button", { name: en.auth.signIn, exact: true })).toBeVisible({ timeout: 30_000 });
  await snap(page, "after logout");
  expect((await page.request.get("/api/v1/auth/verify")).status()).toBe(401);
});
