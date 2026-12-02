// Paragraph structure of a template-v2 text element (`paragraphs`).
//
// `paragraphs[i]` describes line i of the runs' text split on "\n". A line with
// `continues` is a soft line break inside the paragraph before it. When the
// counts differ (runs rewritten by code that does not know about paragraphs),
// callers ignore `paragraphs` and render the text as before.
//
// Kept free of renderer imports: servers/nextjs/lib/text-paragraphs.ts is a
// verbatim copy used by the export renderer. Change both together.

export type BulletNumber =
  | "arabic-period"
  | "arabic-paren"
  | "alpha-lower-period"
  | "alpha-upper-period"
  | "roman-lower-period"
  | "roman-upper-period";

export type ParagraphBullet = {
  char?: string | null;
  number?: BulletNumber | null;
  start_at?: number | null;
  color?: string | null;
  size?: number | null;
  font_family?: string | null;
};

export type TextParagraph = {
  alignment?: "left" | "center" | "right" | "justify" | null;
  indent?: number | null;
  first_line?: number | null;
  space_before?: number | null;
  space_after?: number | null;
  bullet?: ParagraphBullet | null;
  continues?: boolean | null;
};

type Run = Record<string, unknown>;

export type ParagraphBlock<T extends Run> = {
  paragraph: TextParagraph;
  /** Line indexes (into the split lines) this paragraph spans. */
  lineIndexes: number[];
  lines: T[][];
};

function isRecord(value: unknown): value is Record<string, unknown> {
  return !!value && typeof value === "object" && !Array.isArray(value);
}

function finite(value: unknown): number | null {
  return typeof value === "number" && Number.isFinite(value) ? value : null;
}

function isLatex(run: Run): boolean {
  return run.type === "latex";
}

/** Runs split at every "\n": one list of (non-empty or placeholder) runs per line. */
export function splitRunsIntoLines<T extends Run>(runs: T[]): T[][] {
  const lines: T[][] = [[]];
  for (const run of runs) {
    if (isLatex(run) || typeof run.text !== "string") {
      lines[lines.length - 1].push(run);
      continue;
    }
    const parts = run.text.split("\n");
    parts.forEach((part, index) => {
      if (index > 0) lines.push([]);
      // Keep empty pieces: an empty line still needs its run's font for height.
      lines[lines.length - 1].push({ ...run, text: part });
    });
  }
  return lines;
}

export function lineCount(runs: Run[]): number {
  let count = 1;
  for (const run of runs) {
    if (!isLatex(run) && typeof run.text === "string") {
      count += run.text.split("\n").length - 1;
    }
  }
  return count;
}

/** The element's paragraphs when they describe exactly its lines, else null. */
export function applicableParagraphs(value: unknown, lines: number): TextParagraph[] | null {
  if (!Array.isArray(value) || value.length === 0 || value.length !== lines) return null;
  if (!value.every(isRecord)) return null;
  return value as TextParagraph[];
}

export function paragraphBlocks<T extends Run>(
  lines: T[][],
  paragraphs: TextParagraph[],
): ParagraphBlock<T>[] {
  const blocks: ParagraphBlock<T>[] = [];
  lines.forEach((line, index) => {
    const paragraph = paragraphs[index] ?? {};
    const last = blocks[blocks.length - 1];
    if (paragraph.continues && last) {
      last.lines.push(line);
      last.lineIndexes.push(index);
    } else {
      blocks.push({ paragraph, lines: [line], lineIndexes: [index] });
    }
  });
  return blocks;
}

function roman(value: number): string {
  const table: Array<[number, string]> = [
    [1000, "m"], [900, "cm"], [500, "d"], [400, "cd"], [100, "c"], [90, "xc"],
    [50, "l"], [40, "xl"], [10, "x"], [9, "ix"], [5, "v"], [4, "iv"], [1, "i"],
  ];
  let rest = Math.max(1, Math.floor(value));
  let out = "";
  for (const [amount, letters] of table) {
    while (rest >= amount) {
      out += letters;
      rest -= amount;
    }
  }
  return out;
}

function alpha(value: number): string {
  let rest = Math.max(1, Math.floor(value));
  let out = "";
  while (rest > 0) {
    rest -= 1;
    out = String.fromCharCode(97 + (rest % 26)) + out;
    rest = Math.floor(rest / 26);
  }
  return out;
}

export function formatBulletNumber(kind: BulletNumber, value: number): string {
  switch (kind) {
    case "arabic-paren":
      return `${value})`;
    case "alpha-lower-period":
      return `${alpha(value)}.`;
    case "alpha-upper-period":
      return `${alpha(value).toUpperCase()}.`;
    case "roman-lower-period":
      return `${roman(value)}.`;
    case "roman-upper-period":
      return `${roman(value).toUpperCase()}.`;
    default:
      return `${value}.`;
  }
}

/** The marker text of each block: its glyph, its number in a run of numbered paragraphs, or null. */
export function bulletLabels(paragraphs: TextParagraph[]): Array<string | null> {
  let counter = 0;
  let previousKind: string | null = null;
  return paragraphs.map((paragraph) => {
    const bullet = isRecord(paragraph.bullet) ? paragraph.bullet : null;
    const kind = bullet?.number ?? null;
    if (kind) {
      const startAt = finite(bullet?.start_at) ?? 1;
      counter = kind === previousKind ? counter + 1 : startAt;
      previousKind = kind;
      return formatBulletNumber(kind, counter);
    }
    previousKind = null;
    const glyph = typeof bullet?.char === "string" ? bullet.char : "";
    return glyph ? glyph : null;
  });
}

function hasVisibleText(line: Run[]): boolean {
  return line.some((run) => isLatex(run) || (typeof run.text === "string" && run.text.length > 0));
}

export type ParagraphHtmlHelpers = {
  /** HTML for one run (already merged with the element font). */
  renderRun: (run: Run) => string;
  /** Inline style for a run's font (used for empty lines and bullets). */
  runFontStyle: (run: Run | undefined) => string;
  textAlign: (horizontal: string | null) => string;
  cssNumber: (value: number) => string;
  escapeHtml: (value: string) => string;
  escapeCssColor: (value: string) => string;
  escapeCssFont: (value: string) => string;
  /** Element-level horizontal alignment, used where a paragraph sets none. */
  horizontal: string | null;
};

function bulletHtml(
  label: string,
  bullet: ParagraphBullet,
  firstRun: Run | undefined,
  paragraph: TextParagraph,
  helpers: ParagraphHtmlHelpers,
): string {
  const firstLine = finite(paragraph.first_line) ?? 0;
  let style = helpers.runFontStyle(firstRun);
  const runFont = isRecord(firstRun?.font) ? firstRun.font : {};
  const size = finite(runFont.size);
  const relative = finite(bullet.size);
  if (size != null && relative != null) {
    style += `font-size:${helpers.cssNumber(size * relative)}px;`;
  }
  if (typeof bullet.color === "string" && bullet.color) {
    style += `color:${helpers.escapeCssColor(bullet.color)};`;
  }
  if (typeof bullet.font_family === "string" && bullet.font_family) {
    style += `font-family:${helpers.escapeCssFont(bullet.font_family)};`;
  }
  // A hanging indent gives the marker the space between the first line and
  // the text edge; otherwise the marker is followed by a small gap.
  const width = firstLine < 0 ? `min-width:${helpers.cssNumber(-firstLine)}px;` : "padding-right:0.4em;";
  return `<span style="${style}display:inline-block;${width}text-indent:0;white-space:pre;">${helpers.escapeHtml(label)}</span>`;
}

/**
 * Paragraph blocks as HTML, or null when the element has no applicable
 * paragraphs (the caller then renders its runs as before).
 */
export function renderParagraphsHtml(
  runs: Run[],
  paragraphsValue: unknown,
  helpers: ParagraphHtmlHelpers,
): string | null {
  const lines = splitRunsIntoLines(runs);
  const paragraphs = applicableParagraphs(paragraphsValue, lines.length);
  if (!paragraphs) return null;
  const blocks = paragraphBlocks(lines, paragraphs);
  const labels = bulletLabels(blocks.map((block) => block.paragraph));
  return blocks
    .map((block, index) => {
      const paragraph = block.paragraph;
      const align = helpers.textAlign(
        typeof paragraph.alignment === "string" ? paragraph.alignment : helpers.horizontal,
      );
      const indent = finite(paragraph.indent) ?? 0;
      const firstLine = finite(paragraph.first_line) ?? 0;
      const before = finite(paragraph.space_before) ?? 0;
      const after = finite(paragraph.space_after) ?? 0;
      // Padding, not margin: PowerPoint adds the space after one paragraph and
      // the space before the next, where adjacent margins would collapse.
      let style = `display:block;text-align:${align};`;
      if (before > 0) style += `padding-top:${helpers.cssNumber(before)}px;`;
      if (after > 0) style += `padding-bottom:${helpers.cssNumber(after)}px;`;
      if (indent !== 0) style += `padding-left:${helpers.cssNumber(indent)}px;`;
      if (firstLine !== 0) style += `text-indent:${helpers.cssNumber(firstLine)}px;`;
      const firstRun = block.lines[0]?.[0];
      const label = labels[index];
      const bullet =
        label && isRecord(paragraph.bullet) && hasVisibleText(block.lines[0] ?? [])
          ? bulletHtml(label, paragraph.bullet, firstRun, paragraph, helpers)
          : "";
      const body = block.lines
        .map((line) =>
          hasVisibleText(line)
            ? line.map((run) => helpers.renderRun(run)).join("")
            : // An empty line keeps the height of its font.
              `<span style="${helpers.runFontStyle(line[0])}">​</span>`,
        )
        .join("<br>");
      return `<div style="${style}">${bullet}${body}</div>`;
    })
    .join("");
}

/**
 * `paragraphs` after the whole element got a new horizontal alignment: per-paragraph
 * alignments are dropped so the element's applies everywhere. Other values pass through.
 */
export function paragraphsWithoutAlignment(value: unknown): unknown {
  if (!Array.isArray(value)) return value;
  return value.map((paragraph) => {
    if (!isRecord(paragraph) || !("alignment" in paragraph)) return paragraph;
    const rest = { ...paragraph };
    delete rest.alignment;
    return rest;
  });
}
