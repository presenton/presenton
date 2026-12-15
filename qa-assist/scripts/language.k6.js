// qa-assist flow: language spec:442d8b43d147
import { flow, flowOptions, step, expect, env, skip, note, api } from "../lib/qa.js";

export const options = flowOptions({ timeout: "5m" });

// Settings UI strings per locale (servers/nextjs/messages/*.json → settings.*).
const UI = {
  en: { preferences: "Preferences", signOut: "Sign out", language: "Language", textProvider: "Text Provider", settings: "Settings" },
  de: { preferences: "Voreinstellungen", signOut: "Abmelden", language: "Sprache", textProvider: "Textanbieter", settings: "Einstellungen" },
  ar: { preferences: "التفضيلات", signOut: "تسجيل الخروج", language: "اللغة", textProvider: "مزوّد النصوص", settings: "الإعدادات" },
};

async function signIn(page) {
  await page.goto(env.url("/"));
  await expect(page.getByRole("heading", { name: "Sign in to continue" })).toBeVisible({ timeout: 30000 });
  await page.locator("#username").fill(env.require("AUTH_USERNAME"));
  await page.locator("#password").fill(env.require("AUTH_PASSWORD"));
  await page.locator('form button[type="submit"]').click();
  await expect(page.locator("#password")).toBeHidden({ timeout: 30000 });
  expect((await api.json("/api/v1/auth/status")).authenticated, "auth status after sign-in").toBe(true);
}

async function openPreferences(page, ui) {
  await page.getByRole("button", { name: ui.preferences }).click();
  await expect(page.locator("#locale-heading")).toHaveText(ui.language, { timeout: 15000 });
}

async function pickLanguage(page, label, code) {
  await page.locator('button[role="combobox"][aria-labelledby="locale-heading"]').click();
  await page.getByRole("option", { name: label }).click();
  // NEXT_LOCALE cookie + router.refresh(): the server re-renders <html lang dir>.
  await expect(page.locator(`html[lang="${code}"]`)).toHaveCount(1, { timeout: 20000 });
}

async function htmlLangDir(page) {
  return page.evaluate(() => ({ lang: document.documentElement.lang, dir: document.documentElement.dir }));
}

// The settings screen shows this locale's strings and none of the English ones.
async function expectSettingsIn(page, code) {
  const ui = UI[code];
  await expect(page.getByRole("button", { name: ui.signOut }).first()).toBeVisible({ timeout: 15000 });
  await expect(page.getByText(ui.textProvider).first()).toBeVisible();
  if (code !== "en") {
    const text = await page.evaluate(() => document.body.innerText);
    for (const english of ["Sign out", "Preferences", "Text Provider", "Image Provider", "Usage Analytics", "Save Configuration"]) {
      expect(text.includes(english), `English "${english}" left in the ${code} UI`).toBe(false);
    }
  }
}

export default flow("Switching the UI language works, survives a reload, and Arabic switches the layout to right-to-left", async ({ page, context }) => {
  if (!env.has("AUTH_USERNAME", "AUTH_PASSWORD")) skip("AUTH_USERNAME / AUTH_PASSWORD not set");

  try {
    await step("sign in and open /settings", async () => {
      await signIn(page);
      await page.goto(env.url("/settings"));
      await expect(page).toHaveURL(/\/settings/, { timeout: 20000 });
      await openPreferences(page, UI.en);
      expect((await htmlLangDir(page)).lang).toBe("en");
    }, { expect: "Settings in English with Preferences → Language open, showing English" });

    await step("pick Deutsch", async () => {
      await pickLanguage(page, "Deutsch", "de");
      await expect(page.locator("#locale-heading")).toHaveText(UI.de.language, { timeout: 15000 });
      await expectSettingsIn(page, "de");
      expect(await htmlLangDir(page)).toEqual({ lang: "de", dir: "ltr" });
    }, { expect: "The settings UI is in German (Sprache, Voreinstellungen, Abmelden), no English left; page language de" });

    await step("reload the page", async () => {
      await page.reload();
      await expect(page.locator('html[lang="de"]')).toHaveCount(1, { timeout: 20000 });
      await expectSettingsIn(page, "de");
      await openPreferences(page, UI.de);
      await expect(page.locator('button[role="combobox"][aria-labelledby="locale-heading"]')).toContainText("Deutsch");
    }, { expect: "Still German after the reload; the language picker shows Deutsch" });

    await step("pick Arabic", async () => {
      await pickLanguage(page, "العربية", "ar");
      await expect(page.locator("#locale-heading")).toHaveText(UI.ar.language, { timeout: 15000 });
      await expectSettingsIn(page, "ar");
      expect(await htmlLangDir(page)).toEqual({ lang: "ar", dir: "rtl" });
      // Mirrored layout: the icon rail sits on the right edge.
      const vw = await page.evaluate(() => window.innerWidth);
      const rail = await page.locator("aside").first().boundingBox();
      note(`rail x=${Math.round(rail.x)} width=${Math.round(rail.width)} viewport=${vw}`);
      expect(rail.x, "icon rail starts in the right half (RTL)").toBeGreaterThan(vw / 2);
    }, { expect: "Arabic UI, mirrored right-to-left: icon rail on the right, text right-aligned, nothing clipped or overlapping" });

    await step("pick English again", async () => {
      await pickLanguage(page, "English", "en");
      await expect(page.locator("#locale-heading")).toHaveText(UI.en.language, { timeout: 15000 });
      await expectSettingsIn(page, "en");
      expect(await htmlLangDir(page)).toEqual({ lang: "en", dir: "ltr" });
      const rail = await page.locator("aside").first().boundingBox();
      expect(rail.x, "icon rail back on the left (LTR)").toBeLessThan(10);
    }, { expect: "Back to English, left-to-right, icon rail on the left" });
  } finally {
    // The language lives only in this browser context's NEXT_LOCALE cookie; reset it anyway so a
    // failed step never leaves a non-English session behind.
    await context
      .addCookies([{ name: "NEXT_LOCALE", value: "en", url: env.url("/") }])
      .catch(() => {});
  }
});
