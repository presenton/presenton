import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { spawnSync } from 'node:child_process';
import { fileURLToPath } from 'node:url';

export const HERE = path.dirname(fileURLToPath(import.meta.url));
export const SCRIPTS = path.resolve(HERE, '../scripts');
export const FIXTURES = path.join(HERE, 'fixtures');

export function tmpdir(prefix = 'slideshows-decks-') {
  return fs.mkdtempSync(path.join(os.tmpdir(), prefix));
}

// Runs a skill script with an unreachable base so nothing leaves the machine.
export function runScript(name, args, env = {}) {
  const res = spawnSync(process.execPath, [path.join(SCRIPTS, name), ...args], {
    encoding: 'utf8',
    timeout: 180000,
    env: { ...process.env, PRESENTON_BASE_URL: 'http://127.0.0.1:9', PRESENTON_API_KEY: '', ...env },
  });
  return { code: res.status, out: res.stdout ?? '', err: res.stderr ?? '' };
}

// Width and height from a PNG's IHDR chunk.
export function pngSize(file) {
  const buf = fs.readFileSync(file);
  if (buf.readUInt32BE(12) !== 0x49484452) throw new Error(`${file} is not a PNG`);
  return { width: buf.readUInt32BE(16), height: buf.readUInt32BE(20) };
}
