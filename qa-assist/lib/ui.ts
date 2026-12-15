import { mkdirSync, readFileSync } from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { expect, test as base, type Locator, type Page } from "@playwright/test";
import { env } from "./env";

/**
 * UI specs import `test` from here: after every test, passed or failed, it takes a masked
 * "final" snap. This replaces Playwright's `screenshot: "on"`, whose automatic screenshots
 * can't be masked and would show API keys on /settings (those inputs are type="text").
 */
export const test = base.extend<{ finalSnap: void }>({
  finalSnap: [
    async ({ page }, use, info) => {
      await use();
      if (info.status === "skipped" || page.isClosed()) return;
      await snap(page, info.status === info.expectedStatus ? "final" : "final-failed").catch(() => {});
    },
    { auto: true },
  ],
});
export { expect };

const messagesDir = path.join(path.dirname(fileURLToPath(import.meta.url)), "..", "..", "servers", "nextjs", "messages");

export type UiLocale = "en" | "de" | "ar";

/** UI strings from servers/nextjs/messages/<locale>.json, so specs follow copy changes. */
export function messages(locale: UiLocale): Record<string, any> {
  return JSON.parse(readFileSync(path.join(messagesDir, `${locale}.json`), "utf8"));
}

/**
 * Settings installs a beforeunload guard while no text provider is saved (free
 * runs have none). Playwright dismisses dialogs by default, which cancels the
 * reload or the post-logout redirect, so accept them.
 */
export function acceptBeforeUnload(page: Page) {
  page.on("dialog", (d) => void (d.type() === "beforeunload" ? d.accept() : d.dismiss()));
}

/** Folder-safe name. scripts/collect.mjs has the same function to match tests to screens/ folders. */
export const slug = (s: string) =>
  s.toLowerCase().normalize("NFKD").replace(/[^a-z0-9]+/g, "-").replace(/^-+|-+$/g, "").slice(0, 80) || "x";

const SECRET_WORDS = ["key", "token", "secret", "password"];
const SECRET_ATTRS = ["name", "id", "placeholder", "aria-label"];
/**
 * Password inputs, plus inputs whose name, id, placeholder or aria-label looks like a secret.
 * Inputs only: the /upload prompt textarea's placeholder mentions "key" and is useful evidence.
 */
export const SECRET_SELECTOR = [
  "input[type=password]",
  ...SECRET_ATTRS.flatMap((a) => SECRET_WORDS.map((w) => `input[${a}*="${w}" i]`)),
].join(", ");

/** Every element snap() paints over: SECRET_SELECTOR, plus fields whose <label> says key/token/secret/password. */
export function secretFields(page: Page): Locator {
  return page.locator(SECRET_SELECTOR).or(page.getByLabel(/key|token|secret|password/i));
}

const counters = new Map<string, number>();

/**
 * Evidence screenshot: full page, secrets masked, saved to
 * $QA_RUN_DIR/screens/<spec-file>/<test-slug>/NN-<label>.png and attached to the test.
 * Masking is the only protection (a PNG can't be scrubbed later), so with `requireMask`
 * (pages that show keys, e.g. /settings) the test fails when no secret field is found.
 */
export async function snap(page: Page, label: string, opts: { requireMask?: boolean } = {}) {
  const info = test.info();
  const mask = secretFields(page);
  if (opts.requireMask) {
    await expect
      .poll(() => mask.count(), { message: `snap "${label}": no key/password field to mask; refusing to screenshot` })
      .toBeGreaterThan(0);
  }
  const n = (counters.get(info.testId) ?? 0) + 1;
  counters.set(info.testId, n);
  const spec = path.basename(info.file).replace(/\.spec\.ts$/, "");
  const dir = path.join(env.runDir, "screens", spec, slug(info.title));
  mkdirSync(dir, { recursive: true });
  const file = path.join(dir, `${String(n).padStart(2, "0")}-${slug(label)}.png`);
  await page.screenshot({ path: file, fullPage: true, mask: [mask], animations: "disabled" });
  await info.attach(`${String(n).padStart(2, "0")} ${label}`, { path: file, contentType: "image/png" });
  return file;
}
