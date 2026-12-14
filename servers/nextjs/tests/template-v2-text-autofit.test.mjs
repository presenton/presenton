import assert from "node:assert/strict";
import { mkdtemp, rm } from "node:fs/promises";
import { tmpdir } from "node:os";
import path from "node:path";
import test from "node:test";
import { pathToFileURL } from "node:url";

import { build } from "esbuild";

// Deterministic canvas stand-in: every glyph is 0.68em wide.
const GLYPH_EM = 0.68;

let renderer;
let autofit;
let editorText;
let temporaryDirectory;

async function bundle(entry, name) {
  const outfile = path.join(temporaryDirectory, `${name}.mjs`);
  await build({
    entryPoints: [path.resolve(entry)],
    outfile,
    bundle: true,
    platform: "node",
    format: "esm",
    tsconfig: path.resolve("tsconfig.json"),
    logLevel: "silent",
  });
  return import(`${pathToFileURL(outfile).href}?cache=${Date.now()}`);
}

test.before(async () => {
  temporaryDirectory = await mkdtemp(
    path.join(tmpdir(), "presenton-text-autofit-"),
  );
  renderer = await bundle("lib/template-v2-json-to-html.ts", "renderer");
  autofit = await bundle(
    "components/slide-editor/text/text-autofit.ts",
    "autofit",
  );
  editorText = await bundle(
    "components/slide-editor/text/template-v2-text.ts",
    "editor-text",
  );

  globalThis.document = {
    createElement() {
      return {
        getContext() {
          return {
            font: "",
            measureText(text) {
              const size = Number.parseFloat(/([\d.]+)px/.exec(this.font)?.[1]);
              return { width: Array.from(text).length * size * GLYPH_EM };
            },
          };
        },
      };
    },
  };
});

test.after(async () => {
  delete globalThis.document;
  if (temporaryDirectory) {
    await rm(temporaryDirectory, { recursive: true, force: true });
  }
});

// Dynamic `card_heading`: 7 characters (= max_length) in a 219px box.
const compareHeading = {
  type: "text",
  name: "card_heading",
  position: { x: 38.72, y: 26 },
  size: { width: 219.14, height: 66.71 },
  font: {
    size: 49.78,
    family: "Montserrat",
    color: "#FD7536",
    line_height: 1.4,
    letter_spacing: -0.5,
  },
  alignment: { horizontal: "center", vertical: "top" },
  text: "Compare",
};

// Momentum `section_title`: 12 characters (= max_length) in a 450px box.
const sectionTitle = {
  type: "text",
  name: "section_title",
  position: { x: 0, y: 0 },
  size: { width: 450.46, height: 90 },
  font: {
    size: 88.88,
    family: "Lato Heavy",
    bold: true,
    line_height: 0.9,
    letter_spacing: -5.95,
  },
  alignment: { horizontal: "left", vertical: "top" },
  text: "Match to Use",
};

function scriptBodies(html) {
  return Array.from(
    html.matchAll(/<script\b[^>]*>([\s\S]*?)<\/script[^>]*>/gi),
    (match) => match[1],
  );
}

test("HTML converter marks text boxes for autofit with content as the first child", () => {
  const html = renderer.templateV2UiToHtmlFragment({
    elements: [
      compareHeading,
      {
        type: "text-list",
        size: { width: 200, height: 100 },
        items: ["One", "Two"],
      },
    ],
  });

  const boxes = html.match(/<div data-presenton-text-autofit="true"[^>]*>/g) ?? [];
  assert.equal(boxes.length, 1, "only text elements are autofit");
  assert.match(boxes[0], /width:219\.14px;height:66\.71px;/);
  assert.match(boxes[0], /font-size:49\.78px;/);
  assert.match(
    html,
    /<div data-presenton-text-autofit="true"[^>]*><span style="display:block;width:100%"><span style="[^"]*font-size:49\.78px;[^"]*">Compare<\/span><\/span><\/div>/,
  );
  // Without the fitter the static markup still never overflows sideways.
  assert.match(boxes[0], /overflow-wrap:anywhere;/);
  // Fragments are fitted by the React preview, not by an inline script.
  assert.equal(scriptBodies(html).length, 0);
});

test("standalone HTML inlines the shared fitter as a valid script", () => {
  const html = renderer.templateV2UiToHtml({ elements: [sectionTitle] });
  const scripts = scriptBodies(html);
  const fitScript = scripts.find((body) =>
    body.includes("data-presenton-text-autofit"),
  );
  assert.ok(fitScript, "autofit script is present");
  assert.doesNotThrow(() => new Function(fitScript));
  assert.match(fitScript, /document\.fonts\.ready\.then\(fit\)/);

  const withoutText = renderer.templateV2UiToHtml({
    elements: [{ type: "vector", points: [{ x: 0, y: 0 }, { x: 10, y: 10 }] }],
  });
  assert.ok(
    !scriptBodies(withoutText).some((body) =>
      body.includes("data-presenton-text-autofit"),
    ),
  );
});

test("height rule keeps single lines and shrinks wrapped overflow", () => {
  const { templateV2TextHeightFits: fits } = autofit;
  // Dynamic primary_title on one line: 80px line in a 79.47px box.
  assert.equal(fits(80, 79.47, 80), true);
  // The same title wrapped to two lines overlaps the next element.
  assert.equal(fits(160, 79.47, 80), false);
  // Wrapped text within a quarter line of the box is rounding, not overflow.
  assert.equal(fits(118, 100, 80), true);
  assert.equal(fits(121, 100, 80), false);
  // Unsized boxes never shrink.
  assert.equal(fits(500, 0, 80), true);
});

test("scale search returns the largest scale that fits and avoids mid-word breaks", () => {
  const { findTemplateV2TextAutofitScale: findScale } = autofit;
  assert.equal(
    findScale(() => ({ wordsFit: true, heightFits: true })),
    1,
  );

  // A word 240px wide in a 219px box.
  const wordScale = findScale((scale) => ({
    wordsFit: 240 * scale <= 219,
    heightFits: true,
  }));
  assert.ok(wordScale <= 219 / 240, `${wordScale} keeps the word whole`);
  assert.ok(wordScale > 219 / 240 - 0.01, `${wordScale} is not over-shrunk`);

  // Height can never fit, but the word can: keep the word whole.
  const heightless = findScale((scale) => ({
    wordsFit: 400 * scale <= 219,
    heightFits: false,
  }));
  assert.ok(heightless <= 219 / 400 && heightless > 219 / 400 - 0.01);

  // Nothing fits: fall back to the minimum scale.
  assert.equal(
    findScale(() => ({ wordsFit: false, heightFits: false })),
    0.35,
  );
});

class FakeStyle {
  constructor(values = {}) {
    Object.assign(this, values);
  }
}

class FakeElement {
  constructor(style = {}, children = []) {
    this.style = new FakeStyle(style);
    this.dataset = {};
    this.attributes = new Map();
    this.children = children;
  }
  get firstElementChild() {
    return this.children[0] ?? null;
  }
  querySelectorAll(selector) {
    const all = this.children.flatMap((child) => [
      child,
      ...child.querySelectorAll("*"),
    ]);
    if (selector === "*") return all;
    if (selector === "[data-presenton-text-autofit]") {
      return all.filter((element) => element.autofitBox);
    }
    return [];
  }
  setAttribute(name, value) {
    this.attributes.set(name, String(value));
  }
  removeAttribute(name) {
    this.attributes.delete(name);
  }
}

// One text box laid out by a tiny wrapping model: `words` share one font size.
function fakeTextBox({ words, width, height, fontSize, lineHeight }) {
  const run = new FakeElement({ fontSize: `${fontSize}px` });
  const content = new FakeElement({}, [run]);
  const box = new FakeElement({ fontSize: `${fontSize}px` }, [content]);
  box.autofitBox = true;
  const size = () => Number.parseFloat(run.style.fontSize);
  const wordWidth = (word) => word.length * size() * GLYPH_EM;
  // The fitter narrows the content box while it measures shrunk text.
  const layoutWidth = () =>
    /px$/.test(content.style.width ?? "")
      ? Number.parseFloat(content.style.width)
      : width;
  const lineCount = () => {
    if (content.style.whiteSpace === "nowrap") return 1;
    let lines = 1;
    let used = 0;
    for (const word of words) {
      const next = used === 0 ? wordWidth(word) : used + size() * GLYPH_EM + wordWidth(word);
      if (used > 0 && next > layoutWidth()) {
        lines += 1;
        used = wordWidth(word);
      } else {
        used = next;
      }
    }
    return lines;
  };
  Object.defineProperties(content, {
    clientWidth: { get: () => layoutWidth() },
    scrollWidth: {
      get: () => Math.max(layoutWidth(), ...words.map(wordWidth)),
    },
    offsetHeight: { get: () => lineCount() * size() * lineHeight },
  });
  Object.defineProperty(box, "clientHeight", { get: () => height });
  const root = new FakeElement({}, [box]);
  return { root, box, run, content };
}

test("DOM fitter shrinks inline font sizes until the box fits, idempotently", () => {
  // "Match to Use" at 88.88px wraps to two lines in a 450px x 90px box.
  const { root, box, run, content } = fakeTextBox({
    words: ["Match", "to", "Use"],
    width: 450.46,
    height: 90,
    fontSize: 88.88,
    lineHeight: 0.9,
  });

  assert.equal(autofit.fitTemplateV2HtmlText(root), 1);
  const fittedSize = Number.parseFloat(run.style.fontSize);
  assert.ok(fittedSize < 88.88, `${fittedSize}px is smaller`);
  // The fitted layout stays inside the box: no word wider than the box and
  // the wrapped lines within the height rule.
  assert.ok(content.scrollWidth <= content.clientWidth);
  assert.ok(
    autofit.templateV2TextHeightFits(content.offsetHeight, 90, fittedSize * 0.9),
  );
  // In this model two lines fit from ~0.64 scale and one line from ~0.61, so
  // the search keeps the larger two-line size rather than over-shrinking.
  assert.ok(fittedSize > 88.88 * 0.63, `${fittedSize}px is not over-shrunk`);
  assert.equal(box.style.fontSize, run.style.fontSize);
  assert.ok(Number(box.attributes.get("data-presenton-text-fit-scale")) < 1);
  assert.equal(content.style.overflowWrap, "normal", "words are kept whole");
  assert.equal(content.style.width, undefined, "measuring width is restored");

  // Re-running starts from the stored originals instead of compounding.
  autofit.fitTemplateV2HtmlText(root);
  assert.equal(run.style.fontSize, `${fittedSize}px`);
});

test("DOM fitter leaves fitting text untouched", () => {
  const { root, box, run } = fakeTextBox({
    words: ["Heading"],
    width: 219.14,
    height: 66.71,
    fontSize: 40,
    lineHeight: 1.4,
  });
  assert.equal(autofit.fitTemplateV2HtmlText(root), 0);
  assert.equal(run.style.fontSize, "40px");
  assert.equal(box.attributes.has("data-presenton-text-fit-scale"), false);
});

test("editor autofit keeps a word at max_length whole inside its box", () => {
  // 7 glyphs at 49.78px are wider than 219px with this measurement.
  assert.ok(7 * 49.78 * GLYPH_EM - 3 > 219.14);
  const scale = editorText.autofitRawTextScale(compareHeading, 219.14, 66.71);
  assert.ok(scale < 1, `scale ${scale}`);

  const fitted = editorText.autofitRawTextElement(compareHeading, 219.14, 66.71);
  const fittedFont = fitted.font;
  const wordWidth = 7 * fittedFont.size * GLYPH_EM + 6 * fittedFont.letter_spacing;
  // Shrunk text is fitted to 98% of the box width.
  assert.ok(wordWidth <= 219.14 * 0.98 + 0.5, `${wordWidth}px fits`);
  assert.ok(wordWidth > 219.14 * 0.95, `${wordWidth}px is not over-shrunk`);
  // The source element is not mutated.
  assert.equal(compareHeading.font.size, 49.78);

  // The selection box matches the declared box once the text fits.
  const box = { x: 0, y: 0, width: 219.14, height: 66.71 };
  assert.deepEqual(editorText.textVisualLocalBox(compareHeading, box), box);
});

test("editor autofit fits a wrapped title back onto one line", () => {
  const scale = editorText.autofitRawTextScale(sectionTitle, 450.46, 90);
  assert.ok(scale < 1);
  const fitted = editorText.autofitRawTextElement(sectionTitle, 450.46, 90);
  const lineWidth =
    12 * fitted.font.size * GLYPH_EM + 11 * fitted.font.letter_spacing;
  assert.ok(lineWidth <= 450.46 * 0.98 + 0.5, `${lineWidth}px is one line`);
  const box = { x: 0, y: 0, width: 450.46, height: 90 };
  assert.deepEqual(editorText.textVisualLocalBox(sectionTitle, box), box);
});

test("editor autofit leaves text that fits and non-text elements alone", () => {
  const heading = { ...compareHeading, text: "Heading", font: { ...compareHeading.font, size: 40 } };
  assert.equal(editorText.autofitRawTextScale(heading, 219.14, 66.71), 1);
  assert.equal(editorText.autofitRawTextElement(heading, 219.14, 66.71), heading);
  assert.equal(
    editorText.autofitRawTextScale(
      { type: "text-list", items: ["A very long list item"], font: { size: 80 } },
      50,
      20,
    ),
    1,
  );
});
