import type { LocalFontOption } from "@/components/slide-editor/text/local-fonts";

import type { FontItem } from "../types";

/** Kinds of font, named like the bundled /vendor/fonts/<kind>/ folders. */
export type FontKind =
  | "sans_serif"
  | "serif"
  | "slab_serif"
  | "monospace"
  | "handwritten"
  | "script"
  | "display";

// Neutral, readable defaults per kind. Sans is the default for fonts whose
// kind cannot be told from the name.
const DEFAULT_FALLBACK_FAMILY: Record<FontKind, string> = {
  sans_serif: "Roboto",
  serif: "Source Serif 4",
  slab_serif: "Roboto Slab",
  monospace: "Roboto Mono",
  handwritten: "Caveat",
  script: "Dancing Script",
  display: "Roboto",
};

const MONOSPACE_PATTERN =
  /\b(?:mono(?:space|spaced)?|code|courier|consol(?:as|e)|menlo|monaco|typewriter|terminal)\b|mono$/i;
const SCRIPT_PATTERN =
  /\b(?:script|cursive|calligraph\w*|brush|signature|vibes|allura|pinyon)\b/i;
const HANDWRITTEN_PATTERN =
  /\b(?:hand(?:writ\w*|written)?|marker|pen|chalk|comic|crayon|doodle|sketch\w*|scribble|kids?|bradley|segoe print|ink ?free)\b/i;
const SLAB_PATTERN = /\b(?:slab|rockwell|clarendon|egyptienne|memphis)\b/i;
const SERIF_PATTERN =
  /\b(?:serif|times|roman|georgia|garamond|cambria|caladea|constantia|baskerville|bodoni|didot|caslon|palatino|antiqua|bookman|schoolbook|minion|sabon|bembo|goudy|perpetua|cheltenham|charter|century|playfair|merriweather|lora|tinos|cardo|cormorant|spectral|vollkorn|newsreader|crimson|old ?style)\b/i;
const SANS_PATTERN = /\bsans\b|\bgothic\b|\bgrotesk\b|\bgrotesque\b/i;

export function fontKindFromName(name: string | null | undefined): FontKind {
  const value = (name ?? "").replace(/[_-]+/g, " ").trim();
  if (!value) return "sans_serif";
  if (MONOSPACE_PATTERN.test(value)) return "monospace";
  if (SCRIPT_PATTERN.test(value)) return "script";
  if (HANDWRITTEN_PATTERN.test(value)) return "handwritten";
  if (SLAB_PATTERN.test(value)) return "slab_serif";
  // "Sans Serif" and "Century Gothic" are sans even though they contain a
  // serif keyword.
  if (SANS_PATTERN.test(value)) return "sans_serif";
  if (SERIF_PATTERN.test(value)) return "serif";
  return "sans_serif";
}

export function fontKindOfOption(option: LocalFontOption): FontKind | null {
  const match = option.sourceUrl.match(/\/vendor\/fonts\/([^/]+)\//);
  return (match?.[1] as FontKind | undefined) ?? null;
}

function fontKey(family: string): string {
  return family.trim().toLowerCase();
}

/**
 * Preselect a fallback for a missing font: the same family when it is
 * bundled, otherwise a neutral font of the same kind (sans for sans, serif
 * for serif, mono for mono, handwriting for handwriting).
 */
export function preferredFallbackFont(
  font: FontItem,
  localFontOptions: LocalFontOption[],
): LocalFontOption | null {
  if (localFontOptions.length === 0) return null;

  const byFamily = new Map(
    localFontOptions.map((option) => [fontKey(option.family), option]),
  );
  const candidates = [font.family_name, font.original_name];
  for (const candidate of candidates) {
    if (!candidate) continue;
    const option = byFamily.get(fontKey(candidate));
    if (option) return option;
  }

  const kind = fontKindFromName(
    font.family_name || font.original_name || font.name,
  );
  const preferred =
    byFamily.get(fontKey(DEFAULT_FALLBACK_FAMILY[kind])) ??
    localFontOptions.find((option) => fontKindOfOption(option) === kind) ??
    byFamily.get(fontKey(DEFAULT_FALLBACK_FAMILY.sans_serif)) ??
    localFontOptions.find(
      (option) => fontKindOfOption(option) === "sans_serif",
    );
  return preferred ?? localFontOptions[0] ?? null;
}
