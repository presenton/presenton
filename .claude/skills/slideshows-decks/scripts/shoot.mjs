#!/usr/bin/env node
// Presentation-ready screenshots and rasterised visuals for the slideshows-decks skill.
//
//   Capture the Slideshows Vue app at $SLIDESHOWS_APP_URL (dev: http://localhost:5173), else $PRESENTON_BASE_URL;
//   the Bearer key is sent to the app's origin only:
//     shoot.mjs --path /p/<id> --out shot.png [--viewport 1440x900] [--scale 2] [--wait-for SEL]
//               [--selector SEL | --clip x,y,w,h] [--hide SEL,..] [--mask SEL,..] [--highlight SEL,..]
//               [--frame none|rounded|browser] [--fit WxH] [--pad N] [--accent #2563eb]
//   Rasterise a local chart/diagram page:   shoot.mjs --url file:///abs/chart.html --selector svg --out chart.png
//   Refit an existing master to a slot:     shoot.mjs --image master.png --fit 560x420 --frame browser --out fit.png
//
// --mask blurs (filter: blur(12px)) and --hide makes invisible; both apply before capture (also inside
// shadow roots) and exit 1 when they match nothing, so use them for anything private (other decks,
// names, emails). --highlight draws an accent ring.
// --fit WxH makes the output exactly (W*scale)x(H*scale) px, the capture contained inside with --pad.
// Exit codes: 0 ok, 1 missing selector / redirected to /login / page error, 2 usage.

import fs from 'node:fs';
import path from 'node:path';
import { createRequire } from 'node:module';
import { fileURLToPath, pathToFileURL } from 'node:url';
import { continueWithKey } from './keyroute.mjs';

const HERE = path.dirname(fileURLToPath(import.meta.url));
const REPO = path.resolve(HERE, '../../../..');
const req = createRequire(path.join(REPO, 'frontend', 'package.json'));

const USAGE = 'usage: shoot.mjs (--path /route | --url URL | --image FILE) --out F.png [--base URL] '
  + '[--viewport 1440x900] [--scale 2] [--wait-for SEL] [--selector SEL | --clip x,y,w,h] [--hide SEL,..] '
  + '[--mask SEL,..] [--highlight SEL,..] [--frame none|rounded|browser] [--fit WxH] [--pad N] [--accent #hex]';

const argv = process.argv.slice(2);
const opt = (name, dflt) => {
  const i = argv.indexOf(`--${name}`);
  return i >= 0 ? argv.splice(i, 2)[1] : dflt;
};
const usageError = (msg) => {
  console.error(`${msg ? `${msg}\n` : ''}${USAGE}`);
  process.exit(2);
};
const fail = (msg) => {
  console.error(msg);
  process.exit(1);
};
const list = (v) => (v ? v.split(',').map((s) => s.trim()).filter(Boolean) : []);
const dims = (v, name) => {
  const m = /^(\d+)x(\d+)$/.exec(v || '');
  if (!m) usageError(`--${name} must look like 1440x900`);
  return { width: Number(m[1]), height: Number(m[2]) };
};

const routePath = opt('path', '');
const url = opt('url', '');
const image = opt('image', '');
const out = opt('out', '');
// The Vue app (UI) can live elsewhere than the API: dev stack = Vite on :5173, API on :5001.
const base = (opt('base', process.env.SLIDESHOWS_APP_URL || process.env.PRESENTON_BASE_URL || 'http://localhost:5001'))
  .replace(/\/$/, '');
const viewport = dims(opt('viewport', '1440x900'), 'viewport');
const scale = Number(opt('scale', '2'));
const waitFor = opt('wait-for', '');
const selector = opt('selector', '');
const clipArg = opt('clip', '');
const hide = list(opt('hide', ''));
const mask = list(opt('mask', ''));
const highlight = list(opt('highlight', ''));
const frame = opt('frame', 'none');
const fitArg = opt('fit', '');
const accent = opt('accent', '#2563eb');
const KEY = process.env.PRESENTON_API_KEY || '';

if ([routePath, url, image].filter(Boolean).length !== 1) usageError('give exactly one of --path, --url, --image');
if (!out) usageError('--out is required');
if (!['none', 'rounded', 'browser'].includes(frame)) usageError('--frame must be none, rounded or browser');
if (!(scale > 0)) usageError('--scale must be a positive number');
if (selector && clipArg) usageError('use --selector or --clip, not both');
const fit = fitArg ? dims(fitArg, 'fit') : null;
const pad = Number(opt('pad', frame === 'none' ? '0' : '24'));
let clip = null;
if (clipArg) {
  const p = clipArg.split(',').map(Number);
  if (p.length !== 4 || p.some((n) => !Number.isFinite(n))) usageError('--clip must be x,y,w,h');
  clip = { x: p[0], y: p[1], width: p[2], height: p[3] };
}

const pw = await import(pathToFileURL(req.resolve('playwright')).href);
const chromium = pw.chromium ?? pw.default?.chromium;
const browser = await chromium.launch();
const done = async (code) => {
  await browser.close();
  process.exit(code);
};

function pngSize(buf) {
  if (buf.length < 24 || buf.readUInt32BE(12) !== 0x49484452) return null;
  return { width: buf.readUInt32BE(16), height: buf.readUInt32BE(20) };
}

async function capture() {
  const context = await browser.newContext({ viewport, deviceScaleFactor: scale });
  const page = await context.newPage();
  const target = routePath ? `${base}${routePath.startsWith('/') ? '' : '/'}${routePath}` : url;
  if (routePath) {
    const origin = new URL(base).origin;
    await page.route('**/*', (route) => {
      // The key goes to the app's origin only, and never follows a redirect elsewhere.
      if (KEY && new URL(route.request().url()).origin === origin) return continueWithKey(route, KEY);
      return route.continue();
    });
  }
  try {
    await page.goto(target, { waitUntil: 'networkidle', timeout: 45000 });
  } catch (e) {
    console.error(`page error loading ${target}: ${e.message.split('\n')[0]}`);
    await done(1);
  }
  if (routePath) {
    await page.waitForTimeout(300); // let a client-side auth redirect land
    if (new URL(page.url()).pathname.startsWith('/login')) {
      console.error(`redirected to /login: the app did not accept the API key at ${base}. `
        + 'Use the chrome-browser skill in your logged-in Chrome instead (see references/visuals.md).');
      await done(1);
    }
    if (await page.$('script[src*="/_next/static/"]')) {
      console.error(`${base} serves the old Next.js frontend (servers/nextjs), not the Slideshows Vue app. `
        + 'Point SLIDESHOWS_APP_URL (or --base) at the Vue app: dev http://localhost:5173 '
        + '(docker compose -f docker-compose.frontend.yml up), prod the nginx front.');
      await done(1);
    }
  }
  if (waitFor) {
    try {
      await page.waitForSelector(waitFor, { timeout: 15000 });
    } catch {
      console.error(`--wait-for selector not found: ${waitFor}`);
      await done(1);
    }
  }
  await page.evaluate(() => document.fonts?.ready);
  // Inline styles through locators: unlike a <style> tag they reach inside open shadow roots, where
  // the app renders its slides. Privacy selectors fail closed: a --mask/--hide that matches nothing
  // means the private data would be in the picture.
  const styleAll = async (selector, css, required) => {
    const loc = page.locator(selector);
    if (!(await loc.count())) {
      if (required) {
        console.error(`no element matches ${selector}: refusing to capture with that data unmasked`);
        await done(1);
      }
      console.error(`warning: no element matches ${selector}`);
      return;
    }
    await loc.evaluateAll((els, rule) => els.forEach((el) => { el.style.cssText += `;${rule}`; }), css);
  };
  for (const s of hide) await styleAll(s, 'visibility:hidden !important', true);
  for (const s of mask) await styleAll(s, 'filter:blur(12px) !important', true);
  for (const s of highlight) {
    await styleAll(s, `outline:4px solid ${accent} !important;outline-offset:4px !important;`
      + `box-shadow:0 0 0 10px ${accent}33 !important;border-radius:8px`, false);
  }
  if (selector) {
    const el = await page.$(selector);
    if (!el) {
      console.error(`selector not found: ${selector}`);
      await done(1);
    }
    return await el.screenshot();
  }
  return await page.screenshot(clip ? { clip } : {});
}

async function compose(buf) {
  const size = pngSize(buf);
  if (!size) usageError('--image must be a PNG');
  const bar = frame === 'browser' ? 30 : 0;
  // CSS size of the capture at the output density.
  const imgW = size.width / scale;
  const imgH = size.height / scale;
  const W = fit ? fit.width : Math.round(imgW + 2 * pad);
  const H = fit ? fit.height : Math.round(imgH + bar + 2 * pad);
  const availW = Math.max(1, W - 2 * pad);
  const availH = Math.max(1, H - 2 * pad - bar);
  const k = Math.min(availW / imgW, availH / imgH, fit ? Infinity : 1);
  const w = imgW * k;
  const h = imgH * k;
  const radius = frame === 'none' ? 0 : 12;
  const shadow = frame === 'none' ? 'none' : '0 12px 32px rgba(15,23,42,.18), 0 2px 6px rgba(15,23,42,.10)';
  const dots = ['#ff5f57', '#febc2e', '#28c840'].map((c) => `<i style="background:${c}"></i>`).join('');
  const html = `<!doctype html><html><head><style>
html,body{margin:0;background:transparent;width:${W}px;height:${H}px;overflow:hidden}
body{display:flex;align-items:center;justify-content:center}
.f{width:${w}px;border-radius:${radius}px;overflow:hidden;box-shadow:${shadow};background:#fff}
.b{height:${bar}px;background:#eef1f5;display:${bar ? 'flex' : 'none'};align-items:center;gap:7px;padding:0 12px;border-bottom:1px solid #dde3ec}
.b i{width:11px;height:11px;border-radius:50%;display:block}
img{display:block;width:${w}px;height:${h}px}
</style></head><body><div class="f"><div class="b">${dots}</div><img src="data:image/png;base64,${buf.toString('base64')}"></div></body></html>`;
  const context = await browser.newContext({ viewport: { width: W, height: H }, deviceScaleFactor: scale });
  const page = await context.newPage();
  await page.setContent(html);
  await page.waitForFunction(() => document.querySelector('img')?.complete);
  return await page.screenshot({ omitBackground: true });
}

let buf;
if (image) {
  if (!fs.existsSync(image)) usageError(`--image not found: ${image}`);
  buf = fs.readFileSync(image);
} else {
  buf = await capture();
}
if (image || frame !== 'none' || fit) buf = await compose(buf);
fs.mkdirSync(path.dirname(path.resolve(out)), { recursive: true });
fs.writeFileSync(out, buf);
const s = pngSize(buf);
console.log(`wrote ${out} (${s?.width}x${s?.height})`);
await done(0);
