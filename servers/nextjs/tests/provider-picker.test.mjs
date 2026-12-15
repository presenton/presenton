import assert from "node:assert/strict";
import test from "node:test";
import { build } from "esbuild";

const compiled = await build({
  entryPoints: ["lib/provider-picker.ts"], bundle: true,
  platform: "node", format: "esm", write: false, logLevel: "silent",
});
const { filterOptions, shouldShowModelPicker } = await import(
  `data:text/javascript;base64,${Buffer.from(compiled.outputFiles[0].text).toString("base64")}`
);

const providers = [
  { value: "openai", label: "OpenAI", description: "OpenAI's latest text generation model" },
  { value: "lmstudio", label: "LM Studio", description: "Local LM Studio OpenAI-compatible server" },
  { value: "custom", label: "Custom", description: "OpenAI-compatible LLM" },
];
const values = (options) => options.map((option) => option.value);

test("finds a provider by value or label, ignoring case and surrounding spaces", () => {
  assert.deepEqual(values(filterOptions(providers, "custom")), ["custom"]);
  assert.deepEqual(values(filterOptions(providers, "  CuStOm ")), ["custom"]);
  assert.deepEqual(values(filterOptions(providers, "lm studio")), ["lmstudio"]);
});

test("matches every word of the query against value, label and description", () => {
  assert.deepEqual(values(filterOptions(providers, "openai compatible")), ["lmstudio", "custom"]);
  assert.deepEqual(values(filterOptions(providers, "local server")), ["lmstudio"]);
});

test("an empty query keeps every option in order; no match returns none", () => {
  assert.deepEqual(values(filterOptions(providers, "")), ["openai", "lmstudio", "custom"]);
  assert.deepEqual(values(filterOptions(providers, "   ")), ["openai", "lmstudio", "custom"]);
  assert.deepEqual(filterOptions(providers, "pexels"), []);
});

test("a saved model shows the model picker before models are checked", () => {
  assert.equal(shouldShowModelPicker(false, "deepseek/deepseek-v4.1-flash"), true);
  assert.equal(shouldShowModelPicker(true, ""), true);
  assert.equal(shouldShowModelPicker(false, ""), false);
  assert.equal(shouldShowModelPicker(false, "   "), false);
  assert.equal(shouldShowModelPicker(false, undefined), false);
});
