import assert from "node:assert/strict";
import { mkdtemp, rm } from "node:fs/promises";
import { tmpdir } from "node:os";
import path from "node:path";
import test from "node:test";
import { pathToFileURL } from "node:url";

import { build } from "esbuild";

let normalize;
let temporaryDirectory;

test.before(async () => {
  temporaryDirectory = await mkdtemp(
    path.join(tmpdir(), "presenton-smart-slide-export-html-"),
  );
  const output = path.join(temporaryDirectory, "smart-slide-export-html.mjs");

  await build({
    entryPoints: [path.resolve("lib/smart-slide-export-html.ts")],
    outfile: output,
    bundle: true,
    platform: "node",
    format: "esm",
    tsconfig: path.resolve("tsconfig.json"),
    logLevel: "silent",
  });

  const module = await import(pathToFileURL(output).href);
  normalize = module.normalizeSmartSlideHtmlForExport;
});

test.after(async () => {
  if (temporaryDirectory) {
    await rm(temporaryDirectory, { recursive: true, force: true });
  }
});

test("rewrites a simple table into div table markup", () => {
  const html = [
    '<div class="slide">',
    '  <table style="width:100%;border-collapse:collapse">',
    "    <thead>",
    '      <tr style="background-color:#1e293b;color:#ffffff">',
    '        <th style="padding:12px">Region</th>',
    '        <th style="padding:12px">Revenue</th>',
    "      </tr>",
    "    </thead>",
    "    <tbody>",
    "      <tr>",
    '        <td style="padding:12px">EMEA</td>',
    '        <td style="padding:12px"><strong>$4.2M</strong></td>',
    "      </tr>",
    "    </tbody>",
    "  </table>",
    "</div>",
  ].join("\n");

  const result = normalize(html);

  assert.ok(!/<table[\s/>]/i.test(result), "table markup should be gone");
  assert.ok(!/<tr[\s/>]/i.test(result), "row markup should be gone");
  assert.ok(!/<t[hd][\s/>]/i.test(result), "cell markup should be gone");

  assert.match(
    result,
    /<div class="slide">/,
    "surrounding markup is preserved",
  );
  assert.match(
    result,
    /<div style="width:100%;border-collapse:collapse;display:table;">/,
    "table attributes survive on the table container",
  );
  assert.match(
    result,
    /<div style="background-color:#1e293b;color:#ffffff;display:table-row;">/,
    "the header row keeps its own styling",
  );
  assert.equal(
    (result.match(/display:table-cell/g) ?? []).length,
    4,
    "one table cell div per table cell",
  );
  assert.match(result, /<strong>\$4\.2M<\/strong>/, "cell content is preserved");
});

test("keeps row styling on the row and adds header defaults on th cells", () => {
  const html =
    '<table><thead><tr style="background-color:#111;color:#fff">' +
    "<th>Head</th></tr></thead><tbody>" +
    '<tr align="right"><td>Value</td></tr></tbody></table>';

  const result = normalize(html);
  const rows = result.match(/<div [^>]*display:table-row[^>]*>/g) ?? [];
  const cells = result.match(/<div [^>]*display:table-cell[^>]*>/g) ?? [];

  assert.equal(rows.length, 2, "one row wrapper per table row");
  assert.equal(cells.length, 2, "one cell per table cell");
  assert.match(rows[0], /background-color:#111;/, "row fill stays on the row");
  assert.match(rows[0], /color:#fff;/, "row colour stays on the row");
  assert.match(rows[1], /text-align:right;/, "row align becomes a row style");

  const headerCell = cells[0];
  assert.match(headerCell, /text-align:center;/, "th is centred by default");
  assert.match(headerCell, /font-weight:700;/, "th is bold by default");

  const bodyCell = cells[1];
  assert.doesNotMatch(bodyCell, /font-weight:700;/, "td is not forced bold");
});

test("keeps explicit header styling and cell declarations intact", () => {
  const html =
    '<table><tbody><tr style="background-color:#111;text-align:right">' +
    '<td style="background-color:#eee;text-align:left;padding:4px">A</td>' +
    "</tr></tbody></table>";

  const result = normalize(html);
  const cell = (result.match(/<div [^>]*display:table-cell[^>]*>/) ?? [""])[0];

  assert.match(cell, /background-color:#eee;/, "cell fill is preserved");
  assert.match(cell, /text-align:left;/, "cell alignment is preserved");
  assert.match(cell, /padding:4px;/, "cell padding is preserved");
  assert.ok(
    cell.indexOf("background-color:#eee;") < cell.indexOf("display:table-cell"),
    "the layout declaration is emitted after the cell declarations",
  );

  const explicitHeader = normalize(
    '<table><tr><th style="text-align:left;font-weight:400">H</th></tr></table>',
  );
  assert.doesNotMatch(
    explicitHeader,
    /text-align:center;|font-weight:700;/,
    "explicit header styling is not overridden by defaults",
  );
});

test("translates legacy presentational attributes into inline styles", () => {
  const html =
    '<table bgcolor="#fafafa"><tr><td bgcolor="#0f0" valign="top">' +
    "A</td></tr></table>";

  const result = normalize(html);

  assert.match(
    result,
    /<div style="background-color:#fafafa;display:table;">/,
    "table bgcolor becomes the table container fill",
  );
  assert.match(result, /background-color:#0f0;/, "cell bgcolor becomes a style");
  assert.match(
    result,
    /vertical-align:top;/,
    "cell valign becomes a vertical-align declaration",
  );
  assert.doesNotMatch(
    result,
    /bgcolor=|valign=/,
    "legacy attributes are removed from the markup",
  );
});

test("keeps row and cell classes on their own elements", () => {
  const html =
    '<table><tr class="row-tone"><td class="cell-tone">A</td></tr></table>';

  const result = normalize(html);
  assert.match(result, /class="row-tone" style="display:table-row;"/);
  assert.match(result, /class="cell-tone" style="display:table-cell;/);
});

test("leaves tables alone when the rewrite could change the layout", () => {
  const cases = {
    "colspan": '<table><tr><td colspan="2">A</td><td>B</td></tr></table>',
    "rowspan": '<table><tr><td rowspan="2">A</td></tr><tr><td>B</td></tr></table>',
    "nested table":
      "<table><tr><td><table><tr><td>A</td></tr></table></td></tr></table>",
    "legacy border attribute": '<table border="1"><tr><td>A</td></tr></table>',
    "table align attribute": '<table align="center"><tr><td>A</td></tr></table>',
    "uneven columns": "<table><tr><td>A</td><td>B</td></tr><tr><td>C</td></tr></table>",
    "tailwind divide utility":
      '<table class="divide-y divide-gray-200"><tr><td>A</td></tr></table>',
    "table element styles":
      "<style>td{padding:8px}</style><table><tr><td>A</td></tr></table>",
  };

  for (const [name, html] of Object.entries(cases)) {
    assert.equal(
      normalize(html),
      html,
      `${name} should keep the original table markup`,
    );
  }
});

test("returns markup untouched when there is nothing to convert", () => {
  const html =
    '<div class="slide"><h1>Title</h1><p>a &lt; b</p>' +
    '<script>const markup = "<table><tr><td>x</td></tr></table>";</script></div>';

  assert.equal(normalize(html), html);
  assert.equal(normalize(""), "");
});

test("keeps table text inside scripts and attributes intact", () => {
  const html =
    '<div data-tip="<table><tr><td>t</td></tr></table>">' +
    '<script>document.write("<table><tr><td>t</td></tr></table>");</script>' +
    "<table><tr><td>A</td><td>B</td></tr></table></div>";

  const result = normalize(html);

  assert.match(
    result,
    /<script>document\.write\("<table><tr><td>t<\/td><\/tr><\/table>"\);<\/script>/,
    "script bodies are not rewritten",
  );
  assert.match(
    result,
    /data-tip="<table><tr><td>t<\/td><\/tr><\/table>"/,
    "attribute values are not rewritten",
  );
  assert.match(
    result,
    /display:table;/,
    "the real table is still converted",
  );
});
