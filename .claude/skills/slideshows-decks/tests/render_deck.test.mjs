import { test } from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import { makeFixtureDeck } from './fixtures/make_fixture_deck.mjs';
import { pngSize, runScript, tmpdir } from './helpers.mjs';

function writeDeck(dir, opts) {
  const file = path.join(dir, 'deck.json');
  fs.writeFileSync(file, JSON.stringify(makeFixtureDeck(opts)));
  return file;
}

test('renders clean fixture', () => {
  const dir = tmpdir();
  const out = path.join(dir, 'render');
  const res = runScript('render_deck.mjs', ['--file', writeDeck(dir, {}), '--out', out]);
  assert.equal(res.code, 0, res.out + res.err);
  const report = JSON.parse(fs.readFileSync(path.join(out, 'report.json'), 'utf8'));
  assert.equal(report.issues_total, 0, JSON.stringify(report.slides.map((s) => s.issues)));
  assert.equal(report.slides.length, 3);
  for (const n of ['00', '01', '02']) {
    const png = path.join(out, `slide-${n}.png`);
    assert.ok(fs.existsSync(png), png);
    assert.deepEqual(pngSize(png), { width: 1280, height: 720 });
  }
  assert.ok(fs.existsSync(path.join(out, 'contact-sheet.png')));
  assert.ok(Array.isArray(report.slides[0].images));
});

test('flags overflow', () => {
  const dir = tmpdir();
  const out = path.join(dir, 'render');
  const res = runScript('render_deck.mjs', ['--file', writeDeck(dir, { overflow: true }), '--out', out]);
  assert.equal(res.code, 1, res.out + res.err);
  const report = JSON.parse(fs.readFileSync(path.join(out, 'report.json'), 'utf8'));
  assert.ok(report.issues_total > 0);
  assert.match(report.slides[0].issues[0], /^overflow/);
});

test('skips non-template slide', () => {
  const dir = tmpdir();
  const out = path.join(dir, 'render');
  const res = runScript('render_deck.mjs', ['--file', writeDeck(dir, { smartSlide: true, count: 1 }), '--out', out]);
  assert.equal(res.code, 0, res.out + res.err);
  const report = JSON.parse(fs.readFileSync(path.join(out, 'report.json'), 'utf8'));
  assert.equal(report.slides.length, 2);
  assert.deepEqual(report.slides[1].issues, ['skipped: no template ui']);
  assert.equal(report.issues_total, 0);
});

test('fetch error exits 2', () => {
  const res = runScript('render_deck.mjs', ['55555555-5555-5555-5555-555555555555', '--out', tmpdir()],
    { PRESENTON_API_KEY: 'sk-presenton-test.x' });
  assert.equal(res.code, 2, res.out + res.err);
  assert.match(res.err, /cannot fetch|cannot reach/);
});

test('usage error exits 2', () => {
  const res = runScript('render_deck.mjs', []);
  assert.equal(res.code, 2);
  assert.match(res.err, /usage/);
});
