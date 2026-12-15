// qa-assist flow: documents-extract spec:b298085479fd
import http from "k6/http";
import { flow, flowOptions, step, snap, expect, env, skip, note, api, fixture, upload } from "../lib/qa.js";
// Not automated (judged from the notes): what OCR made of the markers when they still matched (the
// notes show the first 120 characters of every extracted text).
//
// Spec mismatch, step 1: the spec wants all nine good fixtures listed at once, but /upload takes at most
// 8 files by design (SupportingDoc.tsx MAX_SUPPORTED_FILES, toast "Maximum file limit reached"). Closest
// faithful check: the first eight together, then the ninth on its own after clearing the list.
//
// Steps 2-5 use the API calls the /upload page makes (the spec's notes say so: extraction isn't shown in
// the UI). They are soft so one broken format doesn't hide the others; the last `setup:` step fails the
// flow when any of them failed.

// OCR (scanned PDF, png, jpg) is slow; nine single-file extractions plus a batch need room.
export const options = flowOptions({ timeout: "20m" });

const PROMPT_PLACEHOLDER = "Describe your topic, audience, and key points, or attach supporting documents.";

// Good fixtures: name, marker, fact (fixtures/README.md). Bytes are read here, in k6's init stage.
const GOOD = [
  { name: "halvorsen.txt", marker: "Halvorsen Ferry Company", fact: "4812" },
  { name: "quillfeather.csv", marker: "Quillfeather Bakery", fact: "91250" },
  { name: "marrowfield.docx", marker: "Marrowfield Cooperative", fact: "312" },
  { name: "tarnbrook.xlsx", marker: "Tarnbrook Cycles", fact: "7640" },
  { name: "osterveld.pptx", marker: "Osterveld Observatory", fact: "2290" },
  { name: "kelpie-text.pdf", marker: "Kelpie Robotics", fact: "1375" },
  { name: "brindlewood-scanned.pdf", marker: "Brindlewood Library", fact: "5408" },
  { name: "vantor.png", marker: "Vantor Solar", fact: "2604" },
  { name: "corrigan.jpg", marker: "Corrigan Tea House", fact: "15930" },
];
const BATCH = ["halvorsen.txt", "marrowfield.docx", "kelpie-text.pdf", "vantor.png"];
const BAD = ["legacy.doc", "corrupt.pdf"];

const MIME = {
  txt: "text/plain", csv: "text/csv", pdf: "application/pdf", png: "image/png", jpg: "image/jpeg",
  doc: "application/msword",
  docx: "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
  xlsx: "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
  pptx: "application/vnd.openxmlformats-officedocument.presentationml.presentation",
};
const mimeOf = (name) => MIME[name.split(".").pop()];

// For the browser file input (base64) and for raw multipart bodies (bytes).
const FX = {};
const BYTES = {};
for (const name of [...GOOD.map((g) => g.name), ...BAD]) {
  FX[name] = fixture(`../fixtures/docs/${name}`, mimeOf(name));
  // eslint-disable-next-line no-undef
  BYTES[name] = open(`../fixtures/docs/${name}`, "b");
}

// Soft steps keep the flow going but don't fail it on their own (lib/qa.js): record them here and fail
// the flow in the last step, so the gate reflects every failed check.
const softFailures = [];
const recordFailure = (n, fn) => async (p) => {
  try {
    await fn(p);
  } catch (e) {
    if (e?.name !== "QaSkip") softFailures.push(`step ${n}: ${e?.message || e}`);
    throw e;
  }
};

const squash = (s) => String(s || "").toLowerCase().replace(/[^a-z0-9]/g, "");

async function openUpload(page) {
  await page.goto(env.url("/upload"));
  await expect(page.getByPlaceholder(PROMPT_PLACEHOLDER)).toBeVisible({ timeout: 60000 });
  // First visit per browser: a 3-step "User guide" tour over the page.
  const skipGuide = page.getByRole("button", { name: "Skip guide" });
  for (let i = 0; i < 10 && !(await skipGuide.isVisible()); i++) await page.waitForTimeout(300);
  if (await skipGuide.isVisible()) await skipGuide.click();
}

// multipart/form-data with one `files` part per file (k6 object bodies can't repeat a field name).
function multipart(names) {
  const boundary = `----qa${Date.now()}`;
  const enc = (s) => Array.from(s, (c) => c.charCodeAt(0) & 0xff);
  const parts = [];
  for (const name of names) {
    parts.push(...enc(`--${boundary}\r\nContent-Disposition: form-data; name="files"; filename="${name}"\r\nContent-Type: ${mimeOf(name)}\r\n\r\n`));
    parts.push(...new Uint8Array(BYTES[name]));
    parts.push(...enc("\r\n"));
  }
  parts.push(...enc(`--${boundary}--\r\n`));
  return { body: new Uint8Array(parts).buffer, contentType: `multipart/form-data; boundary=${boundary}` };
}

const detailOf = (r) => {
  try {
    const d = r.json().detail;
    return typeof d === "string" ? d : JSON.stringify(d);
  } catch {
    return String(r.body || "").slice(0, 300);
  }
};

// The /upload page's calls: upload → decompose (the raw response, for error checks).
async function uploadAndDecompose(names) {
  const mp = multipart(names);
  const up = http.post(env.url("/api/v1/ppt/files/upload"), mp.body, {
    headers: await api.headers({ "Content-Type": mp.contentType }),
    timeout: "120s",
  });
  expect(up.status, `upload ${names.join(", ")}: HTTP status (${detailOf(up)})`).toBe(200);
  const paths = up.json();
  expect(paths.length, "upload returns one server path per file").toBe(names.length);
  const t0 = Date.now();
  const dec = await api.post("/api/v1/ppt/files/decompose", { file_paths: paths, language: "English" }, { timeout: "600s" });
  return { dec, seconds: Math.round((Date.now() - t0) / 1000) };
}

// Upload + decompose + read every text back: [{ name, content }] in response order.
async function extract(names) {
  const { dec, seconds } = await uploadAndDecompose(names);
  expect(dec.status, `decompose ${names.join(", ")}: HTTP status (${detailOf(dec)})`).toBe(200);
  const out = [];
  for (const item of dec.json()) {
    const r = await api.post("/api/read-file", { filePath: item.file_path });
    expect(r.status, `read-file for ${item.name}: HTTP status`).toBe(200);
    out.push({ name: item.name, content: r.json().content || "" });
  }
  return { out, seconds };
}

function checkText(g, content, where) {
  const text = squash(content);
  note(`${where}: ${content.length} chars; starts "${content.slice(0, 120).replace(/\s+/g, " ")}"`);
  expect(text.length > 0, `${where}: text is not empty`).toBe(true);
  expect(text.includes(squash(g.marker)), `${where}: marker "${g.marker}" in the text`).toBe(true);
  expect(text.includes(g.fact), `${where}: fact ${g.fact} in the text`).toBe(true);
}

// Decompose names files after their server path; match on the original name inside it.
const sameFile = (returned, original) => String(returned).toLowerCase().includes(original.toLowerCase());

export default flow("Every supported document format comes through as text with its marker; bad files get clear errors", async ({ page }) => {
  if (!env.has("AUTH_USERNAME", "AUTH_PASSWORD")) skip("AUTH_USERNAME / AUTH_PASSWORD not set");

  await step("1. Sign in and open /upload; attach all nine good fixtures and check they're listed", recordFailure(1, async () => {
    await page.goto(env.url("/"));
    // AuthGate shows a ~1 s "Loading Presenton…" splash before the form.
    await expect(page.getByRole("heading", { name: "Sign in to continue" })).toBeVisible({ timeout: 30000 });
    await page.locator("#username").fill(env.require("AUTH_USERNAME"));
    await page.locator("#password").fill(env.require("AUTH_PASSWORD"));
    await page.locator('form button[type="submit"]').click();
    await expect(page.locator("#password")).toBeHidden({ timeout: 30000 });
    expect((await api.json("/api/v1/auth/status")).authenticated, "auth status after sign-in").toBe(true);
    await openUpload(page);

    const items = page.locator('[data-testid="attached-file-item"]');
    const listedNames = async () => {
      const out = [];
      for (let i = 0; i < (await items.count()); i++) out.push((await items.nth(i).innerText()).trim());
      return out;
    };
    const noRejection = async (when) => {
      expect(await page.getByText("Some files are not supported").isVisible(), `${when}: unsupported-file toast`).toBe(false);
      expect(await page.getByText("Maximum file limit reached").isVisible(), `${when}: file-limit toast`).toBe(false);
    };
    const first = GOOD.slice(0, 8);
    await upload(page, '[data-testid="file-upload-input"]', first.map((g) => FX[g.name]));
    await expect(items).toHaveCount(first.length, { timeout: 15000 });
    const listed = await listedNames();
    note(`first batch (8, the app's limit), listed ${listed.length}: ${listed.join(", ")}`);
    await noRejection("first eight");
    await snap("first eight listed");
    for (const g of first) expect(listed.some((l) => l.includes(g.name)), `${g.name} listed`).toBe(true);

    for (let n = await items.count(); n > 0; n--) {
      await page.locator('[data-testid="remove-file-button"]').first().click();
      await expect(items).toHaveCount(n - 1, { timeout: 5000 });
    }
    const last = GOOD[8];
    await upload(page, '[data-testid="file-upload-input"]', FX[last.name]);
    await expect(items).toHaveCount(1, { timeout: 15000 });
    const listedLast = await listedNames();
    note(`second batch, listed: ${listedLast.join(", ")}`);
    await noRejection(last.name);
    expect(listedLast.some((l) => l.includes(last.name)), `${last.name} listed`).toBe(true);
  }), { expect: `/upload with ${GOOD[8].name} listed (the other eight were listed before it: the extra snap); no rejection or limit toast`, soft: true });

  await step("2. For each good fixture on its own: upload it and extract its text", recordFailure(2, async () => {
    const problems = [];
    for (const g of GOOD) {
      try {
        const { out, seconds } = await extract([g.name]);
        note(`${g.name}: decompose took ${seconds}s`);
        expect(out.length, `${g.name}: one text back`).toBe(1);
        checkText(g, out[0].content, g.name);
        expect(seconds < 180, `${g.name}: extraction under 3 minutes (took ${seconds}s)`).toBe(true);
      } catch (e) {
        problems.push(`${g.name}: ${e?.message || e}`);
      }
    }
    // Every format is tried before the step fails, so one broken format doesn't hide the others.
    expect(problems, "formats that didn't extract correctly").toEqual([]);
  }), { expect: "API only (the page is unchanged): every format's text holds its marker and fact (see notes)", screenshot: false, soft: true });

  await step("3. Upload and extract several files at once", recordFailure(3, async () => {
    const { out, seconds } = await extract(BATCH);
    note(`batch: decompose took ${seconds}s; returned ${out.map((o) => o.name).join(", ")}`);
    expect(out.length, "one text per file").toBe(BATCH.length);
    for (const name of BATCH) {
      const g = GOOD.find((x) => x.name === name);
      const hits = out.filter((o) => sameFile(o.name, name));
      expect(hits.length, `exactly one text named after ${name}`).toBe(1);
      checkText(g, hits[0].content, `batch ${name}`);
      for (const other of BATCH.filter((n) => n !== name)) {
        const o = GOOD.find((x) => x.name === other);
        expect(squash(hits[0].content).includes(squash(o.marker)), `batch ${name}: no "${o.marker}" from ${other}`).toBe(false);
      }
    }
  }), { expect: "API only: four texts, each with its own file's marker, matched to the right file name", screenshot: false, soft: true });

  await step("4. Upload and extract docs/legacy.doc", recordFailure(4, async () => {
    const { dec } = await uploadAndDecompose(["legacy.doc"]);
    const detail = detailOf(dec);
    note(`legacy.doc decompose: HTTP ${dec.status} detail "${detail}"`);
    expect(dec.status, "legacy.doc decompose status").toBe(400);
    expect(/\.doc\b/i.test(detail), "detail mentions .doc").toBe(true);
    // The app says "save the document in a modern OOXML or OpenDocument format" (OOXML = .docx).
    expect(/docx|OOXML/i.test(detail), "detail says to save it as .docx (OOXML)").toBe(true);
  }), { expect: "API only: HTTP 400 saying .doc isn't supported and to save it as .docx", screenshot: false, soft: true });

  await step("5. Upload and extract docs/corrupt.pdf", recordFailure(5, async () => {
    const { dec } = await uploadAndDecompose(["corrupt.pdf"]);
    const detail = detailOf(dec);
    note(`corrupt.pdf decompose: HTTP ${dec.status} detail "${detail}"`);
    expect(dec.status >= 400, "corrupt.pdf decompose is an error").toBe(true);
    expect(dec.status < 500, `corrupt.pdf: a clear 4xx, not a bare ${dec.status}`).toBe(true);
    expect(detail.includes("corrupt.pdf"), "detail names corrupt.pdf").toBe(true);
    expect(/could not|couldn't|cannot|unable|failed to/i.test(detail), "detail says it couldn't be read").toBe(true);
  }), { expect: "API only: a 4xx whose message names corrupt.pdf and says it couldn't be read", screenshot: false, soft: true });

  await step("6. On /upload, attach docs/legacy.doc and click generate", recordFailure(6, async () => {
    await openUpload(page);
    await upload(page, '[data-testid="file-upload-input"]', FX["legacy.doc"]);
    const items = page.locator('[data-testid="attached-file-item"]');
    await expect(items).toHaveCount(1, { timeout: 15000 });
    await expect(items.first()).toContainText("legacy.doc");
    // Documents need an explicit language ("Auto" is refused before any upload): pick exactly "English".
    await page.locator('[data-testid="language-select"]').click();
    await page.getByPlaceholder("Search language...").fill("English");
    const english = page.locator('[role="option"][data-value="English"]');
    await expect(english).toBeVisible({ timeout: 10000 });
    // A mouse click on the option sometimes times out (popover still animating); the keyboard is reliable.
    const highlighted = page.locator('[role="option"][data-selected="true"]');
    for (let i = 0; i < 5 && (await highlighted.getAttribute("data-value")) !== "English"; i++) {
      await page.keyboard.press("ArrowDown");
    }
    expect(await highlighted.getAttribute("data-value"), "highlighted language").toBe("English");
    await page.keyboard.press("Enter");
    await expect(page.locator('[data-testid="language-select"]')).toHaveText("English");
    await page.getByRole("button", { name: "Generate presentation" }).click();
    // Fail fast if decompose ever succeeds: /outline would start a paid model call.
    const toast = page.locator("[data-sonner-toast]").filter({ hasText: ".doc" });
    let seen = false;
    for (let i = 0; i < 240 && !seen; i++) {
      if (!page.url().includes("/upload")) throw new Error(`left /upload for ${page.url()}`);
      seen = await toast.first().isVisible();
      if (!seen) await page.waitForTimeout(250);
    }
    expect(seen, "a toast with the .doc message").toBe(true);
    const text = (await toast.first().innerText()).replace(/\s+/g, " ");
    note(`toast: "${text}"`);
    expect(/docx|OOXML/i.test(text), "toast says to save it as .docx (OOXML)").toBe(true);
    await page.waitForTimeout(1500);
    await expect(page).toHaveURL(/\/upload/);
  }), { expect: "/upload still open, legacy.doc attached, language English, an error toast saying .doc isn't supported and to save it as .docx", soft: true });

  await step("setup: every check above passed", async () => {
    if (softFailures.length) throw new Error(`failed steps (${softFailures.length}): ${softFailures.join(" | ")}`);
  }, { expect: "No failed checks in the steps above", screenshot: false });
});
