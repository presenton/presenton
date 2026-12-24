// Verifies how files picked on /upload are added to the attachment list.
import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import test from "node:test";
import { fileURLToPath } from "node:url";
import { build } from "esbuild";
import { createTranslator } from "next-intl";

const compiled = await build({
  entryPoints: [
    fileURLToPath(
      new URL("../app/(presentation-generator)/upload/utils/attachments.ts", import.meta.url),
    ),
  ],
  bundle: true,
  platform: "node",
  format: "esm",
  write: false,
});
const { mergeAttachments } = await import(
  `data:text/javascript;base64,${Buffer.from(compiled.outputFiles[0].text).toString("base64")}`
);

const file = (name, size = name.length) => ({ name, size });
const names = (files) => files.map((item) => item.name);
const MULTI = { multiple: true, maxFiles: 8 };

test("a second pick appends to the files already attached", () => {
  const first = mergeAttachments([], [file("a.pdf"), file("b.docx")], MULTI);
  const second = mergeAttachments(first.files, [file("c.png")], MULTI);

  assert.deepEqual(names(second.files), ["a.pdf", "b.docx", "c.png"]);
  assert.equal(second.added, 1);
  assert.equal(second.duplicates, 0);
  assert.equal(second.dropped, 0);
});

test("files already attached (same name and size) are skipped", () => {
  const current = [file("a.pdf", 10), file("b.docx", 20)];
  const result = mergeAttachments(
    current,
    [file("a.pdf", 10), file("a.pdf", 11), file("c.png", 5), file("c.png", 5)],
    MULTI,
  );

  assert.deepEqual(
    result.files.map((item) => `${item.name}:${item.size}`),
    ["a.pdf:10", "b.docx:20", "a.pdf:11", "c.png:5"],
  );
  assert.equal(result.added, 2);
  assert.equal(result.duplicates, 2);
  assert.equal(result.dropped, 0);
});

test("the list stops at the limit and reports how many files were left out", () => {
  const firstEight = Array.from({ length: 8 }, (_, index) => file(`doc-${index}.pdf`));
  const full = mergeAttachments([], firstEight, MULTI);
  assert.equal(full.files.length, 8);
  assert.equal(full.dropped, 0);

  const ninth = mergeAttachments(full.files, [file("ninth.jpg")], MULTI);
  assert.deepEqual(ninth.files, full.files);
  assert.equal(ninth.added, 0);
  assert.equal(ninth.dropped, 1);

  const partial = mergeAttachments(full.files.slice(0, 6), [file("x.pdf"), file("y.pdf"), file("z.pdf")], MULTI);
  assert.deepEqual(names(partial.files).slice(6), ["x.pdf", "y.pdf"]);
  assert.equal(partial.added, 2);
  assert.equal(partial.dropped, 1);
});

test("single-file mode replaces the current file and keeps it when nothing is picked", () => {
  const single = { multiple: false, maxFiles: 8 };
  const current = [file("old.pdf")];

  const replaced = mergeAttachments(current, [file("new.pdf"), file("other.pdf")], single);
  assert.deepEqual(names(replaced.files), ["new.pdf"]);
  assert.equal(replaced.added, 1);
  assert.equal(replaced.dropped, 1);

  const unchanged = mergeAttachments(current, [], single);
  assert.equal(unchanged.files, current);
  assert.equal(unchanged.added, 0);
});

test("every locale formats the limit and duplicate toasts", async () => {
  for (const locale of ["en", "zh", "de", "ar"]) {
    const messages = JSON.parse(
      await readFile(new URL(`../messages/${locale}.json`, import.meta.url), "utf8"),
    );
    const t = createTranslator({ locale, messages, namespace: "upload.attachments" });
    const limit = t("limitBody", { count: 8, dropped: 3 });
    assert.match(limit, /8/, `${locale} limitBody names the limit`);
    assert.match(limit, /3/, `${locale} limitBody says how many were left out`);
    assert.ok(t("duplicateTitle").length > 0, `${locale} duplicateTitle`);
    assert.ok(t("duplicateBody").length > 0, `${locale} duplicateBody`);
  }
  const en = createTranslator({
    locale: "en",
    messages: JSON.parse(await readFile(new URL("../messages/en.json", import.meta.url), "utf8")),
    namespace: "upload.attachments",
  });
  assert.equal(
    en("limitBody", { count: 8, dropped: 1 }),
    "You can attach up to 8 files. 1 file wasn't added.",
  );
});
