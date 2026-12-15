import { existsSync, mkdirSync, readFileSync, writeFileSync } from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

/** qa-assist/.state: JSON handed from the setup projects to the specs (gitignored). */
export const stateDir = path.join(path.dirname(fileURLToPath(import.meta.url)), "..", ".state");
/** Logged-in admin session written by tests/auth.setup.ts. */
export const storageStatePath = path.join(stateDir, "admin.json");

export function saveState(name: string, value: unknown) {
  mkdirSync(stateDir, { recursive: true });
  writeFileSync(path.join(stateDir, `${name}.json`), JSON.stringify(value, null, 2));
}

export function loadState<T>(name: string): T | null {
  const f = path.join(stateDir, `${name}.json`);
  return existsSync(f) ? (JSON.parse(readFileSync(f, "utf8")) as T) : null;
}

/** BaseDeck is what tests/deck.setup.ts stores as .state/base-deck.json. */
export type BaseDeck = { presentationId: string; path?: string };
