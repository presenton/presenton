// Verifies browser language negotiation and the shipped English and Arabic
// message catalogs used by the interface.
import assert from "node:assert/strict";
import test from "node:test";
import { fileURLToPath } from "node:url";
import { build } from "esbuild";
import { createTranslator } from "next-intl";

const compiled = await build({
  stdin: {
    contents: 'export * from "./config"; export * from "./messages";',
    resolveDir: fileURLToPath(new URL("../i18n/", import.meta.url)),
  },
  bundle: true,
  platform: "node",
  format: "esm",
  write: false,
});
const { getLocaleDir, getMessages, resolveLocale } = await import(
  `data:text/javascript;base64,${Buffer.from(compiled.outputFiles[0].text).toString("base64")}`
);

test("a supported explicit locale overrides the browser locale", () => {
  assert.equal(resolveLocale("en", "ar-EG"), "en");
  assert.equal(resolveLocale("ar", "en-US"), "ar");
  assert.equal(resolveLocale("unsupported", "ar-EG"), "ar");
});

test("browser negotiation accepts regional tags and honors quality and header order", () => {
  assert.equal(resolveLocale(null, "en-US;q=0.8, ar-EG; q=0.9"), "ar");
  assert.equal(resolveLocale(null, "AR-EG; Q=0.9, en"), "en");
  assert.equal(resolveLocale(null, "ar;q=0.5, en;q=0.5"), "ar");
  assert.equal(resolveLocale(null, "en;q=0.5, ar;q=0.5"), "en");
});

test("browser negotiation skips refused and malformed weights", () => {
  for (const header of [
    "ar;q=0",
    "ar;q=0.000",
    "ar;q=invalid, en",
    "ar;q=1.01, en;q=0.6",
    "ar;q=-1, en",
    "ar;q=, en;q=0.6",
    "fr, *",
    undefined,
  ]) {
    assert.equal(resolveLocale(null, header), "en", header);
  }
  assert.equal(getLocaleDir("ar"), "rtl");
  assert.equal(getLocaleDir("en"), "ltr");
});

test("the Arabic settings catalog formats the saved reasoning effort", () => {
  const namespace = "settings.providers.advanced";
  const effort = "high";
  const translate = (locale) => createTranslator({
    locale,
    messages: getMessages(locale),
    namespace,
    onError(error) {
      throw error;
    },
  });

  assert.equal(translate("en")("savedEffortUnavailable", { effort }), "high (saved, unavailable)");
  assert.equal(translate("ar")("savedEffortUnavailable", { effort }), "high (محفوظ، غير متاح)");
});
