// Merge a run dir's Playwright results, judge output and k6 summary into findings.json + summary.md,
// and build gallery.html from the step screenshots (screens/) and deck pages (decks/*/pages/).
// Usage: node scripts/collect.mjs <run dir>
// Env: QA_K6_BASELINE overrides the baseline file (default baselines/k6-baseline.json).
// The Finding field names are a contract with skill/presenton-qa-assist; don't rename them.
import { existsSync, readdirSync, readFileSync, realpathSync, statSync, writeFileSync } from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const here = path.dirname(fileURLToPath(import.meta.url));
if (!process.argv[2] || !existsSync(process.argv[2])) { console.error("usage: node scripts/collect.mjs <run dir>"); process.exit(2); }
const runDir = realpathSync(process.argv[2]);
const readJson = (p) => { try { return JSON.parse(readFileSync(p, "utf8")); } catch { return null; } };
const inRun = (p) => { const r = path.relative(runDir, path.resolve(runDir, p)); return r.startsWith("..") ? null : r; };
const firstLine = (s) => String(s ?? "").replace(/\x1b\[[0-9;]*m/g, "").split("\n").map((l) => l.trim()).find(Boolean) ?? "";
const cell = (s) => String(s ?? "").replace(/\|/g, "\\|").replace(/\s*\n\s*/g, " ");
const SEV = ["blocker", "major", "minor", "info"];
const run = readJson(path.join(runDir, "run.json")) ?? {};

/** @type {{id:string,source:"test"|"judge"|"k6"|"annotation",severity:"blocker"|"major"|"minor"|"info",title:string,where:string,evidence:string[],detail?:string,newSinceLastRun?:boolean}[]} */
const findings = [];
function add(f) { // ids must be unique: suffix repeats (same code twice on one slide)
  let id = f.id; for (let n = 2; findings.some((x) => x.id === id); n++) id = `${f.id}#${n}`;
  findings.push({ ...f, id, evidence: f.evidence ?? [] });
}

// ---- Playwright (results.json from the json reporter) ----
const results = readJson(path.join(runDir, "results.json"));
const tests = []; let runErrors = 0;
function walkSuite(suite, titles) {
  const t = suite.title ? [...titles, suite.title] : titles;
  for (const spec of suite.specs ?? []) for (const test of spec.tests ?? []) {
    const r = test.results?.at(-1) ?? {};
    const status = test.status === "skipped" ? "skipped" : test.status === "unexpected" ? "failed" : test.status === "flaky" ? "flaky" : "passed";
    const seen = new Set();
    const annotations = [...(test.annotations ?? []), ...(r.annotations ?? [])]
      .filter((a) => { const k = `${a.type}\0${a.description}`; return seen.has(k) ? false : seen.add(k); });
    const error = firstLine(r.error?.message ?? r.errors?.[0]?.message);
    tests.push({ project: test.projectName ?? "", title: [...t, spec.title].join(" > "), file: spec.file ?? "", name: spec.title, status, ms: r.duration ?? 0, error, annotations,
      evidence: (r.attachments ?? []).filter((a) => a.path).map((a) => inRun(a.path)).filter(Boolean) });
  }
  for (const s of suite.suites ?? []) walkSuite(s, t);
}
if (results) {
  for (const s of results.suites ?? []) walkSuite(s, []);
  for (const e of results.errors ?? []) {
    runErrors++;
    add({ id: "test:run:error", source: "test", severity: "blocker", title: "Playwright run error", where: "playwright", detail: firstLine(e.message ?? e) });
  }
} else {
  runErrors++;
  add({ id: "test:run:no-results", source: "test", severity: "blocker", title: "no Playwright results.json in the run dir", where: "playwright" });
}
for (const t of tests) {
  const where = `${t.project} > ${t.title}`;
  if (t.status === "failed") add({ id: `test:${where}:failed`, source: "test", severity: /^(setup-|stack$)/.test(t.project) ? "blocker" : "major",
    title: `test failed: ${t.title}`, where, evidence: t.evidence, detail: t.error });
  for (const a of t.annotations.filter((x) => x.type === "finding"))
    add({ id: `annotation:${where}:${a.description}`, source: "annotation", severity: "info", title: a.description ?? "finding", where });
}

// ---- Judge (judge/index.json + judge/<deck>.json) ----
const judgeIndex = readJson(path.join(runDir, "judge", "index.json"));
const judgeRows = [];
const sev = (s) => (SEV.includes(s) ? s : "minor");
for (const d of judgeIndex?.decks ?? []) {
  if (d.error) {
    add({ id: `judge:${d.name}:error`, source: "judge", severity: "info", title: `judge could not score deck ${d.name}`, where: d.name, detail: firstLine(d.error) });
    judgeRows.push({ name: d.name, error: firstLine(d.error) }); continue;
  }
  const j = readJson(path.join(runDir, "judge", `${d.name}.json`)) ?? { slides: [], deck: { issues: [] } };
  for (const s of j.slides ?? []) for (const i of s.issues ?? []) {
    const png = s.image || `p-${String(s.index).padStart(2, "0")}.png`;
    add({ id: `judge:${d.name}#${s.index}:${i.code}`, source: "judge", severity: sev(i.severity), title: `${i.code} on ${d.name} slide ${s.index}`,
      where: `${d.name} slide ${s.index}`, evidence: [`decks/${d.name}/pages/${png}`], detail: i.evidence });
  }
  for (const i of j.deck?.issues ?? [])
    add({ id: `judge:${d.name}:${i.code}`, source: "judge", severity: sev(i.severity), title: `${i.code} on deck ${d.name}`,
      where: d.name, evidence: [`judge/${d.name}.json`], detail: i.evidence });
  const mean = (k) => { const v = (j.slides ?? []).map((s) => s.scores?.[k]).filter((x) => typeof x === "number"); return v.length ? (v.reduce((a, b) => a + b, 0) / v.length).toFixed(1) : "-"; };
  judgeRows.push({ name: d.name, slides: d.pages ?? j.pages ?? (j.slides ?? []).length, means: ["layout", "readability", "visual", "content"].map(mean).join(" / "),
    blockers: d.blockers ?? 0, majors: d.majors ?? 0, minors: d.minors ?? 0 });
}

// ---- k6 (k6-summary.json from --summary-export, vs the committed baseline) ----
const k6 = readJson(path.join(runDir, "k6-summary.json"));
const baseline = readJson(process.env.QA_K6_BASELINE || path.join(here, "..", "baselines", "k6-baseline.json"));
const k6Rows = []; let thresholdFails = 0;
if (k6) {
  const metrics = k6.metrics ?? {};
  const k6Evidence = ["k6-summary.json", ...(existsSync(path.join(runDir, "k6.log")) ? ["k6.log"] : [])];
  const names = new Set([...Object.keys(metrics).filter((k) => k.startsWith("http_req_duration") && metrics[k]["p(95)"] != null), ...Object.keys(baseline?.p95 ?? {})]);
  for (const name of [...names].sort()) {
    const p95 = metrics[name]?.["p(95)"]; const base = baseline?.p95?.[name];
    const delta = typeof p95 === "number" && typeof base === "number" && base > 0 ? ((p95 - base) / base) * 100 : null;
    k6Rows.push({ name, p95, base, delta });
    if (delta != null && delta > 25) add({ id: `k6:${name}:slower`, source: "k6", severity: delta > 100 ? "major" : "minor",
      title: `${name} p95 ${Math.round(delta)}% slower than baseline`, where: name, evidence: k6Evidence, detail: `p95 ${p95.toFixed(0)} ms vs baseline ${base.toFixed(0)} ms` });
  }
  for (const [name, m] of Object.entries(metrics)) for (const [expr, v] of Object.entries(m.thresholds ?? {})) {
    // Legacy --summary-export stores `true` when the threshold FAILED; handleSummary data stores { ok }.
    if (v === true || v?.ok === false) {
      thresholdFails++;
      add({ id: `k6:${name}:${expr}`, source: "k6", severity: "major", title: `k6 threshold failed: ${name} ${expr}`, where: name, evidence: k6Evidence });
    }
  }
}

// ---- Previous run: newest sibling with the same paid flag that has findings ----
const parent = path.dirname(runDir);
const prev = readdirSync(parent)
  .map((n) => path.join(parent, n))
  .filter((p) => p !== runDir && statSync(p).isDirectory() && existsSync(path.join(p, "findings.json")))
  .map((p) => ({ dir: p, run: readJson(path.join(p, "run.json")) ?? {} }))
  .filter((p) => String(p.run.paid ?? "1") === String(run.paid ?? "1") && (!run.startedAt || !p.run.startedAt || p.run.startedAt < run.startedAt))
  .sort((a, b) => String(b.run.startedAt ?? "").localeCompare(String(a.run.startedAt ?? "")) || b.dir.localeCompare(a.dir))[0];
if (prev) {
  const pf = readJson(path.join(prev.dir, "findings.json"));
  const prevIds = new Set((Array.isArray(pf) ? pf : pf?.findings ?? []).map((f) => f.id));
  for (const f of findings) f.newSinceLastRun = !prevIds.has(f.id);
}

// ---- Gate and verdict ----
const failedTests = tests.filter((t) => t.status === "failed").length;
const gateFailed = failedTests + runErrors + thresholdFails;
const gate = gateFailed ? `RED (${gateFailed} failed)` : "GREEN";
const verdict = gateFailed || findings.some((f) => f.source === "judge" && f.severity === "blocker") ? "NO-GO"
  : findings.some((f) => f.severity === "major") ? "GO WITH ISSUES" : "GO";
findings.sort((a, b) => SEV.indexOf(a.severity) - SEV.indexOf(b.severity) || a.id.localeCompare(b.id));
const counts = Object.fromEntries(SEV.map((s) => [s, findings.filter((f) => f.severity === s).length]));
const runId = run.runId ?? path.basename(runDir);
const prevId = prev ? prev.run.runId ?? path.basename(prev.dir) : null;
writeFileSync(path.join(runDir, "findings.json"), JSON.stringify({ runId, previousRun: prevId, gate: { status: gateFailed ? "RED" : "GREEN", failed: gateFailed },
  verdict, counts, findings }, null, 2) + "\n");

// ---- Screenshots (screens/<spec>/<test-slug>/NN-<label>.png from lib/ui.ts snap) and deck pages ----
// Same slug as lib/ui.ts; it maps a results.json test to its screens/ folder.
const slug = (s) => String(s).toLowerCase().normalize("NFKD").replace(/[^a-z0-9]+/g, "-").replace(/^-+|-+$/g, "").slice(0, 80) || "x";
const dirs = (p) => (existsSync(p) ? readdirSync(p, { withFileTypes: true }).filter((d) => d.isDirectory()).map((d) => d.name).sort() : []);
const pngs = (p) => (existsSync(p) ? readdirSync(p).filter((f) => f.endsWith(".png")).sort((a, b) => a.localeCompare(b, "en", { numeric: true })) : []);
const shotGroups = [];
for (const spec of dirs(path.join(runDir, "screens"))) for (const t of dirs(path.join(runDir, "screens", spec))) {
  const test = tests.find((x) => path.basename(x.file).replace(/\.spec\.ts$/, "") === spec && slug(x.name) === t);
  shotGroups.push({ spec, title: test?.name ?? t, status: test?.status ?? "unknown",
    shots: pngs(path.join(runDir, "screens", spec, t)).map((f) => ({ src: `screens/${spec}/${t}/${f}`, label: f.replace(/\.png$/, "").replace(/^(\d+)-/, "$1 ").replace(/-/g, " ") })) });
}
const deckGroups = dirs(path.join(runDir, "decks")).map((name) => ({ name, pages: pngs(path.join(runDir, "decks", name, "pages")).map((f) => `decks/${name}/pages/${f}`) }))
  .filter((d) => d.pages.length);
const shotCount = shotGroups.reduce((n, g) => n + g.shots.length, 0);
const esc = (s) => String(s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
const url = (p) => p.split("/").map(encodeURIComponent).join("/");
const fig = (src, alt, captionHtml) => `<figure><a href="${url(src)}"><img src="${url(src)}" alt="${esc(alt)}" loading="lazy"></a><figcaption>${captionHtml}</figcaption></figure>`;
const H = [
  "<!doctype html>", '<html lang="en"><head><meta charset="utf-8">', `<title>QA evidence ${esc(run.runId ?? path.basename(runDir))}</title>`,
  "<style>body{font:14px system-ui,sans-serif;margin:24px;color:#222}h2{margin-top:32px;border-bottom:1px solid #ddd}h3{margin:20px 0 8px}",
  ".grid{display:flex;flex-wrap:wrap;gap:12px}figure{margin:0;width:320px}img{width:100%;border:1px solid #ccc;background:#fafafa}",
  "figcaption{font-size:12px;margin-top:4px}.passed,.flaky{color:#17703a}.failed{color:#b3261e;font-weight:bold}.skipped,.unknown{color:#777}",
  ".deck figure{width:240px}</style></head><body>",
  `<h1>QA evidence: ${esc(run.runId ?? path.basename(runDir))}</h1>`,
  `<p>${shotCount} step screenshot(s) in ${shotGroups.length} test(s), ${deckGroups.length} deck(s). Key and password fields are masked when the screenshot is taken. Click an image for full size.</p>`,
  "<h2>UI steps</h2>",
  ...(shotGroups.length ? [] : ["<p>No step screenshots in this run.</p>"]),
];
for (const spec of [...new Set(shotGroups.map((g) => g.spec))]) {
  H.push(`<h3>${esc(spec)}</h3>`);
  for (const g of shotGroups.filter((x) => x.spec === spec)) {
    H.push(`<p><b>${esc(g.title)}</b> <span class="${g.status}">${g.status.toUpperCase()}</span></p>`, '<div class="grid">',
      ...g.shots.map((s) => fig(s.src, s.label, `${esc(s.label)} · <span class="${g.status}">${g.status}</span>`)), "</div>");
  }
}
H.push("<h2>Decks</h2>", ...(deckGroups.length ? [] : ["<p>No decks recorded in this run.</p>"]));
for (const d of deckGroups) H.push(`<h3>${esc(d.name)} (${d.pages.length} slides)</h3>`, '<div class="grid deck">',
  ...d.pages.map((p) => fig(p, `${d.name} ${path.basename(p, ".png")}`, esc(path.basename(p, ".png")))), "</div>");
H.push("</body></html>", "");
writeFileSync(path.join(runDir, "gallery.html"), H.join("\n"));

// Why a section has no data: flag not passed, or the tool skipped itself (first line of its log).
const notRun = (flag, log, opt) => {
  if (!flag) return `Not run (${opt} not passed).`;
  const p = path.join(runDir, log);
  return existsSync(p) && firstLine(readFileSync(p, "utf8")) ? `Not run: ${cell(firstLine(readFileSync(p, "utf8")))}` : "Not run (no output).";
};

// ---- summary.md ----
const end = run.finishedAt ? Date.parse(run.finishedAt) : Date.now();
const secs = run.startedAt ? Math.max(0, Math.round((end - Date.parse(run.startedAt)) / 1000)) : null;
const ms = (n) => (n >= 1000 ? `${(n / 1000).toFixed(1)}s` : `${n}ms`);
const by = (s) => tests.filter((t) => t.status === s).length;
const L = [
  `# Presenton QA run ${runId}`, "", `GATE: ${gate}`, `Suggested verdict: ${verdict}`, "",
  `- sha: \`${run.sha ?? "?"}\` on \`${run.branch ?? "?"}\`${run.dirty ? " (dirty working tree)" : ""}`,
  `- flags: paid=${run.paid ?? "?"} judge=${run.judge ?? 0} load=${run.load ?? 0}`,
  `- duration: ${secs == null ? "?" : `${Math.floor(secs / 60)}m ${secs % 60}s`}`,
  `- previous run: ${prevId ?? "none (newSinceLastRun not set)"}`,
  `- findings: ${SEV.map((s) => `${counts[s]} ${s}`).join(", ")}`,
  "", "The verdict is advisory: tests decide the gate; the judge and the agent only add findings.", "",
  `## Tests (${by("passed")} passed, ${failedTests} failed, ${by("skipped")} skipped${by("flaky") ? `, ${by("flaky")} flaky` : ""})`, "",
  "| Result | Project | Test | Time | Note |", "|---|---|---|---|---|",
  ...tests.map((t) => {
    const note = t.status === "failed" ? t.error : t.status === "skipped" ? t.annotations.find((a) => /skip|fixme/.test(a.type))?.description ?? "skipped"
      : t.annotations.filter((a) => a.description).map((a) => `${a.type}: ${a.description}`).join("; ");
    return `| ${t.status.toUpperCase()} | ${cell(t.project)} | ${cell(t.title)} | ${ms(t.ms)} | ${cell(note)} |`;
  }),
  "", "## Judge", "",
  ...(judgeIndex ? [`Model: ${judgeIndex.model ?? "?"} (rubric v${judgeIndex.rubricVersion ?? "?"}), cost: ${typeof judgeIndex.cost === "number" ? `$${judgeIndex.cost.toFixed(4)}` : "n/a"}`, ""] : []),
  ...(judgeRows.length ? ["| Deck | Slides | Mean layout / read / visual / content | Blockers | Majors | Minors |", "|---|---|---|---|---|---|",
    ...judgeRows.map((r) => (r.error ? `| ${cell(r.name)} | - | judge error: ${cell(r.error)} | - | - | - |`
      : `| ${cell(r.name)} | ${r.slides} | ${r.means} | ${r.blockers} | ${r.majors} | ${r.minors} |`))]
    : [judgeIndex ? "No decks to judge." : notRun(Number(run.judge), "judge.log", "--judge")]),
  "", "## k6", "",
  ...(k6Rows.length ? ["| Endpoint | p95 | Baseline | Delta |", "|---|---|---|---|",
    ...k6Rows.map((r) => `| ${cell(r.name)} | ${r.p95 == null ? "missing" : `${r.p95.toFixed(0)} ms`} | ${r.base == null ? "-" : `${r.base.toFixed(0)} ms`} | ${r.delta == null ? "-" : `${r.delta >= 0 ? "+" : ""}${r.delta.toFixed(0)}%`} |`)]
    : [k6 ? "No http_req_duration metrics." : notRun(Number(run.load), "k6.log", "--load")]),
  "", "## Findings", "",
  ...(findings.length ? findings.map((f) => `- **${f.severity}** [${f.source}] ${f.title} (${f.where})${f.newSinceLastRun ? " **NEW**" : ""}`
    + (f.detail ? `\n  - ${cell(f.detail)}` : "") + (f.evidence.length ? `\n  - evidence: ${f.evidence.map((e) => `\`${e}\``).join(", ")}` : "")) : ["None."]),
  "", "## Screenshots", "",
  `Gallery: \`${path.join(runDir, "gallery.html")}\` (${shotCount} step screenshot(s), ${deckGroups.length} deck(s)${deckGroups.length ? `, ${deckGroups.reduce((n, d) => n + d.pages.length, 0)} slide image(s)` : ""})`, "",
  ...(shotGroups.length ? ["| Spec | Test | Result | Screenshots |", "|---|---|---|---|",
    ...shotGroups.map((g) => `| ${cell(g.spec)} | ${cell(g.title)} | ${g.status.toUpperCase()} | ${g.shots.length} |`)] : ["No step screenshots."]),
  "", "## New since last run", "",
  ...(!prev ? ["No previous run with the same paid flag."]
    : findings.some((f) => f.newSinceLastRun) ? findings.filter((f) => f.newSinceLastRun).map((f) => `- **${f.severity}** ${f.title} (\`${f.id}\`)`) : ["Nothing new."]),
  "",
];
writeFileSync(path.join(runDir, "summary.md"), L.join("\n"));
console.log(`collect: GATE: ${gate}; verdict ${verdict}; ${findings.length} finding(s) -> ${path.join(runDir, "summary.md")}`);
