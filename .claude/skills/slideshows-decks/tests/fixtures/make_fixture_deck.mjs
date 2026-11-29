// Build presentation-shaped JSON from a bundled template, the way a generated deck
// stores it: each slide's `ui` is a copy of a template layout, and the deck carries
// the template's theme and fonts.
//
//   node make_fixture_deck.mjs <out.json> [--overflow] [--smart-slide]
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const HERE = path.dirname(fileURLToPath(import.meta.url));
const REPO = path.resolve(HERE, '../../../../..');

const WORDS = 'implementation organizational transformation accountability infrastructure collaboration'.split(' ');

function longText(n) {
  let s = '';
  for (let i = 0; s.length < n; i++) s += (s ? ' ' : '') + WORDS[i % WORDS.length];
  return s.slice(0, n);
}

function firstEditableText(node) {
  if (Array.isArray(node)) {
    for (const v of node) {
      const hit = firstEditableText(v);
      if (hit) return hit;
    }
    return null;
  }
  if (!node || typeof node !== 'object') return null;
  if (node.type === 'text' && node.decorative === false && Array.isArray(node.runs)) return node;
  for (const v of Object.values(node)) {
    const hit = firstEditableText(v);
    if (hit) return hit;
  }
  return null;
}

export function makeFixtureDeck({ overflow = false, smartSlide = false, template = 'modern', count = 3 } = {}) {
  const tpl = JSON.parse(fs.readFileSync(path.join(REPO, 'templates', template, 'template.json'), 'utf8'));
  const layouts = (Array.isArray(tpl.layouts) ? tpl.layouts : tpl.layouts?.layouts ?? []).slice(0, count);
  const id = '55555555-5555-5555-5555-555555555555';
  const slides = layouts.map((layout, index) => ({
    id: `fixture-${index}`,
    presentation: id,
    index,
    layout: layout.id,
    layout_group: tpl.id ?? template,
    content: {},
    ui: JSON.parse(JSON.stringify(layout)),
  }));
  if (overflow) {
    const el = firstEditableText(slides[0].ui);
    el.runs = [{ ...el.runs[0], text: longText(600) }];
  }
  if (smartSlide) {
    slides.push({ id: 'fixture-html', presentation: id, index: slides.length, layout: 'smart-html',
      layout_group: 'smart-html', content: {}, ui: null, html_content: '<div>legacy</div>' });
  }
  return { id, title: 'Fixture deck', theme: tpl.theme ?? null, fonts: tpl.fonts ?? null, slides };
}

if (process.argv[1] && path.resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  const out = process.argv[2];
  if (!out) {
    console.error('usage: make_fixture_deck.mjs <out.json> [--overflow] [--smart-slide]');
    process.exit(2);
  }
  const deck = makeFixtureDeck({ overflow: process.argv.includes('--overflow'),
    smartSlide: process.argv.includes('--smart-slide') });
  fs.writeFileSync(out, JSON.stringify(deck, null, 2));
}
