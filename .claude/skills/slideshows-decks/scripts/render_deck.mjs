#!/usr/bin/env node
// Render every slide of a presentation with the app's own renderer, measure it,
// and build a contact sheet. This is the verification step of the slideshows-decks loop.
//
//   node .claude/skills/slideshows-decks/scripts/render_deck.mjs <presentation_id> [--out DIR]
//   node .claude/skills/slideshows-decks/scripts/render_deck.mjs --file deck.json [--out DIR] [--slides 0,3]
//
// Output: DIR/slide-NN.png (1280x720), DIR/contact-sheet.png, DIR/report.json:
//   {presentation_id, base, issues_total,
//    slides: [{index, layout, png, issues: ["overflow: ..."], images: [{src, box: {x,y,w,h}, ok}]}]}
// Exit code: 0 clean, 1 measured issues, 2 usage or fetch error.
//
// Each slide's stored `ui` is rendered as the app does (TemplateSlideHost):
// frontend/src/render/legacy/lib/template-v2-json-to-html.ts with the deck's fonts, and CSS
// variables from the deck's theme, through Vite SSR and Playwright Chromium from
// frontend/node_modules. Assets come from disk (servers/fastapi/static, frontend/public,
// app_data, templates/*/static); anything else falls through to --base (default
// $PRESENTON_BASE_URL or http://localhost:5001) with $PRESENTON_API_KEY as Bearer auth.
// Pipeline and issue strings are copied from slideshows-templates/scripts/render_layouts.mjs.

import fs from 'node:fs';
import path from 'node:path';
import { createRequire } from 'node:module';
import { fileURLToPath, pathToFileURL } from 'node:url';
import { continueWithKey } from './keyroute.mjs';

const HERE = path.dirname(fileURLToPath(import.meta.url));
const REPO = path.resolve(HERE, '../../../..');
const FRONTEND = path.join(REPO, 'frontend');

// ------------------------------------------------------------------ args
const argv = process.argv.slice(2);
const opt = (name, dflt) => {
  const i = argv.indexOf(`--${name}`);
  return i >= 0 ? argv.splice(i, 2)[1] : dflt;
};
const usage = 'usage: render_deck.mjs <presentation_id> | --file deck.json [--out DIR] [--base URL] [--slides 0,3]';
const file = opt('file', '');
const outDir = path.resolve(opt('out', path.join(process.cwd(), 'deck-render')));
const base = (opt('base', process.env.PRESENTON_BASE_URL || 'http://localhost:5001')).replace(/\/$/, '');
const onlySlides = (opt('slides', '') || '').split(',').filter(Boolean).map(Number);
const deckId = argv[0];
const KEY = process.env.PRESENTON_API_KEY || '';
if (!file && !deckId) {
  console.error(usage);
  process.exit(2);
}

async function loadDeck() {
  if (file) return JSON.parse(fs.readFileSync(file, 'utf8'));
  if (!KEY) {
    console.error('PRESENTON_API_KEY is not set (needed to fetch the deck); or pass --file deck.json from `deck.py pull`.');
    process.exit(2);
  }
  try {
    const res = await fetch(`${base}/api/v1/ppt/presentation/${encodeURIComponent(deckId)}`,
      { headers: { Authorization: `Bearer ${KEY}`, Accept: 'application/json' } });
    if (!res.ok) throw new Error(`HTTP ${res.status}: ${(await res.text()).slice(0, 300)}`);
    return await res.json();
  } catch (e) {
    console.error(`cannot fetch presentation ${deckId} from ${base}: ${e.cause?.message ?? e.message}. `
      + 'Is the stack up? (docker compose up production)');
    process.exit(2);
  }
}

const deck = await loadDeck();
let slides = [...(deck.slides ?? [])].sort((a, b) => (a.index ?? 0) - (b.index ?? 0));
if (onlySlides.length) slides = slides.filter((s) => onlySlides.includes(s.index));
if (!slides.length) {
  console.error('no slides to render');
  process.exit(2);
}
fs.mkdirSync(outDir, { recursive: true });

const req = createRequire(path.join(FRONTEND, 'package.json'));
const { createServer } = await import(pathToFileURL(req.resolve('vite')).href);
const pw = await import(pathToFileURL(req.resolve('playwright')).href);
const chromium = pw.chromium ?? pw.default?.chromium;

const isTemplateUi = (ui) => ui && typeof ui === 'object' && !Array.isArray(ui) && Array.isArray(ui.components)
  && ui.components.length > 0;

// Static boxes for name lookup (absolute-positioned elements only).
function namedBoxes(layout) {
  const out = [];
  const walk = (els, ox, oy, inFlow) => {
    for (const el of els ?? []) {
      if (!el || typeof el !== 'object') continue;
      const x = ox + (el.position?.x ?? 0);
      const y = oy + (el.position?.y ?? 0);
      if ((el.type === 'text' || el.type === 'text-list') && el.size && !inFlow) {
        out.push({ name: el.name ?? '(decorative)', x, y, w: el.size.width, h: el.size.height });
      }
      if (el.type === 'group') walk(el.children, x, y, inFlow);
      if (el.type === 'container' && el.child) walk([el.child], x + (el.padding?.left ?? 0), y + (el.padding?.top ?? 0), inFlow);
      if (el.type === 'flex' || el.type === 'grid') walk(el.children, x, y, true);
    }
  };
  for (const c of layout.components ?? []) walk(c.elements, c.position?.x ?? 0, c.position?.y ?? 0, false);
  return out;
}

// ------------------------------------------------------------------ rendering
const vite = await createServer({
  root: FRONTEND,
  configFile: false,
  resolve: { alias: { '@': path.join(FRONTEND, 'src') } },
  server: { middlewareMode: true, hmr: false, ws: false },
  appType: 'custom',
  logLevel: 'error',
});
const renderer = await vite.ssrLoadModule('/src/render/legacy/lib/template-v2-json-to-html.ts');
const themeMod = await vite.ssrLoadModule('/src/render/theme.ts');

// A theme font URL that is a stylesheet (Google Fonts css2) must be <link>ed: used as an
// @font-face src it fails and the browser falls back to serif for every matching weight.
function themeFontTag(theme) {
  const url = theme?.fonts?.textFont?.url;
  if (typeof url === 'string' && /\/css2?\?|\.css(\?|$)/.test(url)) {
    return `<link rel="stylesheet" href="${url.replace(/"/g, '&quot;')}">`;
  }
  const css = themeMod.themeFontFaceCss(theme);
  return css ? `<style>${css}</style>` : '';
}

function buildHtml(ui) {
  const html = renderer.templateV2UiToHtml(ui, { fonts: deck.fonts ?? undefined });
  if (!html) return null;
  const theme = deck.theme ?? undefined;
  const extra =
    `<base href="${base}/">` +
    themeFontTag(theme) +
    `<style>:root{${themeMod.cssVarDeclarations(themeMod.themeCssVars(theme))}}</style>`;
  return html.replace('<head>', `<head>${extra}`);
}

const LOCAL_ROOTS = [
  ['/static/', path.join(REPO, 'servers/fastapi/static')],
  ['/vendor/', path.join(FRONTEND, 'public/vendor')],
  ['/app_data/', path.join(REPO, 'app_data')],
  ['/', path.join(FRONTEND, 'public')],
];
const MIME = { '.png': 'image/png', '.jpg': 'image/jpeg', '.jpeg': 'image/jpeg', '.svg': 'image/svg+xml',
  '.webp': 'image/webp', '.gif': 'image/gif', '.ttf': 'font/ttf', '.woff': 'font/woff', '.woff2': 'font/woff2',
  '.otf': 'font/otf', '.js': 'text/javascript', '.css': 'text/css' };

// Bundled template id -> templates/<dir>, for /app_data/templates/<id>/static/... assets that
// were seeded in the container but are not in this checkout's app_data.
let templateDirs = null;
function bundledTemplateDir(id) {
  if (!templateDirs) {
    templateDirs = new Map();
    const root = path.join(REPO, 'templates');
    for (const dir of fs.existsSync(root) ? fs.readdirSync(root) : []) {
      const f = path.join(root, dir, 'template.json');
      if (!fs.existsSync(f)) continue;
      try {
        templateDirs.set(String(JSON.parse(fs.readFileSync(f, 'utf8')).id ?? dir), path.join(root, dir));
      } catch { /* not a template */ }
      templateDirs.set(dir, path.join(root, dir));
    }
  }
  return templateDirs.get(id) ?? null;
}

function localFile(urlPath) {
  for (const [prefix, root] of LOCAL_ROOTS) {
    if (!urlPath.startsWith(prefix)) continue;
    const file = path.resolve(root, decodeURIComponent(urlPath.slice(prefix.length)));
    if (file.startsWith(root) && fs.existsSync(file) && fs.statSync(file).isFile()) return file;
  }
  const m = urlPath.match(/^\/app_data\/templates\/([^/]+)\/(static\/.+)$/);
  if (m) {
    const dir = bundledTemplateDir(decodeURIComponent(m[1]));
    const f = dir && path.resolve(dir, decodeURIComponent(m[2]));
    if (f && f.startsWith(dir) && fs.existsSync(f)) return f;
  }
  return null;
}

const browser = await chromium.launch();
const context = await browser.newContext({ viewport: { width: 1280, height: 720 }, deviceScaleFactor: 1 });
const page = await context.newPage();
let currentHtml = '';
await page.route('**/*', async (route) => {
  const url = new URL(route.request().url());
  if (url.origin === base && url.pathname === '/__render') {
    return route.fulfill({ status: 200, contentType: 'text/html; charset=utf-8', body: currentHtml });
  }
  if (url.origin === base) {
    const local = localFile(url.pathname);
    if (local) {
      return route.fulfill({ status: 200, body: fs.readFileSync(local),
        contentType: MIME[path.extname(local).toLowerCase()] || 'application/octet-stream' });
    }
    // The key goes to the app's own origin only, and never follows a redirect elsewhere.
    if (KEY) return continueWithKey(route, KEY);
  }
  return route.continue();
});

const results = [];
let failures = [];
page.on('response', (r) => { if (r.status() >= 400) failures.push(`${r.status()} ${r.url()}`); });
page.on('requestfailed', (r) => failures.push(`failed ${r.url()} (${r.failure()?.errorText})`));

for (const slide of slides) {
  const n = String(slide.index ?? results.length).padStart(2, '0');
  const png = path.join(outDir, `slide-${n}.png`);
  const entry = { index: slide.index, layout: slide.layout ?? '', png, issues: [], images: [] };
  if (!isTemplateUi(slide.ui)) {
    entry.png = null;
    entry.skipped = true;
    entry.issues.push('skipped: no template ui');
    results.push(entry);
    continue;
  }
  const html = buildHtml(slide.ui);
  if (!html) {
    entry.issues.push('renderer returned no HTML (no components/elements?)');
    results.push(entry);
    continue;
  }
  const boxes = namedBoxes(slide.ui);
  failures = [];
  currentHtml = html;
  await page.goto(`${base}/__render`, { waitUntil: 'networkidle', timeout: 30000 }).catch((e) => entry.issues.push(`load: ${e.message}`));
  await page.evaluate(() => document.fonts.ready);
  if (html.includes('data-presenton-chart')) await page.waitForTimeout(900);
  const measured = await page.evaluate(() => {
    const slideEl = document.querySelector('[data-template-v2-html-slide]');
    const sr = slideEl.getBoundingClientRect();
    const out = { texts: [], images: [], placeholder: null };
    for (const div of slideEl.querySelectorAll('div')) {
      const span = div.firstElementChild;
      if (!span || span.tagName !== 'SPAN' || !/display:\s*block/.test(span.getAttribute('style') || '')) continue;
      const box = div.getBoundingClientRect();
      // measure the actual ink of the text (inline runs), not the block span
      const range = document.createRange();
      range.selectNodeContents(span);
      const ink = range.getBoundingClientRect();
      const block = span.getBoundingClientRect();
      out.texts.push({
        text: span.textContent.slice(0, 60),
        blockH: block.height,
        box: { x: box.left - sr.left, y: box.top - sr.top, w: box.width, h: box.height },
        ink: { x: ink.left - sr.left, y: ink.top - sr.top, w: ink.width, h: ink.height },
      });
    }
    for (const img of slideEl.querySelectorAll('img')) {
      const r = img.getBoundingClientRect();
      const src = img.getAttribute('src') || '';
      const rec = { src, ok: img.complete && img.naturalWidth > 0, box: { x: r.left - sr.left, y: r.top - sr.top, w: r.width, h: r.height } };
      out.images.push(rec);
      if (/video-placeholder|__presenter/.test(src) || img.closest('[data-video-placeholder]')) out.placeholder = rec.box;
    }
    // mask-rendered (tinted / icon) images
    for (const el of slideEl.querySelectorAll('[style*="mask"]')) {
      const m = (el.getAttribute('style') || '').match(/mask(?:-image)?:\s*url\(["']?([^"')]+)/);
      if (m) out.images.push({ src: m[1], ok: null, box: null });
    }
    return out;
  });

  const findName = (b) => boxes.find((nb) => Math.abs(nb.x - b.x) < 2 && Math.abs(nb.y - b.y) < 2 && Math.abs(nb.w - b.w) < 2)?.name;
  for (const t of measured.texts) {
    const label = `${findName(t.box) ?? 'text'} "${t.text.slice(0, 32)}${t.text.length > 32 ? '…' : ''}" @(${t.box.x.toFixed(0)},${t.box.y.toFixed(0)})`;
    // block height = lines x line-height (what the layout reserved space for)
    if (t.blockH > t.box.h + Math.max(4, t.box.h * 0.06)) entry.issues.push(`overflow: ${label} needs ${t.blockH.toFixed(0)}px, box is ${t.box.h.toFixed(0)}px`);
    if (t.ink.w > t.box.w + Math.max(6, t.box.w * 0.02)) entry.issues.push(`overflow-x: ${label} ink ${t.ink.w.toFixed(0)}px wider than box ${t.box.w.toFixed(0)}px`);
    if (t.ink.h > 0 && (t.ink.x < -1 || t.ink.y < -1 || t.ink.x + t.ink.w > 1281 || t.ink.y + t.ink.h > 721)) {
      entry.issues.push(`off-stage: ${label} ink leaves the 1280x720 slide`);
    }
    const p = measured.placeholder;
    if (p && t.ink.h > 0) {
      const ow = Math.min(p.x + p.w, t.ink.x + t.ink.w) - Math.max(p.x, t.ink.x);
      const oh = Math.min(p.y + p.h, t.ink.y + t.ink.h) - Math.max(p.y, t.ink.y);
      if (ow > 4 && oh > 4) entry.issues.push(`covers presenter: ${label} overlaps the avatar slot by ${ow.toFixed(0)}x${oh.toFixed(0)}px`);
    }
  }
  for (const img of measured.images) if (img.ok === false) entry.issues.push(`broken image: ${img.src}`);
  // Google Fonts CSS is also referenced as a font src by the app's theme CSS; ignore that noise.
  for (const f of new Set(failures)) if (!/fonts\.(googleapis|gstatic)\.com/.test(f)) entry.issues.push(`asset: ${f}`);
  entry.images = measured.images;

  const slideEl = await page.$('[data-template-v2-html-slide]');
  await (slideEl ?? page).screenshot({ path: png });
  results.push(entry);
}

// ------------------------------------------------------------------ contact sheet
const cells = results.filter((r) => r.png && fs.existsSync(r.png)).map((r) => {
  const b64 = fs.readFileSync(r.png).toString('base64');
  const bad = r.issues.length ? `<b style="color:#c62828"> · ${r.issues.length} issue(s)</b>` : '<b style="color:#2e7d32"> · ok</b>';
  return `<figure><img src="data:image/png;base64,${b64}"><figcaption>#${r.index} · ${r.layout}${bad}</figcaption></figure>`;
});
const cols = Math.min(3, Math.max(1, cells.length));
const sheet = `<!doctype html><html><head><style>
body{margin:0;padding:16px;background:#eef1f5;font:13px system-ui,sans-serif;color:#223}
main{display:grid;grid-template-columns:repeat(${cols},480px);gap:14px}
figure{margin:0;background:#fff;border-radius:6px;padding:6px;box-shadow:0 1px 3px #0002}
img{width:468px;height:263px;display:block;border:1px solid #dde}
figcaption{padding:5px 2px 1px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
</style></head><body><main>${cells.join('')}</main></body></html>`;
await page.unrouteAll({ behavior: 'ignoreErrors' });
await page.setViewportSize({ width: cols * 494 + 32, height: 400 });
await page.setContent(sheet);
const sheetPath = path.join(outDir, 'contact-sheet.png');
await page.screenshot({ path: sheetPath, fullPage: true });

await browser.close();
await vite.close();

const counted = results.filter((r) => !r.skipped);
const issuesTotal = counted.reduce((n, r) => n + r.issues.length, 0);
fs.writeFileSync(path.join(outDir, 'report.json'), JSON.stringify({
  presentation_id: deck.id ?? deckId ?? null, base, issues_total: issuesTotal, contact_sheet: sheetPath,
  slides: results,
}, null, 2));
for (const r of results) {
  const mark = r.skipped ? '-' : r.issues.length ? '✗' : '✓';
  console.log(`${mark} #${r.index} ${r.layout} ${r.png ? path.basename(r.png) : ''}`);
  for (const i of r.issues.slice(0, 12)) console.log(`    - ${i}`);
  if (r.issues.length > 12) console.log(`    … ${r.issues.length - 12} more in report.json`);
}
console.log(`\n${counted.length} slide(s) rendered, ${issuesTotal} issue(s). Contact sheet: ${sheetPath}`);
process.exit(issuesTotal ? 1 : 0);
