// qa-assist flow: language spec:442d8b43d147
import { flow, flowOptions, step, expect, env, skip, note, api } from "../lib/qa.js";
// Not automated (judged on the screenshots): text right-aligned in Arabic, icons pointing the right
// way, clipped or overlapping Arabic text. Mixed languages are checked on the settings screen's own
// strings (a list of English labels must be gone), not on every string.

export const options = flowOptions({ timeout: "5m" });

// Settings UI strings per locale (servers/nextjs/messages/*.json → settings.*).
const UI = {
  en: { preferences: "Preferences", signOut: "Sign out", language: "Language", textProvider: "Text Provider" },
  de: { preferences: "Voreinstellungen", signOut: "Abmelden", language: "Sprache", textProvider: "Textanbieter" },
  ar: { preferences: "التفضيلات", signOut: "تسجيل الخروج", language: "اللغة", textProvider: "مزوّد النصوص" },
};
// The language picker's labels (i18n/config.ts SUPPORTED_LOCALES).
const LABEL = { en: "English", de: "Deutsch", ar: "العربية" };
const ENGLISH_ONLY = ["Sign out", "Preferences", "Text Provider", "Image Provider", "Usage Analytics", "Save Configuration"];

const picker = (page) => page.locator('button[role="combobox"][aria-labelledby="locale-heading"]');

async function openPreferences(page, code) {
  await page.getByRole("button", { name: UI[code].preferences }).click();
  await expect(page.locator("#locale-heading")).toHaveText(UI[code].language, { timeout: 15000 });
}

// Opens the language picker and picks one option by its exact label.
async function pickLanguage(page, code) {
  await picker(page).click();
  await page.getByRole("option", { name: LABEL[code], exact: true }).click();
  // NEXT_LOCALE cookie + router.refresh(): the server re-renders <html lang dir>.
  await expect(page.locator(`html[lang="${code}"]`)).toHaveCount(1, { timeout: 20000 });
}

// "<lang> <dir>" of <html>. A string, not an object: k6 hands evaluate() objects back as Go maps whose
// key order (and so JSON.stringify / toEqual) changes from call to call.
const htmlLangDir = (page) => page.evaluate(() => `${document.documentElement.lang} ${document.documentElement.dir}`);

// The settings screen shows this locale's strings and, for de/ar, none of the English ones.
async function expectSettingsIn(page, code) {
  const ui = UI[code];
  await expect(page.getByRole("button", { name: ui.signOut }).first()).toBeVisible({ timeout: 15000 });
  await expect(page.getByText(ui.textProvider).first()).toBeVisible();
  const text = await page.evaluate(() => document.body.innerText);
  if (code !== "en") {
    for (const english of ENGLISH_ONLY) {
      expect(text.includes(english), `English "${english}" left in the ${code} UI`).toBe(false);
    }
  }
  const raw = text.match(/\bundefined\b|\bsettings\.[a-z][A-Za-z]+\b/g) || [];
  expect(raw, `raw keys in the ${code} UI`).toEqual([]);
}

// Left edge of the settings icon rail, against the viewport width.
async function railX(page) {
  const vw = await page.evaluate(() => window.innerWidth);
  const box = await page.locator("aside").first().boundingBox();
  note(`rail x=${Math.round(box.x)} width=${Math.round(box.width)} viewport=${vw}`);
  return { x: box.x, vw };
}

export default flow("Switching the UI language works, survives a reload, and Arabic switches the layout to right-to-left", async ({ page, context }) => {
  if (!env.has("AUTH_USERNAME", "AUTH_PASSWORD")) skip("AUTH_USERNAME / AUTH_PASSWORD not set");

  try {
    await step("1. Sign in and open /settings", async () => {
      await page.goto(env.url("/"));
      // AuthGate shows a ~1 s "Loading Presenton…" splash before the form.
      await expect(page.getByRole("heading", { name: "Sign in to continue" })).toBeVisible({ timeout: 30000 });
      await page.locator("#username").fill(env.require("AUTH_USERNAME"));
      await page.locator("#password").fill(env.require("AUTH_PASSWORD"));
      await page.locator('form button[type="submit"]').click();
      await expect(page.locator("#password")).toBeHidden({ timeout: 30000 });
      expect((await api.json("/api/v1/auth/status")).authenticated, "auth status after sign-in").toBe(true);
      await page.goto(env.url("/settings"));
      await expect(page).toHaveURL(/\/settings/, { timeout: 20000 });
      await openPreferences(page, "en");
      await expect(picker(page)).toHaveText(LABEL.en);
      expect(await htmlLangDir(page)).toBe("en ltr");
    }, { expect: "Settings in English with Preferences → Language open, the picker showing English" });

    await step("2. In the language section, pick Deutsch", async () => {
      await pickLanguage(page, "de");
      await expect(page.locator("#locale-heading")).toHaveText(UI.de.language, { timeout: 15000 });
      await expect(picker(page)).toHaveText(LABEL.de);
      await expectSettingsIn(page, "de");
      expect(await htmlLangDir(page)).toBe("de ltr");
    }, { expect: "The settings UI is in German (Sprache, Voreinstellungen, Abmelden), no English left; the picker shows Deutsch; page language de" });

    await step("3. Reload the page", async () => {
      await page.reload();
      await expect(page.locator('html[lang="de"]')).toHaveCount(1, { timeout: 20000 });
      await expectSettingsIn(page, "de");
      // After a reload settings reopens on Text Provider: go back to Voreinstellungen.
      await openPreferences(page, "de");
      await expect(picker(page)).toHaveText(LABEL.de);
    }, { expect: "Still German after the reload; Voreinstellungen → Sprache shows Deutsch" });

    await step("4. Pick العربية (Arabic)", async () => {
      await pickLanguage(page, "ar");
      await expect(page.locator("#locale-heading")).toHaveText(UI.ar.language, { timeout: 15000 });
      await expect(picker(page)).toHaveText(LABEL.ar);
      await expectSettingsIn(page, "ar");
      expect(await htmlLangDir(page)).toBe("ar rtl");
      // Mirrored layout: the icon rail sits on the right edge.
      const { x, vw } = await railX(page);
      expect(x, "icon rail starts in the right half (RTL)").toBeGreaterThan(vw / 2);
    }, { expect: "Arabic UI, mirrored right-to-left: icon rail on the right, text right-aligned, nothing clipped or overlapping" });

    await step("5. Pick English again", async () => {
      await pickLanguage(page, "en");
      await expect(page.locator("#locale-heading")).toHaveText(UI.en.language, { timeout: 15000 });
      await expect(picker(page)).toHaveText(LABEL.en);
      await expectSettingsIn(page, "en");
      expect(await htmlLangDir(page)).toBe("en ltr");
      const { x } = await railX(page);
      expect(x, "icon rail back on the left (LTR)").toBeLessThan(10);
    }, { expect: "Back to English, left-to-right, icon rail on the left" });
  } finally {
    // The language lives only in this browser context's NEXT_LOCALE cookie, but put it back to English
    // anyway so a failed step never leaves a non-English session behind.
    await step("setup: put the UI back to English", async () => {
      await context.addCookies([{ name: "NEXT_LOCALE", value: "en", url: env.url("/") }]);
      await page.goto(env.url("/settings"));
      await expect(page.locator('html[lang="en"]')).toHaveCount(1, { timeout: 20000 });
      await expect(page.getByRole("button", { name: UI.en.signOut }).first()).toBeVisible({ timeout: 15000 });
    }, { expect: "Settings in English, left-to-right" }).catch((e) => console.warn(`reset to English: ${e.message}`));
  }
});
