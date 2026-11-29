// continueWithKey is what render_deck.mjs and shoot.mjs use to send the API key to the app's origin.
// Tested on a page served by a real local server: a page render_deck builds in memory cannot load
// loopback assets from another port at all (Chromium Local Network Access), so it could not show a leak.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import http from 'node:http';
import path from 'node:path';
import { createRequire } from 'node:module';
import { pathToFileURL } from 'node:url';
import { SCRIPTS } from './helpers.mjs';

const req = createRequire(path.resolve(SCRIPTS, '../../../../frontend/package.json'));
const pw = await import(pathToFileURL(req.resolve('playwright')).href);
const chromium = pw.chromium ?? pw.default.chromium;
const { continueWithKey } = await import(pathToFileURL(path.join(SCRIPTS, 'keyroute.mjs')).href);

const listen = (handler) => new Promise((resolve) => {
  const server = http.createServer(handler);
  server.listen(0, '127.0.0.1', () => resolve(server));
});

test('an asset redirect to another origin is followed without the key', async () => {
  const seenOther = [];
  const seenApp = [];
  const other = await listen((q, s) => { seenOther.push(q.headers.authorization); s.writeHead(404); s.end(); });
  const otherUrl = `http://127.0.0.1:${other.address().port}`;
  const app = await listen((q, s) => {
    seenApp.push({ url: q.url, auth: q.headers.authorization });
    if (q.url === '/') {
      s.writeHead(200, { 'content-type': 'text/html' });
      return s.end('<!doctype html><img src="/app_data/images/moved.png">');
    }
    s.writeHead(302, { location: `${otherUrl}/elsewhere.png` });
    s.end();
  });
  const appUrl = `http://127.0.0.1:${app.address().port}`;
  // A real identity provider is not on loopback; turn off Chromium's Local Network Access check so the
  // loopback stand-in for it is reachable, as a public origin would be.
  const browser = await chromium.launch({ args: ['--disable-features=LocalNetworkAccessChecks'] });
  try {
    const page = await browser.newPage();
    await page.route('**/*', (route) => (new URL(route.request().url()).origin === appUrl
      ? continueWithKey(route, 'sk-presenton-test.secret') : route.continue()));
    await page.goto(appUrl, { waitUntil: 'networkidle' });
  } finally {
    await browser.close();
    app.close();
    other.close();
  }
  assert.ok(seenApp.every((r) => r.auth === 'Bearer sk-presenton-test.secret'), JSON.stringify(seenApp));
  assert.ok(seenOther.length > 0, 'the redirect target was never requested');
  assert.deepEqual(seenOther.filter(Boolean), []);
});
