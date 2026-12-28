/**
 * Export-only HTML normalization for AI-generated (v1) smart slides.
 *
 * The bundled PPTX exporter always rasterizes `<table>` elements: the open
 * source build forces `quality: "low"`, and low quality screenshots every
 * table. Plain elements styled with the CSS table display model
 * (`display:table` / `table-row` / `table-cell`), by contrast, survive as
 * native shapes with editable text, while the browser still lays them out with
 * the exact same column sizing a real table gets.
 *
 * This module rewrites simple tables into that div-based table markup right
 * before the export page renders the slide, so v1 tables stop landing in the
 * deck as bitmaps. Only tables that are safe to rewrite are touched; anything
 * unusual (colspan/rowspan, nested tables, legacy presentational attributes,
 * Tailwind `divide-*` utilities that rely on table child selectors, ...) is
 * left exactly as it was, which keeps the previous (screenshot) behaviour for
 * those cases.
 */

type HtmlAttribute = { name: string; value: string | null };

type HtmlElement = {
  tag: string;
  attributes: HtmlAttribute[];
  inner: string;
};

type ParsedTag = {
  tag: string;
  attributes: HtmlAttribute[];
  contentStart: number;
  tagEnd: number;
  selfClosing: boolean;
};

type HtmlChild = { element: HtmlElement } | { text: string };

const SECTION_TAGS = new Set(["thead", "tbody", "tfoot", "tr"]);
const ROW_TAGS = new Set(["tr"]);
const CELL_TAGS = new Set(["td", "th"]);

const TABLE_ALLOWED_ATTRIBUTES =
  /^(?:class|style|id|dir|title|role|lang|bgcolor|aria-[\w-]+|data-[\w-]+)$/i;
const ROW_ALLOWED_ATTRIBUTES =
  /^(?:class|style|align|valign|bgcolor|aria-[\w-]+|data-[\w-]+)$/i;
const CELL_ALLOWED_ATTRIBUTES =
  /^(?:class|style|id|dir|title|role|lang|scope|align|valign|bgcolor|aria-[\w-]+|data-[\w-]+)$/i;

/** Attributes that are translated into the row's inline style and dropped. */
const LEGACY_ROW_ATTRIBUTES = new Set(["align", "valign", "bgcolor"]);

/** Attributes that are translated into the cell's inline style and dropped. */
const LEGACY_CELL_ATTRIBUTES = new Set(["align", "valign", "bgcolor", "scope"]);

const TABLE_ELEMENT_STYLE = /\b(?:table|thead|tbody|tfoot|tr|td|th)\b/i;

/**
 * Rewrites export-safe `<table>` markup into div-based table markup. Returns the
 * untouched when nothing can be rewritten safely.
 */
export function normalizeSmartSlideHtmlForExport(html: string): string {
  if (!html || !/<table[\s/>]/i.test(html)) return html;
  // A `<style>` block that styles table elements would stop matching once the
  // table becomes a stack of divs, so leave the whole document alone.
  if (documentHasTableElementStyles(html)) return html;
  return rewriteTables(html);
}

function documentHasTableElementStyles(html: string): boolean {
  const pattern = /<style\b[^>]*>([\s\S]*?)<\/style\s*>/gi;
  let match: RegExpExecArray | null;
  while ((match = pattern.exec(html)) !== null) {
    if (TABLE_ELEMENT_STYLE.test(match[1])) return true;
  }
  return false;
}

function rewriteTables(html: string): string {
  const output: string[] = [];
  let index = 0;

  while (index < html.length) {
    const nextTag = html.indexOf("<", index);
    if (nextTag < 0) {
      output.push(html.slice(index));
      break;
    }
    output.push(html.slice(index, nextTag));

    if (html.startsWith("<!--", nextTag)) {
      const commentEnd = html.indexOf("-->", nextTag + 4);
      if (commentEnd < 0) {
        output.push(html.slice(nextTag));
        break;
      }
      output.push(html.slice(nextTag, commentEnd + 3));
      index = commentEnd + 3;
      continue;
    }

    if (
      html[nextTag + 1] === "/" ||
      html.startsWith("<!", nextTag) ||
      html.startsWith("<?", nextTag)
    ) {
      const declarationEnd = html.indexOf(">", nextTag);
      if (declarationEnd < 0) {
        output.push(html.slice(nextTag));
        break;
      }
      output.push(html.slice(nextTag, declarationEnd + 1));
      index = declarationEnd + 1;
      continue;
    }

    const tag = readTagAt(html, nextTag);
    if (!tag) {
      output.push(html.slice(nextTag, nextTag + 1));
      index = nextTag + 1;
      continue;
    }

    if (tag.tag === "script" || tag.tag === "style") {
      const close = findCloseTag(html, tag.tag, tag.contentStart);
      const closeEnd = close < 0 ? -1 : html.indexOf(">", close);
      if (closeEnd < 0) {
        output.push(html.slice(nextTag));
        break;
      }
      output.push(html.slice(nextTag, closeEnd + 1));
      index = closeEnd + 1;
      continue;
    }

    if (tag.tag === "table" && !tag.selfClosing) {
      const close = findCloseTag(html, "table", tag.contentStart);
      const closeEnd = close < 0 ? -1 : html.indexOf(">", close);
      if (closeEnd < 0) {
        output.push(html.slice(nextTag));
        break;
      }
      const original = html.slice(nextTag, closeEnd + 1);
      const converted = convertTable(
        tag.attributes,
        html.slice(tag.contentStart, close)
      );
      output.push(converted ?? original);
      index = closeEnd + 1;
      continue;
    }

    output.push(html.slice(nextTag, tag.tagEnd + 1));
    index = tag.tagEnd + 1;
  }

  return output.join("");
}

function convertTable(attributes: HtmlAttribute[], inner: string): string | null {
  if (!attributes.every((attribute) => TABLE_ALLOWED_ATTRIBUTES.test(attribute.name))) {
    return null;
  }
  if (hasTableChildSelectorUtility(attributeValue(attributes, "class"))) return null;

  const rows: HtmlElement[] = [];
  const tableChildren = parseChildren(inner, SECTION_TAGS);
  if (!tableChildren) return null;

  for (const child of tableChildren) {
    if ("text" in child) {
      if (child.text.trim()) return null;
      continue;
    }
    if (child.element.tag === "tr") {
      rows.push(child.element);
      continue;
    }
    if (child.element.attributes.length) return null;
    const sectionRows = parseChildren(child.element.inner, ROW_TAGS);
    if (!sectionRows) return null;
    for (const sectionRow of sectionRows) {
      if ("text" in sectionRow) {
        if (sectionRow.text.trim()) return null;
        continue;
      }
      rows.push(sectionRow.element);
    }
  }
  if (!rows.length) return null;

  const tableRows: Array<{ attributes: HtmlAttribute[]; cells: HtmlElement[] }> = [];
  for (const row of rows) {
    if (!row.attributes.every((attribute) => ROW_ALLOWED_ATTRIBUTES.test(attribute.name))) {
      return null;
    }
    if (hasTableChildSelectorUtility(attributeValue(row.attributes, "class"))) return null;
    const rowChildren = parseChildren(row.inner, CELL_TAGS);
    if (!rowChildren) return null;
    const cells: HtmlElement[] = [];
    for (const rowChild of rowChildren) {
      if ("text" in rowChild) {
        if (rowChild.text.trim()) return null;
        continue;
      }
      cells.push(rowChild.element);
    }
    if (!cells.length) return null;
    tableRows.push({ attributes: row.attributes, cells });
  }

  const columnCount = tableRows[0].cells.length;
  if (tableRows.some((row) => row.cells.length !== columnCount)) return null;

  const rowMarkup: string[] = [];
  for (const row of tableRows) {
    const rowClass = attributeValue(row.attributes, "class");
    const rowStyle = attributeValue(row.attributes, "style");
    const cellMarkup: string[] = [];

    for (const cell of row.cells) {
      if (!cell.attributes.every((attribute) => CELL_ALLOWED_ATTRIBUTES.test(attribute.name))) {
        return null;
      }
      if (/<(?:table|tr|td|th)[\s/>]/i.test(cell.inner)) return null;

      const isHeader = cell.tag === "th";
      const cellClass = attributeValue(cell.attributes, "class");
      const cellStyle = attributeValue(cell.attributes, "style");

      const verticalAlign =
        legacyValue(cell.attributes, "valign") ??
        tailwindVerticalAlign(cellClass) ??
        legacyValue(row.attributes, "valign") ??
        tailwindVerticalAlign(rowClass) ??
        "middle";

      const headerDefaults: string[] = [];
      if (isHeader && !hasExplicitTextAlign(rowClass, rowStyle, cellClass, cellStyle)) {
        headerDefaults.push("text-align:center;");
      }
      if (isHeader && !hasExplicitFontWeight(rowClass, rowStyle, cellClass, cellStyle)) {
        headerDefaults.push("font-weight:700;");
      }

      // The cell stays a real table cell box (as a div) so the browser keeps
      // the exact column sizing the <table> had, while the PPTX exporter only
      // sees a plain element and emits native shapes and text.
      const style = joinStyleDeclarations(
        legacyDeclaration(cell.attributes, "bgcolor", "background-color"),
        legacyDeclaration(cell.attributes, "align", "text-align"),
        cellStyle,
        ...headerDefaults,
        `display:table-cell;vertical-align:${verticalAlign};`
      );

      cellMarkup.push(
        `<div${serializeAttributes(
          buildAttributes(cell.attributes, {
            className: cellClass,
            style: style || null,
            drop: LEGACY_CELL_ATTRIBUTES,
          })
        )}>${cell.inner}</div>`
      );
    }

    rowMarkup.push(
      `<div${serializeAttributes(
        buildAttributes(row.attributes, {
          className: rowClass,
          style: joinStyleDeclarations(
            legacyDeclaration(row.attributes, "bgcolor", "background-color"),
            legacyDeclaration(row.attributes, "align", "text-align"),
            rowStyle,
            "display:table-row;"
          ),
          drop: LEGACY_ROW_ATTRIBUTES,
        })
      )}>${cellMarkup.join("")}</div>`
    );
  }

  const containerStyle = joinStyleDeclarations(
    legacyDeclaration(attributes, "bgcolor", "background-color"),
    attributeValue(attributes, "style"),
    "display:table;"
  );
  const containerAttributes = buildAttributes(attributes, {
    className: attributeValue(attributes, "class"),
    style: containerStyle,
    drop: new Set<string>(["bgcolor"]),
  });

  return `<div${serializeAttributes(containerAttributes)}>${rowMarkup.join("")}</div>`;
}

function parseChildren(html: string, allowedTags: Set<string>): HtmlChild[] | null {
  const children: HtmlChild[] = [];
  let index = 0;

  while (index < html.length) {
    const nextTag = html.indexOf("<", index);
    if (nextTag < 0) {
      children.push({ text: html.slice(index) });
      break;
    }
    if (nextTag > index) children.push({ text: html.slice(index, nextTag) });

    if (html.startsWith("<!--", nextTag)) {
      const commentEnd = html.indexOf("-->", nextTag + 4);
      if (commentEnd < 0) return null;
      index = commentEnd + 3;
      continue;
    }
    if (html.startsWith("<!", nextTag) || html.startsWith("<?", nextTag)) return null;
    if (html[nextTag + 1] === "/") return null;

    const tag = readTagAt(html, nextTag);
    if (!tag || tag.selfClosing) return null;
    if (!allowedTags.has(tag.tag)) return null;

    const close = findCloseTag(html, tag.tag, tag.contentStart);
    const closeEnd = close < 0 ? -1 : html.indexOf(">", close);
    if (closeEnd < 0) return null;

    children.push({
      element: {
        tag: tag.tag,
        attributes: tag.attributes,
        inner: html.slice(tag.contentStart, close),
      },
    });
    index = closeEnd + 1;
  }

  return children;
}

function readTagAt(html: string, start: number): ParsedTag | null {
  if (html[start] !== "<") return null;
  const nameMatch = /^<([a-zA-Z][\w:-]*)/.exec(html.slice(start));
  if (!nameMatch) return null;

  let quote: string | null = null;
  let tagEnd = -1;
  for (let index = start + 1; index < html.length; index += 1) {
    const char = html[index];
    if (quote) {
      if (char === quote) quote = null;
      continue;
    }
    if (char === '"' || char === "'") {
      quote = char;
      continue;
    }
    if (char === ">") {
      tagEnd = index;
      break;
    }
  }
  if (tagEnd < 0) return null;

  const rawAttributes = html.slice(start + 1 + nameMatch[1].length, tagEnd);
  const trimmedAttributes = rawAttributes.trimEnd();
  const selfClosing = trimmedAttributes.endsWith("/");
  const attributes = parseAttributes(
    selfClosing ? trimmedAttributes.slice(0, -1) : rawAttributes
  );
  if (!attributes) return null;

  return {
    tag: nameMatch[1].toLowerCase(),
    attributes,
    contentStart: tagEnd + 1,
    tagEnd,
    selfClosing,
  };
}

function parseAttributes(source: string): HtmlAttribute[] | null {
  const attributes: HtmlAttribute[] = [];
  let index = 0;

  while (index < source.length) {
    while (index < source.length && /\s/.test(source[index])) index += 1;
    if (index >= source.length) break;
    if (source[index] === "/") {
      index += 1;
      continue;
    }

    const nameMatch = /^[^\s=/>]+/.exec(source.slice(index));
    if (!nameMatch) return null;
    const name = nameMatch[0];
    index += name.length;
    while (index < source.length && /\s/.test(source[index])) index += 1;

    if (source[index] !== "=") {
      attributes.push({ name, value: null });
      continue;
    }

    index += 1;
    while (index < source.length && /\s/.test(source[index])) index += 1;
    const quote = source[index];
    if (quote === '"' || quote === "'") {
      const valueEnd = source.indexOf(quote, index + 1);
      if (valueEnd < 0) return null;
      attributes.push({ name, value: source.slice(index + 1, valueEnd) });
      index = valueEnd + 1;
      continue;
    }

    const unquoted = /^[^\s>]*/.exec(source.slice(index));
    const value = unquoted ? unquoted[0] : "";
    attributes.push({ name, value });
    index += value.length;
  }

  return attributes;
}

/** Finds the closing tag that matches an already opened tag, nesting aware. */
function findCloseTag(html: string, tag: string, from: number): number {
  const openPattern = new RegExp(`<${tag}(?=[\\s/>])`, "gi");
  const closePattern = new RegExp(`</${tag}\\s*>`, "gi");
  let depth = 1;
  let cursor = from;

  while (cursor < html.length) {
    openPattern.lastIndex = cursor;
    closePattern.lastIndex = cursor;
    const nextOpen = openPattern.exec(html);
    const nextClose = closePattern.exec(html);
    if (!nextClose) return -1;
    if (nextOpen && nextOpen.index < nextClose.index) {
      depth += 1;
      cursor = nextOpen.index + 1;
      continue;
    }
    depth -= 1;
    if (depth === 0) return nextClose.index;
    cursor = nextClose.index + 1;
  }

  return -1;
}

function attributeValue(attributes: HtmlAttribute[], name: string): string | null {
  const match = attributes.find(
    (attribute) => attribute.name.toLowerCase() === name.toLowerCase()
  );
  return match?.value ?? null;
}

function legacyValue(attributes: HtmlAttribute[], name: string): string | null {
  const value = attributeValue(attributes, name);
  return value && value.trim() ? value.trim().toLowerCase() : null;
}

function legacyDeclaration(
  attributes: HtmlAttribute[],
  name: string,
  property: string
): string {
  const value = attributeValue(attributes, name);
  if (!value || !value.trim()) return "";
  return `${property}:${value.trim()};`;
}

function hasTableChildSelectorUtility(className: string | null): boolean {
  if (!className) return false;
  // Tailwind's `divide-*`/`space-*` utilities style siblings through child
  // selectors that a div-based table no longer matches the same way.
  return /(?:^|\s)(?:divide-|space-[xy]-)/.test(className);
}

function hasExplicitTextAlign(...values: Array<string | null>): boolean {
  return values.some((value) =>
    value
      ? /text-align\s*:|(?:^|\s)text-(?:left|center|right|start|end|justify)(?=\s|$)/.test(
          value
        )
      : false
  );
}

function hasExplicitFontWeight(...values: Array<string | null>): boolean {
  return values.some((value) =>
    value
      ? /font-weight\s*:|(?:^|\s)font-(?:thin|extralight|light|normal|medium|semibold|bold|extrabold|black)(?=\s|$)/.test(
          value
        )
      : false
  );
}

function tailwindVerticalAlign(className: string | null): string | null {
  if (!className) return null;
  const match =
    /(?:^|\s)align-(top|middle|bottom|baseline|text-top|text-bottom)(?=\s|$)/.exec(className);
  return match ? match[1] : null;
}

function joinStyleDeclarations(...parts: Array<string | null | undefined>): string {
  return parts
    .map((part) => (part ?? "").trim())
    .filter(Boolean)
    .map((part) => (part.endsWith(";") ? part : `${part};`))
    .join("");
}

function buildAttributes(
  source: HtmlAttribute[],
  options: { className: string | null; style: string | null; drop: Set<string> }
): HtmlAttribute[] {
  const result: HtmlAttribute[] = [];
  let sawClass = false;
  let sawStyle = false;

  for (const attribute of source) {
    const name = attribute.name.toLowerCase();
    if (options.drop.has(name)) continue;
    if (name === "class") {
      sawClass = true;
      if (options.className) result.push({ name: attribute.name, value: options.className });
      continue;
    }
    if (name === "style") {
      sawStyle = true;
      if (options.style) result.push({ name: attribute.name, value: options.style });
      continue;
    }
    result.push(attribute);
  }

  if (!sawClass && options.className) {
    result.push({ name: "class", value: options.className });
  }
  if (!sawStyle && options.style) {
    result.push({ name: "style", value: options.style });
  }

  return result;
}

function serializeAttributes(attributes: HtmlAttribute[]): string {
  return attributes
    .map((attribute) => {
      if (attribute.value == null) return ` ${attribute.name}`;
      const value = attribute.value.includes('"')
        ? attribute.value.replaceAll('"', "&quot;")
        : attribute.value;
      return ` ${attribute.name}="${value}"`;
    })
    .join("");
}
