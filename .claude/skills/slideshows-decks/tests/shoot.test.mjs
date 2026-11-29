import { test } from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import http from 'node:http';
import path from 'node:path';
import { spawn } from 'node:child_process';
import { pathToFileURL } from 'node:url';
import { FIXTURES, SCRIPTS, pngSize, runScript, tmpdir } from './helpers.mjs';

const PAGE = pathToFileURL(path.join(FIXTURES, 'shoot_page.html')).href;

test('fit size', () => {
  const out = path.join(tmpdir(), 'feature.png');
  const res = runScript('shoot.mjs', ['--url', PAGE, '--selector', '#feature', '--fit', '800x450', '--scale', '2',
    '--frame', 'rounded', '--out', out]);
  assert.equal(res.code, 0, res.out + res.err);
  assert.deepEqual(pngSize(out), { width: 1600, height: 900 });
});

test('mask changes pixels', () => {
  const dir = tmpdir();
  const plain = path.join(dir, 'plain.png');
  const masked = path.join(dir, 'masked.png');
  assert.equal(runScript('shoot.mjs', ['--url', PAGE, '--selector', 'main', '--out', plain]).code, 0);
  const res = runScript('shoot.mjs', ['--url', PAGE, '--selector', 'main', '--mask', '#private', '--out', masked]);
  assert.equal(res.code, 0, res.out + res.err);
  assert.deepEqual(pngSize(plain), pngSize(masked));
  assert.notDeepEqual(fs.readFileSync(plain), fs.readFileSync(masked));
});

test('mask reaches inside shadow roots', () => {
  const dir = tmpdir();
  const plain = path.join(dir, 'plain.png');
  const masked = path.join(dir, 'masked.png');
  assert.equal(runScript('shoot.mjs', ['--url', PAGE, '--selector', '#shadow-host', '--out', plain]).code, 0);
  const res = runScript('shoot.mjs', ['--url', PAGE, '--selector', '#shadow-host', '--mask', '#secret', '--out', masked]);
  assert.equal(res.code, 0, res.out + res.err);
  assert.notDeepEqual(fs.readFileSync(plain), fs.readFileSync(masked));
});

test('mask or hide selector that matches nothing exits 1', () => {
  for (const flag of ['--mask', '--hide']) {
    const res = runScript('shoot.mjs', ['--url', PAGE, '--selector', 'main', flag, '#not-there',
      '--out', path.join(tmpdir(), 'x.png')]);
    assert.equal(res.code, 1, `${flag}: ${res.out}${res.err}`);
    assert.match(res.err, /#not-there/);
  }
});

test('missing selector exits 1', () => {
  const res = runScript('shoot.mjs', ['--url', PAGE, '--selector', '#nope', '--out', path.join(tmpdir(), 'x.png')]);
  assert.equal(res.code, 1);
  assert.match(res.err, /#nope/);
});

test('image mode frames existing png', () => {
  const dir = tmpdir();
  const master = path.join(dir, 'master.png');
  assert.equal(runScript('shoot.mjs', ['--url', PAGE, '--selector', '#feature', '--scale', '2', '--out', master]).code, 0);
  const framed = path.join(dir, 'framed.png');
  const res = runScript('shoot.mjs', ['--image', master, '--frame', 'browser', '--fit', '640x360', '--scale', '1',
    '--out', framed]);
  assert.equal(res.code, 0, res.out + res.err);
  assert.deepEqual(pngSize(framed), { width: 640, height: 360 });
});

test('usage error exits 2', () => {
  const res = runScript('shoot.mjs', ['--out', path.join(tmpdir(), 'x.png')]);
  assert.equal(res.code, 2);
  assert.match(res.err, /usage/);
});

// Spawned asynchronously: a synchronous spawn would block the event loop serving the page.
function runAsync(args, env) {
  return new Promise((resolve) => {
    const child = spawn(process.execPath, [path.join(SCRIPTS, 'shoot.mjs'), ...args], { env: { ...process.env, ...env } });
    let err = '';
    child.stderr.on('data', (d) => { err += d; });
    child.on('close', (code) => resolve({ code, err }));
  });
}

async function withServer(handler, fn) {
  const server = http.createServer(handler);
  await new Promise((r) => server.listen(0, '127.0.0.1', r));
  try {
    return await fn(`http://127.0.0.1:${server.address().port}`);
  } finally {
    server.close();
  }
}

test('path mode uses SLIDESHOWS_APP_URL over the API base', async () => {
  let hits = 0;
  await withServer((req, res) => {
    hits += 1;
    res.writeHead(200, { 'content-type': 'text/html' });
    res.end('<!doctype html><title>Slideshows</title><script type="module" src="/src/main.ts"></script><h1>Library</h1>');
  }, async (appUrl) => {
    const out = path.join(tmpdir(), 'lib.png');
    const res = await runAsync(['--path', '/', '--out', out],
      { PRESENTON_BASE_URL: 'http://127.0.0.1:9', SLIDESHOWS_APP_URL: appUrl, PRESENTON_API_KEY: 'sk-presenton-test.x' });
    assert.equal(res.code, 0, res.err);
    assert.ok(hits > 0);
    assert.ok(fs.existsSync(out));
  });
});

test('path mode refuses the old Next.js frontend', async () => {
  await withServer((req, res) => {
    res.writeHead(200, { 'content-type': 'text/html' });
    res.end('<!doctype html><title>Presenton</title><script src="/_next/static/chunks/main.js"></script>');
  }, async (base) => {
    const res = await runAsync(['--path', '/', '--out', path.join(tmpdir(), 'x.png')],
      { SLIDESHOWS_APP_URL: base, PRESENTON_API_KEY: 'sk-presenton-test.x' });
    assert.equal(res.code, 1, res.err);
    assert.match(res.err, /Next\.js/);
    assert.match(res.err, /5173/);
  });
});

test('the key does not follow a redirect to another origin', async () => {
  const seenOther = [];
  await withServer((req, res) => {
    seenOther.push(req.headers.authorization);
    res.writeHead(200, { 'content-type': 'text/html' });
    res.end('<!doctype html><title>idp</title><h1>Identity provider</h1>');
  }, async (otherUrl) => {
    await withServer((req, res) => {
      res.writeHead(302, { location: `${otherUrl}/sso` });
      res.end();
    }, async (appUrl) => {
      await runAsync(['--path', '/', '--out', path.join(tmpdir(), 'x.png')],
        { SLIDESHOWS_APP_URL: appUrl, PRESENTON_API_KEY: 'sk-presenton-test.secret' });
    });
  });
  assert.ok(seenOther.length > 0, 'the redirect target was never requested');
  assert.deepEqual(seenOther.filter(Boolean), []);
});

test('path mode sends the key to the app and detects a login redirect', async () => {
  const seen = [];
  const server = http.createServer((req, res) => {
    seen.push({ url: req.url, auth: req.headers.authorization });
    if (req.url.startsWith('/login')) {
      res.writeHead(200, { 'content-type': 'text/html' });
      return res.end('<!doctype html><title>login</title><form>Sign in</form>');
    }
    res.writeHead(200, { 'content-type': 'text/html' });
    res.end('<!doctype html><title>app</title><script>location.replace("/login?next=/")</script>');
  });
  await new Promise((r) => server.listen(0, '127.0.0.1', r));
  const base = `http://127.0.0.1:${server.address().port}`;
  try {
    const res = await runAsync(['--path', '/', '--out', path.join(tmpdir(), 'lib.png')],
      { PRESENTON_BASE_URL: base, PRESENTON_API_KEY: 'sk-presenton-test.x' });
    assert.equal(res.code, 1, res.err);
    assert.match(res.err, /login/);
    assert.equal(seen[0].auth, 'Bearer sk-presenton-test.x');
  } finally {
    server.close();
  }
});
