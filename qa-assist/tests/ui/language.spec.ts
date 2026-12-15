import type { Page } from "@playwright/test";
import { acceptBeforeUnload, expect, messages, snap, test, type UiLocale } from "../../lib/ui";

// Labels come from i18n/config.ts SUPPORTED_LOCALES; strings from messages/<locale>.json.
const LOCALES: { code: UiLocale; label: string; dir: "ltr" | "rtl" }[] = [
  { code: "de", label: "Deutsch", dir: "ltr" },
  { code: "ar", label: "العربية", dir: "rtl" },
  { code: "en", label: "English", dir: "ltr" },
];

/** Settings > Preferences, in whatever language the page is in now. */
async function openPreferences(page: Page, current: UiLocale) {
  await page.getByRole("button", { name: messages(current).settings.preferences }).click();
  return page.locator('section[aria-labelledby="locale-heading"]').getByRole("combobox");
}

async function expectLocale(page: Page, code: UiLocale, dir: "ltr" | "rtl") {
  const html = page.locator("html");
  await expect(html).toHaveAttribute("lang", code);
  await expect(html).toHaveAttribute("dir", dir);
  // Translated copy, not just the attribute: the sidebar's sign-out entry.
  await expect(page.getByRole("button", { name: messages(code).settings.signOut }).first()).toBeVisible();
  const cookie = (await page.context().cookies()).find((c) => c.name === "NEXT_LOCALE");
  expect(cookie?.value, "NEXT_LOCALE cookie").toBe(code);
}

// Each test gets a fresh context from the stored admin session, so the locale
// cookie set here never leaks into other specs.
test("UI language en -> de -> ar (RTL) -> en, each survives reload", async ({ page }) => {
  acceptBeforeUnload(page);
  await page.goto("/settings");
  await expect(page.locator("html")).toHaveAttribute("lang", "en");
  await expect(page.locator("html")).toHaveAttribute("dir", "ltr");
  await openPreferences(page, "en");
  await snap(page, "en");

  let current: UiLocale = "en";
  for (const { code, label, dir } of LOCALES) {
    const select = await openPreferences(page, current);
    await select.click();
    await page.getByRole("option", { name: label, exact: true }).click();
    await expectLocale(page, code, dir);

    await page.reload();
    await expectLocale(page, code, dir);
    current = code;
    await expect(await openPreferences(page, current)).toHaveText(label);
    await snap(page, code === "en" ? "back to en" : dir === "rtl" ? `${code} rtl` : code);
  }
});
