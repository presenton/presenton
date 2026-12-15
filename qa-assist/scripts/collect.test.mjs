// node --test qa-assist/scripts/  (synthetic run dirs in __fixtures__; no Docker, no network)
import { test } from "node:test";
import assert from "node:assert/strict";
import { execFileSync, spawnSync } from "node:child_process";
import { cpSync, existsSync, mkdtempSync, readFileSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import path from "node:path";
import { fileURLToPath } from "node:url";

const here = path.dirname(fileURLToPath(import.meta.url));
const fixtures = path.join(here, "__fixtures__");

/** Copy the fixture runs into a temp reports/runs/ so collect never writes into the repo. */
function collectRunA() {
  const runs = path.join(mkdtempSync(path.join(tmpdir(), "qa-collect-")), "runs");
  for (const r of ["run-a", "run-b", "run-c-paid"]) cpSync(path.join(fixtures, r), path.join(runs, r), { recursive: true });
  const runA = path.join(runs, "run-a");
  execFileSync(process.execPath, [path.join(here, "collect.mjs"), runA], {
    env: { ...process.env, QA_K6_BASELINE: path.join(fixtures, "k6-baseline.json") },
  });
  return {
    out: JSON.parse(readFileSync(path.join(runA, "findings.json"), "utf8")),
    summary: readFileSync(path.join(runA, "summary.md"), "utf8"),
  };
}

test("collect: findings follow the Finding contract and diff against the previous same-paid run", () => {
  const { out } = collectRunA();
  assert.equal(out.previousRun, "20261214-090000-bbbbbbb"); // run-c-paid is newer but paid=1
  const byId = Object.fromEntries(out.findings.map((f) => [f.id, f]));
  for (const f of out.findings) {
    assert.deepEqual(Object.keys(f).filter((k) => !["id", "source", "severity", "title", "where", "evidence", "detail", "newSinceLastRun"].includes(k)), []);
    assert.ok(["test", "judge", "k6", "annotation"].includes(f.source));
    assert.ok(["blocker", "major", "minor", "info"].includes(f.severity));
    assert.ok(Array.isArray(f.evidence));
    assert.equal(typeof f.newSinceLastRun, "boolean");
  }

  const failed = byId["test:api > api/sample.spec.ts > export > exports pdf:failed"];
  assert.equal(failed.severity, "major");
  assert.equal(failed.detail, "Error: pdf page count");
  assert.equal(failed.newSinceLastRun, true);

  const overflow = byId["judge:deck-x#2:TEXT_OVERFLOW"];
  assert.equal(overflow.severity, "major");
  assert.deepEqual(overflow.evidence, ["decks/deck-x/pages/p-02.png"]);
  assert.equal(overflow.newSinceLastRun, false); // also in run-b

  assert.equal(byId["judge:deck-x#1:LOW_CONTRAST"].severity, "minor");
  assert.equal(byId["judge:deck-x#1:LOW_CONTRAST"].newSinceLastRun, true);

  const note = out.findings.find((f) => f.source === "annotation");
  assert.equal(note.severity, "info");
  assert.equal(note.title, "corrupt.pdf -> HTTP 500");
  assert.equal(note.newSinceLastRun, false);

  const slow = byId["k6:http_req_duration{name:/api/v1/ppt/template/all}:slower"];
  assert.equal(slow.severity, "minor"); // +30%
  assert.equal(byId["k6:http_req_duration:slower"], undefined); // +14% is within budget

  assert.equal(out.findings.filter((f) => f.source === "test").length, 1); // the skip is not a finding
  assert.deepEqual(out.gate, { status: "RED", failed: 1 });
  assert.equal(out.verdict, "NO-GO");
});

test("collect: summary.md has the header, gate, verdict and tables", () => {
  const { summary } = collectRunA();
  const lines = summary.split("\n");
  assert.ok(lines[0].startsWith("# Presenton QA run 20261215-100000-aaaaaaa"));
  assert.ok(lines.includes("GATE: RED (1 failed)"));
  assert.ok(lines.includes("Suggested verdict: NO-GO"));
  assert.ok(lines.indexOf("GATE: RED (1 failed)") < lines.indexOf("Suggested verdict: NO-GO"));
  assert.match(summary, /\| SKIPPED \| api \| .*chatgpt deck \| .* \| no ChatGPT login in the QA container \|/);
  assert.match(summary, /\| deck-x \| 2 \| 3\.0 \/ 3\.0 \/ 4\.0 \/ 4\.5 \| 0 \| 1 \| 1 \|/);
  assert.match(summary, /\| http_req_duration\{name:\/api\/v1\/ppt\/template\/all\} \| 650 ms \| 500 ms \| \+30% \|/);
  assert.match(summary, /## New since last run\n\n- \*\*major\*\* test failed/);
  assert.ok(lines.includes("Model: fixture/vision-model (rubric v1), cost: $0.0042"));
});

test("collect: an empty Judge or k6 section says why it did not run", () => {
  const runs = path.join(mkdtempSync(path.join(tmpdir(), "qa-collect-")), "runs");
  const run = path.join(runs, "run-skips");
  cpSync(path.join(fixtures, "run-a"), run, { recursive: true, filter: (src) => !/judge|k6-summary/.test(path.basename(src)) });
  const meta = JSON.parse(readFileSync(path.join(run, "run.json"), "utf8"));
  writeFileSync(path.join(run, "run.json"), JSON.stringify({ ...meta, load: 0 }));
  writeFileSync(path.join(run, "judge.log"), "judge: QA_JUDGE_BASE_URL/API_KEY/MODEL not set; skipping\n");
  execFileSync(process.execPath, [path.join(here, "collect.mjs"), run]);
  const summary = readFileSync(path.join(run, "summary.md"), "utf8");
  assert.match(summary, /## Judge\n\nNot run: judge: QA_JUDGE_BASE_URL\/API_KEY\/MODEL not set; skipping\n/);
  assert.match(summary, /## k6\n\nNot run \(--load not passed\)\.\n/);
});

test("collect: gallery.html groups step screenshots by spec and test, then deck pages; summary counts them", () => {
  const runs = path.join(mkdtempSync(path.join(tmpdir(), "qa-collect-")), "runs");
  const run = path.join(runs, "run-a");
  cpSync(path.join(fixtures, "run-a"), run, { recursive: true });
  execFileSync(process.execPath, [path.join(here, "collect.mjs"), run]);
  const html = readFileSync(path.join(run, "gallery.html"), "utf8");
  const summary = readFileSync(path.join(run, "summary.md"), "utf8");

  // Relative paths only, so the run dir can be moved or zipped; every <img> points at a real file.
  const srcs = [...html.matchAll(/<img src="([^"]+)"/g)].map((m) => m[1]);
  assert.deepEqual(srcs, [
    "screens/sample/exports-pdf/01-start.png",
    "screens/sample/exports-pdf/02-final-failed.png",
    "screens/sample/exports-pptx/01-start.png",
    "screens/sample/exports-pptx/02-after-export.png",
    "decks/deck-x/pages/p-01.png",
    "decks/deck-x/pages/p-02.png",
  ]);
  for (const s of srcs) assert.ok(existsSync(path.join(run, s)), s);
  assert.ok(!html.includes(run), "no absolute paths in the gallery");

  // Grouped spec > test, captioned with step label and the test's result.
  assert.ok(html.indexOf("<h3>sample</h3>") < html.indexOf("<b>exports pdf</b>"));
  assert.match(html, /<b>exports pdf<\/b> <span class="failed">FAILED<\/span>/);
  assert.match(html, /<figcaption>02 after export · <span class="passed">passed<\/span><\/figcaption>/);
  assert.ok(html.indexOf("<h2>Decks</h2>") < html.indexOf("<h3>deck-x (2 slides)</h3>"));

  assert.match(summary, /## Screenshots\n\nGallery: `.*\/run-a\/gallery\.html` \(4 step screenshot\(s\), 1 deck\(s\), 2 slide image\(s\)\)\n/);
  assert.match(summary, /\| sample \| exports pptx \| PASSED \| 2 \|/);
  assert.match(summary, /\| sample \| exports pdf \| FAILED \| 2 \|/);
});

test("collect: a run without screenshots still writes a gallery that says so", () => {
  const runs = path.join(mkdtempSync(path.join(tmpdir(), "qa-collect-")), "runs");
  const run = path.join(runs, "run-b");
  cpSync(path.join(fixtures, "run-b"), run, { recursive: true });
  execFileSync(process.execPath, [path.join(here, "collect.mjs"), run]);
  const html = readFileSync(path.join(run, "gallery.html"), "utf8");
  assert.match(html, /No step screenshots in this run\./);
  assert.match(html, /No decks recorded in this run\./);
  assert.match(readFileSync(path.join(run, "summary.md"), "utf8"), /## Screenshots\n\nGallery: .*\n\nNo step screenshots\.\n/);
});

test("scrub: redacts planted keys in text artifacts and exits 0", () => {
  const dir = mkdtempSync(path.join(tmpdir(), "qa-scrub-"));
  const fake = "qa-fake-key-0123456789abcdef";
  const log = path.join(dir, "container.log");
  writeFileSync(log, `calling provider with key=${fake}\nAuthorization: Bearer abcdefghijklmnopqrstuvwxyz012345\nopenai sk-proj-ABCDEFGHIJKLMNOPQRSTUVWX\n`);
  const r = spawnSync(process.execPath, [path.join(here, "scrub.mjs"), dir], {
    env: { ...process.env, QA_LLM_API_KEY: fake }, encoding: "utf8",
  });
  assert.equal(r.status, 0, r.stderr);
  assert.match(r.stdout, /scrub: 1 file\(s\) redacted/);
  const s = readFileSync(log, "utf8");
  assert.ok(!s.includes(fake));
  assert.ok(s.includes("key=[REDACTED]"));
  assert.ok(s.includes("Bearer [REDACTED]"));
  assert.ok(!s.includes("sk-proj-"));
});
