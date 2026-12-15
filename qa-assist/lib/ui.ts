import { readFileSync } from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import type { Page } from "@playwright/test";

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
