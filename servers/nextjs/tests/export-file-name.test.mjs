import assert from "node:assert/strict";
import { mkdtemp, rm } from "node:fs/promises";
import { tmpdir } from "node:os";
import path from "node:path";
import test from "node:test";
import { pathToFileURL } from "node:url";

import { build } from "esbuild";

let buildSafeExportFileName;
let temporaryDirectory;

test.before(async () => {
  temporaryDirectory = await mkdtemp(
    path.join(tmpdir(), "presenton-export-file-name-"),
  );
  const output = path.join(temporaryDirectory, "export-file-name.mjs");

  await build({
    entryPoints: [path.resolve("lib/export-file-name.ts")],
    outfile: output,
    bundle: true,
    platform: "node",
    format: "esm",
    tsconfig: path.resolve("tsconfig.json"),
    logLevel: "silent",
  });

  const module = await import(pathToFileURL(output).href);
  buildSafeExportFileName = module.buildSafeExportFileName;
});

test.after(async () => {
  if (temporaryDirectory) {
    await rm(temporaryDirectory, { recursive: true, force: true });
  }
});

test("keeps Chinese titles instead of falling back to presentation", () => {
  assert.equal(buildSafeExportFileName("2026年市场策略", "pptx"), "2026年市场策略.pptx");
  assert.equal(buildSafeExportFileName("季度报告 Q1", "pdf"), "季度报告-Q1.pdf");
  assert.equal(buildSafeExportFileName("日本語のタイトル", "pptx"), "日本語のタイトル.pptx");
});

test("keeps ASCII titles behaving as before", () => {
  assert.equal(buildSafeExportFileName("Presenton Demo", "pptx"), "Presenton-Demo.pptx");
  assert.equal(buildSafeExportFileName("  Q1_Roadmap  ", "pdf"), "Q1_Roadmap.pdf");
});

test("drops a duplicated extension and collapses punctuation", () => {
  assert.equal(buildSafeExportFileName("Deck.pptx", "pptx"), "Deck.pptx");
  assert.equal(buildSafeExportFileName("Q1: Roadmap / 2026!!", "pptx"), "Q1-Roadmap-2026.pptx");
});

test("falls back to presentation when nothing usable is left", () => {
  assert.equal(buildSafeExportFileName("", "pptx"), "presentation.pptx");
  assert.equal(buildSafeExportFileName(null, "pdf"), "presentation.pdf");
  assert.equal(buildSafeExportFileName(undefined, "pptx"), "presentation.pptx");
  assert.equal(buildSafeExportFileName("   ", "pptx"), "presentation.pptx");
  assert.equal(buildSafeExportFileName("🎉🎉", "pptx"), "presentation.pptx");
  assert.equal(buildSafeExportFileName("!!!", "pptx"), "presentation.pptx");
});

test("truncates long titles to 40 characters without a dangling separator", () => {
  assert.equal(
    buildSafeExportFileName("策".repeat(45), "pptx"),
    `${"策".repeat(40)}.pptx`,
  );
  assert.equal(
    buildSafeExportFileName(`${"a".repeat(39)} bbb`, "pptx"),
    `${"a".repeat(39)}.pptx`,
  );
});
