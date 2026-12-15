// Redact secret values (from .env.qa and the shell) in every text artifact of a run dir.
// Usage: node scripts/scrub.mjs <run dir>. Exit 1 if a secret survives, 2 on bad usage.
import { existsSync, lstatSync, readdirSync, readFileSync, writeFileSync } from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const here = path.dirname(fileURLToPath(import.meta.url));
const envFile = path.join(here, "..", ".env.qa");
if (existsSync(envFile)) process.loadEnvFile(envFile); // never overrides shell values

const dir = process.argv[2];
if (!dir || !existsSync(dir)) { console.error("usage: node scripts/scrub.mjs <run dir>"); process.exit(2); }

const secrets = [...new Set(Object.entries(process.env)
  .filter(([k, v]) => /^QA_.*(KEY|PASSWORD|TOKEN|SECRET)$/.test(k) && v && v.length >= 6)
  .map(([, v]) => v))];
const TEXT = /\.(json|jsonl|md|log|txt|html|xml|csv)$/i;
// Symlinks are skipped so a link out of the run dir can't make us rewrite other files.
const walk = (d) => readdirSync(d).flatMap((f) => {
  const p = path.join(d, f); const st = lstatSync(p);
  return st.isSymbolicLink() ? [] : st.isDirectory() ? walk(p) : [p];
});

let redacted = 0; const leaked = [];
for (const file of walk(dir).filter((f) => TEXT.test(f))) {
  let s = readFileSync(file, "utf8"); const before = s;
  for (const v of secrets) s = s.split(v).join("[REDACTED]");
  s = s.replace(/(Bearer\s+)[A-Za-z0-9._\-]{20,}/g, "$1[REDACTED]").replace(/\bsk-[A-Za-z0-9_\-]{20,}/g, "[REDACTED]");
  if (s !== before) { writeFileSync(file, s); redacted++; }
  if (secrets.some((v) => s.includes(v))) leaked.push(file);
}
// Binary artifacts (traces, screenshots, zips) can't be scrubbed; playwright.config.ts keeps API traces off.
console.log(`scrub: ${redacted} file(s) redacted`);
if (leaked.length) { console.error("still leaking:", leaked); process.exit(1); }
