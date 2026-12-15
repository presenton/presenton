import assert from "node:assert/strict";
import { mkdtemp, rm } from "node:fs/promises";
import { tmpdir } from "node:os";
import path from "node:path";
import test from "node:test";
import { pathToFileURL } from "node:url";

import { build } from "esbuild";

let fallback;
let fonts;
let temporaryDirectory;

async function bundle(entryPoint, name) {
  const outputFile = path.join(temporaryDirectory, `${name}.mjs`);
  await build({
    entryPoints: [path.resolve(entryPoint)],
    outfile: outputFile,
    bundle: true,
    platform: "node",
    format: "esm",
    tsconfig: path.resolve("tsconfig.json"),
    logLevel: "silent",
  });
  return import(`${pathToFileURL(outputFile).href}?cache=${Date.now()}`);
}

test.before(async () => {
  temporaryDirectory = await mkdtemp(path.join(tmpdir(), "presenton-fallback-font-"));
  fallback = await bundle(
    "app/(presentation-generator)/custom-template/utils/fallbackFont.ts",
    "fallback",
  );
  fonts = await bundle("components/slide-editor/text/local-fonts.ts", "fonts");
});

test.after(async () => {
  if (temporaryDirectory) await rm(temporaryDirectory, { recursive: true, force: true });
});

const missing = (family) => ({
  name: `${family} Regular`,
  url: null,
  original_name: family,
  family_name: family,
  variant: "regular",
});

const pick = (family) =>
  fallback.preferredFallbackFont(missing(family), fonts.LOCAL_FONT_OPTIONS)?.family;

test("the alphabetical first font is never the default fallback", () => {
  assert.equal(fonts.LOCAL_FONT_OPTIONS[0].family, "Abril Fatface");
  assert.equal(pick("Arial"), "Roboto");
  assert.equal(pick("Chilanka"), "Roboto");
  assert.equal(pick("Acme Corporate"), "Roboto");
});

test("a bundled family is preselected for itself", () => {
  assert.equal(pick("Montserrat"), "Montserrat");
  assert.equal(pick("open sans"), "Open Sans");
});

test("the fallback keeps the kind of the missing font", () => {
  const kind = (family) => {
    const option = fonts.LOCAL_FONT_OPTIONS.find(
      (font) => font.family === pick(family),
    );
    return fallback.fontKindOfOption(option);
  };

  assert.equal(kind("Helvetica Neue"), "sans_serif");
  assert.equal(kind("Century Gothic"), "sans_serif");
  assert.equal(kind("Open Sans Condensed"), "sans_serif");
  assert.equal(kind("Times New Roman"), "serif");
  assert.equal(kind("Georgia"), "serif");
  assert.equal(kind("Book Antiqua"), "serif");
  assert.equal(kind("PT Serif"), "serif");
  assert.equal(kind("Rockwell"), "slab_serif");
  assert.equal(kind("Courier New"), "monospace");
  assert.equal(kind("Consolas"), "monospace");
  assert.equal(kind("Cascadia Code"), "monospace");
  assert.equal(kind("Bradley Hand"), "handwritten");
  assert.equal(kind("Comic Sans MS"), "handwritten");
  assert.equal(kind("Segoe Script"), "script");
  assert.equal(kind("Brush Script MT"), "script");
});
