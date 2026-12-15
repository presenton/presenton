// Builds the two calibration slides used by `node judge/judge.mjs --self-test`.
// Run: cd qa-assist && npx tsx judge/make-fixtures.ts
import { chromium } from "@playwright/test";
import { mkdirSync } from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const out = path.join(path.dirname(fileURLToPath(import.meta.url)), "fixtures");
mkdirSync(out, { recursive: true });

const shell = (body: string) =>
  `<html><body style="margin:0;width:1280px;height:720px;font-family:Arial;background:#fff;position:relative;overflow:hidden">${body}</body></html>`;

// A clean slide: title, three short bullets, a decorative panel on the right.
const good = shell(`
  <h1 style="position:absolute;left:80px;top:60px;font-size:56px;margin:0">Pour-over basics</h1>
  <ul style="position:absolute;left:80px;top:200px;width:560px;font-size:28px;line-height:1.6">
    <li>Use a 1:16 coffee-to-water ratio</li><li>Water at 93°C</li><li>Bloom for 30 seconds</li></ul>
  <div style="position:absolute;right:80px;top:200px;width:480px;height:360px;background:linear-gradient(135deg,#7b4a2a,#d9b38c);border-radius:16px"></div>`);

// A broken slide: the title runs off the slide, the body runs off the bottom,
// and a grey box sits on top of the body text.
const bad = shell(`
  <h1 style="position:absolute;left:80px;top:60px;font-size:56px;margin:0;width:500px;white-space:nowrap">Pour-over basics: a complete guide to brewing better coffee at home every day</h1>
  <div style="position:absolute;left:80px;top:180px;width:700px;font-size:30px;line-height:1.5">
    ${"Grind size, water temperature, pour speed and bloom time all change extraction. ".repeat(9)}</div>
  <div style="position:absolute;left:520px;top:260px;width:600px;height:400px;background:#888;opacity:.85"></div>`);

const browser = await chromium.launch();
const page = await browser.newPage({ viewport: { width: 1280, height: 720 } });
for (const [name, html] of [
  ["good-slide", good],
  ["bad-slide", bad],
] as const) {
  await page.setContent(html);
  await page.screenshot({ path: path.join(out, `${name}.png`) });
}
await browser.close();
console.log("ok");
