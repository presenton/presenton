// Verifies browser language negotiation and the shipped interface message catalogs.
import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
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
  assert.equal(resolveLocale("de", "ar-EG"), "de");
  assert.equal(resolveLocale("ar", "de-DE"), "ar");
  assert.equal(resolveLocale("unsupported", "ar-EG"), "ar");
});

test("browser negotiation accepts regional tags and honors quality and header order", () => {
  assert.equal(resolveLocale(null, "en-US;q=0.8, ar-EG; q=0.9"), "ar");
  assert.equal(resolveLocale(null, "AR-EG; Q=0.9, en"), "en");
  assert.equal(resolveLocale(null, "ar;q=0.5, en;q=0.5"), "ar");
  assert.equal(resolveLocale(null, "en;q=0.5, ar;q=0.5"), "en");
});

test("German browser variants resolve to the left-to-right German interface", () => {
  for (const variant of ["de", "de-DE", "de-AT", "de-CH"]) {
    assert.equal(resolveLocale(null, `${variant};q=0.9, en;q=0.5`), "de");
  }
  assert.equal(resolveLocale(null, "de-DE;q=0, en;q=0.5"), "en");
  assert.equal(getLocaleDir("de"), "ltr");
});

test("Chinese browser variants resolve to the left-to-right Chinese interface", () => {
  for (const variant of ["zh", "zh-CN", "zh-SG", "zh-Hans-CN", "zh-TW"]) {
    assert.equal(resolveLocale(null, `${variant};q=0.9, en;q=0.5`), "zh");
  }
  assert.equal(resolveLocale("zh", "de-DE"), "zh");
  assert.equal(resolveLocale("en", "zh-CN"), "en");
  assert.equal(resolveLocale(null, "zh-CN;q=0, en;q=0.5"), "en");
  assert.equal(getLocaleDir("zh"), "ltr");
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

const readCatalog = async (locale) =>
  JSON.parse(await readFile(new URL(`../messages/${locale}.json`, import.meta.url), "utf8"));
const messagePaths = (catalog, prefix = "") => Object.entries(catalog).flatMap(
  ([key, value]) => {
    const path = prefix ? `${prefix}.${key}` : key;
    return typeof value === "string" && value.trim() ? [path] : messagePaths(value, path);
  },
);

test("the German catalog covers the English messages and formats German copy", async () => {
  const [english, german] = await Promise.all([readCatalog("en"), readCatalog("de")]);
  assert.deepEqual(messagePaths(german).sort(), messagePaths(english).sort());

  const translate = createTranslator({
    locale: "de",
    messages: getMessages("de"),
    onError(error) {
      throw error;
    },
  });
  assert.equal(translate("auth.signIn"), "Anmelden");
  assert.equal(translate("upload.attachments.selectedBody", { count: 1 }), "1 Datei wurde hinzugefügt.");
  assert.equal(translate("upload.attachments.selectedBody", { count: 2 }), "2 Dateien wurden hinzugefügt.");
  assert.equal(translate("editor.header.exporting", { format: "PDF" }), "Export als PDF läuft");
});

test("the Chinese catalog covers the English messages and formats Chinese copy", async () => {
  const [english, chinese] = await Promise.all([readCatalog("en"), readCatalog("zh")]);
  assert.deepEqual(messagePaths(chinese).sort(), messagePaths(english).sort());

  const translate = createTranslator({
    locale: "zh",
    messages: getMessages("zh"),
    onError(error) {
      throw error;
    },
  });
  assert.equal(translate("auth.signIn"), "登录");
  assert.equal(translate("settings.locale.label"), "界面语言");
  assert.equal(
    translate("settings.providers.advanced.savedEffortUnavailable", { effort: "high" }),
    "high（已保存，不可用）",
  );
  assert.equal(translate("upload.attachments.selectedBody", { count: 2 }), "已添加 2 个文件。");
  assert.equal(translate("editor.header.exporting", { format: "PDF" }), "正在导出 PDF");
  assert.equal(translate("templates.layoutCount", { count: 1 }), "1 个布局");
});
