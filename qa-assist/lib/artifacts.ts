import { appendFileSync, mkdirSync, writeFileSync } from "node:fs";
import path from "node:path";
import type { APIRequestContext } from "@playwright/test";
import { download, exportPresentation, getPresentation } from "./api";
import { env } from "./env";

export type DeckMeta = {
  /** What the user asked for (the `content` field). */
  prompt: string;
  template: string;
  language?: string;
  mode: "standard" | "smart";
  /** Fixture file names when the deck was generated from documents. */
  sourceFiles?: string[];
  /** Proper nouns / facts the deck should mention (the judge checks prompt fit). */
  expectTerms?: string[];
};

export type RecordedDeck = { name: string; dir: string; presentationId: string; slideCount: number };

/**
 * Save slides.json, deck.pdf, deck.pptx and meta.json under <runDir>/decks/<name>/,
 * and append the deck to <runDir>/decks.jsonl. The judge and the agent work only
 * from these files. Exports don't call an LLM, so this costs time, not money.
 */
export async function recordDeck(
  api: APIRequestContext,
  name: string,
  presentationId: string,
  meta: DeckMeta,
): Promise<RecordedDeck> {
  if (!/^[\w.-]+$/.test(name)) throw new Error(`deck name must be a plain folder name: ${name}`);
  const dir = path.join(env.runDir, "decks", name);
  mkdirSync(dir, { recursive: true });
  const p = await getPresentation(api, presentationId);
  writeFileSync(path.join(dir, "slides.json"), JSON.stringify(p, null, 2));
  for (const fmt of ["pdf", "pptx"] as const) {
    const { path: exportPath } = await exportPresentation(api, presentationId, fmt);
    writeFileSync(path.join(dir, `deck.${fmt}`), await download(api, exportPath));
  }
  const entry = { name, presentationId, slideCount: p.slides.length, recordedAt: new Date().toISOString(), ...meta };
  writeFileSync(path.join(dir, "meta.json"), JSON.stringify(entry, null, 2));
  appendFileSync(path.join(env.runDir, "decks.jsonl"), JSON.stringify({ ...entry, dir }) + "\n");
  return { name, dir, presentationId, slideCount: p.slides.length };
}
