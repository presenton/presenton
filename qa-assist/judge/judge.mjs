#!/usr/bin/env node
// Advisory LLM vision judge. It scores recorded decks and never fails a QA run.
// Usage: QA_RUN_DIR=reports/runs/<id> node judge/judge.mjs [--deck name] [--self-test]
//   --deck <name>  judge one deck only
//   --self-test    score judge/fixtures/{good,bad}-slide.png; exits 1 if the model can't tell them apart
import { execFileSync } from "node:child_process";
import { existsSync, mkdirSync, readFileSync, readdirSync, renameSync, rmSync, statSync, writeFileSync } from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const here = path.dirname(fileURLToPath(import.meta.url));
const envFile = path.join(here, "..", ".env.qa");
if (existsSync(envFile)) process.loadEnvFile(envFile);

const { QA_JUDGE_BASE_URL: BASE, QA_JUDGE_API_KEY: KEY, QA_JUDGE_MODEL: MODEL } = process.env;
if (!BASE || !KEY || !MODEL) {
  console.error("judge: QA_JUDGE_BASE_URL/API_KEY/MODEL not set; skipping");
  process.exit(0);
}

const rubric = readFileSync(path.join(here, "rubric.md"), "utf8");
const rubricVersion = Number(/rubric_version:\s*(\d+)/.exec(rubric)?.[1] ?? 0);
const args = process.argv.slice(2);
const onlyDeck = args.includes("--deck") ? args[args.indexOf("--deck") + 1] : null;
const MAX_SLIDES_PER_CALL = 8;
// OpenRouter reports the dollar cost in `usage` when asked; other OpenAI-compatible APIs may reject the field.
const isOpenRouter = /openrouter\.ai/.test(BASE);

const SCHEMA_HINT = `{"slides":[{"index":1,"scores":{"layout":1-5,"readability":1-5,"visual":1-5,"content":1-5},
"issues":[{"code":"TEXT_OVERFLOW","severity":"major","evidence":"..."}]}],
"deck":{"issues":[{"code":"OFF_TOPIC","severity":"blocker","evidence":"..."}],"summary":"one sentence"}}`;

async function callJudge(images, context) {
  const content = [
    {
      type: "text",
      text: `${context}\n\nScore each image as one slide, in order (index starts at 1). Respond with JSON only:\n${SCHEMA_HINT}`,
    },
    ...images.map((b64) => ({ type: "image_url", image_url: { url: `data:image/png;base64,${b64}` } })),
  ];
  for (let attempt = 1; attempt <= 2; attempt++) {
    const res = await fetch(`${BASE.replace(/\/$/, "")}/chat/completions`, {
      method: "POST",
      headers: { "Content-Type": "application/json", Authorization: `Bearer ${KEY}` },
      body: JSON.stringify({
        model: MODEL,
        temperature: 0,
        response_format: { type: "json_object" },
        ...(isOpenRouter ? { usage: { include: true } } : {}),
        messages: [
          { role: "system", content: rubric },
          { role: "user", content },
        ],
      }),
    });
    if (!res.ok) {
      const t = await res.text();
      if (attempt === 2) throw new Error(`judge HTTP ${res.status}: ${t.slice(0, 300)}`);
      continue;
    }
    const body = await res.json();
    const text = body.choices?.[0]?.message?.content ?? "";
    try {
      return { parsed: JSON.parse(text.trim().replace(/^```(json)?|```$/g, "").trim()), usage: body.usage ?? null };
    } catch {
      if (attempt === 2) throw new Error(`judge returned non-JSON: ${text.slice(0, 200)}`);
    }
  }
}

/**
 * Render a PDF to <outDir>/p-NN.png at 60 DPI (cheap image tokens). run-all.sh already renders
 * them for every deck; reuse those when they are at least as new as the PDF, else re-render.
 */
function renderPages(pdf, outDir) {
  const existing = existsSync(outDir)
    ? readdirSync(outDir).filter((f) => /^p-\d{2,}\.png$/.test(f)).sort((a, b) => parseInt(a.slice(2)) - parseInt(b.slice(2)))
    : [];
  if (existing.length && existing.every((f) => statSync(path.join(outDir, f)).mtimeMs >= statSync(pdf).mtimeMs))
    return existing.map((f) => path.join(outDir, f));
  rmSync(outDir, { recursive: true, force: true });
  mkdirSync(outDir, { recursive: true });
  execFileSync("pdftoppm", ["-r", "60", "-png", pdf, path.join(outDir, "p")]);
  // pdftoppm pads page numbers to the width of the last page (p-1 or p-01 or p-001); normalise to p-NN.
  const pages = readdirSync(outDir)
    .map((f) => ({ f, n: Number(/^p-(\d+)\.png$/.exec(f)?.[1]) }))
    .filter((x) => Number.isFinite(x.n))
    .sort((a, b) => a.n - b.n);
  return pages.map(({ f, n }) => {
    const to = path.join(outDir, `p-${String(n).padStart(2, "0")}.png`);
    if (f !== path.basename(to)) renameSync(path.join(outDir, f), to);
    return to;
  });
}

async function judgeImages(pngs, context) {
  const slides = [];
  const deckIssues = [];
  const summaries = [];
  const usage = [];
  for (let i = 0; i < pngs.length; i += MAX_SLIDES_PER_CALL) {
    const batch = pngs.slice(i, i + MAX_SLIDES_PER_CALL);
    const { parsed, usage: u } = await callJudge(
      batch.map((p) => readFileSync(p).toString("base64")),
      context,
    );
    for (const s of parsed.slides ?? []) {
      slides.push({ ...s, index: i + s.index, image: path.basename(batch[s.index - 1] ?? "") });
    }
    deckIssues.push(...(parsed.deck?.issues ?? []));
    if (parsed.deck?.summary) summaries.push(parsed.deck.summary);
    if (u) usage.push(u);
  }
  return { slides, deck: { issues: deckIssues, summary: summaries.join(" ") }, usage };
}

const totalCost = (usage) => usage.reduce((sum, u) => sum + (Number(u.cost) || 0), 0);

if (args.includes("--self-test")) {
  const fx = path.join(here, "fixtures");
  const result = await judgeImages(
    [path.join(fx, "good-slide.png"), path.join(fx, "bad-slide.png")],
    "Deck topic: coffee brewing. Requested language: English.",
  );
  const codes = (s) => new Set((s?.issues ?? []).map((x) => x.code));
  const good = result.slides.find((s) => s.index === 1);
  const bad = result.slides.find((s) => s.index === 2);
  const ok = codes(bad).has("TEXT_OVERFLOW") || codes(bad).has("TEXT_OVERLAP");
  const clean = ![...codes(good)].some((c) =>
    ["TEXT_OVERFLOW", "TEXT_OVERLAP", "BROKEN_IMAGE", "EMPTY_PLACEHOLDER"].includes(c),
  );
  console.log(
    JSON.stringify({ model: MODEL, good: [...codes(good)], bad: [...codes(bad)], usage: result.usage }),
  );
  if (!ok || !clean) {
    console.error("judge self-test FAILED: model cannot tell good from bad; choose another QA_JUDGE_MODEL");
    process.exit(1);
  }
  console.log("judge self-test passed");
  process.exit(0);
}

const runDir = process.env.QA_RUN_DIR;
if (!runDir || !existsSync(path.join(runDir, "decks.jsonl"))) {
  console.error("judge: no decks.jsonl in QA_RUN_DIR; nothing to judge");
  process.exit(0);
}
const decks = readFileSync(path.join(runDir, "decks.jsonl"), "utf8")
  .split("\n")
  .filter((l) => l.trim())
  .map((l) => JSON.parse(l))
  .filter((d) => !onlyDeck || d.name === onlyDeck);
mkdirSync(path.join(runDir, "judge"), { recursive: true });
const index = [];
for (const d of decks) {
  const dir = path.resolve(runDir, d.dir ?? path.join("decks", d.name));
  const pdf = path.join(dir, "deck.pdf");
  if (!existsSync(pdf)) {
    index.push({ name: d.name, error: "no deck.pdf" });
    continue;
  }
  const context = [
    `Deck "${d.name}". Prompt: ${JSON.stringify(d.prompt)}. Template: ${d.template}. Mode: ${d.mode}.`,
    `Requested language: ${d.language ?? "English"}.`,
    d.sourceFiles?.length ? `Generated from attached files: ${d.sourceFiles.join(", ")}.` : "",
    d.expectTerms?.length
      ? `The deck should mention: ${d.expectTerms.join(", ")} (report MISSING_SOURCE_FACTS if none appear).`
      : "",
  ]
    .filter(Boolean)
    .join("\n");
  try {
    const pngs = renderPages(pdf, path.join(dir, "pages"));
    const r = await judgeImages(pngs, context);
    const out = { name: d.name, model: MODEL, rubricVersion, judgedAt: new Date().toISOString(), pages: pngs.length, ...r };
    writeFileSync(path.join(runDir, "judge", `${d.name}.json`), JSON.stringify(out, null, 2));
    const issues = [...r.slides.flatMap((s) => s.issues ?? []), ...r.deck.issues];
    index.push({
      name: d.name,
      pages: pngs.length,
      blockers: issues.filter((i) => i.severity === "blocker").length,
      majors: issues.filter((i) => i.severity === "major").length,
      minors: issues.filter((i) => i.severity === "minor").length,
      cost: totalCost(r.usage),
    });
    console.log(`judged ${d.name}: ${pngs.length} slides, ${issues.length} issues`);
  } catch (e) {
    index.push({ name: d.name, error: String(e?.message ?? e) });
    console.error(`judge failed for ${d.name}: ${e?.message ?? e}`);
  }
}
writeFileSync(
  path.join(runDir, "judge", "index.json"),
  JSON.stringify({ model: MODEL, rubricVersion, cost: index.reduce((s, x) => s + (x.cost ?? 0), 0), decks: index }, null, 2),
);
