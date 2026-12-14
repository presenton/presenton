import assert from "node:assert/strict";
import { mkdtemp, rm } from "node:fs/promises";
import { tmpdir } from "node:os";
import path from "node:path";
import test from "node:test";
import { pathToFileURL } from "node:url";

import { build } from "esbuild";

let warning;
let temporaryDirectory;

test.before(async () => {
  temporaryDirectory = await mkdtemp(path.join(tmpdir(), "presenton-template-warning-"));
  const outputFile = path.join(temporaryDirectory, "warning.mjs");
  await build({
    entryPoints: [
      path.resolve("app/(presentation-generator)/custom-template/utils/templateModelWarning.ts"),
    ],
    outfile: outputFile,
    bundle: true,
    platform: "node",
    format: "esm",
    tsconfig: path.resolve("tsconfig.json"),
    logLevel: "silent",
  });
  warning = await import(`${pathToFileURL(outputFile).href}?cache=${Date.now()}`);
});

test.after(async () => {
  if (temporaryDirectory) await rm(temporaryDirectory, { recursive: true, force: true });
});

test("current full-size GPT and Claude models do not get the template model warning", () => {
  const ok = (LLM, key, model) => warning.isSotaTemplateModel({ LLM, [key]: model });

  assert.equal(ok("openrouter", "OPENROUTER_MODEL", "openai/gpt-6.1-sol"), true);
  assert.equal(ok("openai", "OPENAI_MODEL", "gpt-6"), true);
  assert.equal(ok("openai", "OPENAI_MODEL", "gpt-5.5"), true);
  assert.equal(ok("openai", "OPENAI_MODEL", "gpt-4o"), true);
  assert.equal(ok("openrouter", "OPENROUTER_MODEL", "anthropic/claude-sonnet-5-5"), true);
});

test("small, open-weight and older models still get the warning", () => {
  const ok = (model) => warning.isSotaTemplateModel({ LLM: "openai", OPENAI_MODEL: model });

  assert.equal(ok("gpt-6.1-mini"), false);
  assert.equal(ok("gpt-5-nano"), false);
  assert.equal(ok("gpt-oss-120b"), false);
  assert.equal(ok("gpt-3.5-turbo"), false);
  assert.equal(warning.isSotaTemplateModel({ LLM: "cerebras" }), false);
});
