import assert from "node:assert/strict";
import test from "node:test";
import { build } from "esbuild";

const compiled = await build({
  entryPoints: ["lib/provider-picker.ts"], bundle: true,
  platform: "node", format: "esm", write: false, logLevel: "silent",
});
const { shouldShowModelPicker } = await import(
  `data:text/javascript;base64,${Buffer.from(compiled.outputFiles[0].text).toString("base64")}`
);

test("a saved model shows the model picker before models are checked", () => {
  assert.equal(shouldShowModelPicker(false, "deepseek/deepseek-v4.1-flash"), true);
  assert.equal(shouldShowModelPicker(true, ""), true);
  assert.equal(shouldShowModelPicker(false, ""), false);
  assert.equal(shouldShowModelPicker(false, "   "), false);
  assert.equal(shouldShowModelPicker(false, undefined), false);
});
