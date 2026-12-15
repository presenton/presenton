// qa-assist flow: documents-extract spec:b298085479fd
import http from "k6/http";
import { flow, flowOptions, step, snap, expect, env, skip, note, api, fixture, upload } from "../lib/qa.js";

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

// soft steps keep the flow going but don't fail it on their own (lib/qa.js): record them and fail
// the flow in a last step, so the gate reflects every failed check.
const softFailures = [];
const recordFailure = (name, fn) => async (p) => {
  try {
    await fn(p);
  } catch (e) {
    if (e?.name !== "QaSkip") softFailures.push(`${name}: ${e?.message || e}`);
    throw e;
  }
};
async function softStep(name, fn, opts) {
  await step(name, recordFailure(name, fn), { ...opts, soft: true });
}

const squash = (s) => String(s || "").toLowerCase().replace(/[^a-z0-9]/g, "");

// Sign-in pattern shared by every flow (see NOTES.md → "Signing in").
async function signIn(page) {
  await page.goto(env.url("/"));
  await expect(page.getByRole("heading", { name: "Sign in to continue" })).toBeVisible({ timeout: 30000 });
  await page.locator("#username").fill(env.require("AUTH_USERNAME"));
  await page.locator("#password").fill(env.require("AUTH_PASSWORD"));
  await page.locator('form button[type="submit"]').click();
  await expect(page.locator("#password")).toBeHidden({ timeout: 30000 });
  expect((await api.json("/api/v1/auth/status")).authenticated, "auth status after sign-in").toBe(true);
}

async function openUpload(page) {
  await page.goto(env.url("/upload"));
  await expect(page.getByPlaceholder(PROMPT_PLACEHOLDER)).toBeVisible({ timeout: 60000 });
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

// The /upload page's calls: upload → decompose (→ the raw response, for error checks).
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

// Upload + decompose + read every text back. Returns [{ name, content }] in response order.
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

  // Spec mismatch: the spec wants all nine listed at once, but /upload takes at most 8 files by design
  // (SupportingDoc.tsx MAX_SUPPORTED_FILES). Closest faithful check: the first eight together, then the
  // ninth on its own after clearing the list; every one listed by name, none rejected, no limit hit.
  await softStep("sign in, open /upload and attach all nine good fixtures (8 + 1)", async () => {
    await signIn(page);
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
    note(`first batch, listed ${listed.length}: ${listed.join(", ")}`);
    await noRejection("first eight");
    await snap("first eight listed");
    for (const g of first) expect(listed.includes(g.name), `${g.name} listed`).toBe(true);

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
    expect(listedLast.includes(last.name), `${last.name} listed`).toBe(true);
  }, { expect: `/upload with ${GOOD[8].name} listed (the other eight were listed before it, see notes); no rejection or limit toast` });

  for (const g of GOOD) {
    await softStep(`extract ${g.name} on its own`, async () => {
      const { out, seconds } = await extract([g.name]);
      note(`${g.name}: decompose took ${seconds}s`);
      expect(out.length, "one text back").toBe(1);
      checkText(g, out[0].content, g.name);
      expect(seconds < 180, `${g.name}: extraction under 3 minutes (took ${seconds}s)`).toBe(true);
    }, { expect: `API only (page unchanged): ${g.name} extracts to text containing "${g.marker}" and ${g.fact}`, screenshot: false, soft: true });
  }

  await softStep("extract several files at once", async () => {
    const batch = ["halvorsen.txt", "marrowfield.docx", "kelpie-text.pdf", "vantor.png"];
    const { out, seconds } = await extract(batch);
    note(`batch: decompose took ${seconds}s; returned ${out.map((o) => o.name).join(", ")}`);
    expect(out.length, "one text per file").toBe(batch.length);
    for (const name of batch) {
      const g = GOOD.find((x) => x.name === name);
      const hits = out.filter((o) => sameFile(o.name, name));
      expect(hits.length, `exactly one text named after ${name}`).toBe(1);
      checkText(g, hits[0].content, `batch ${name}`);
      for (const other of batch.filter((n) => n !== name)) {
        const o = GOOD.find((x) => x.name === other);
        expect(squash(hits[0].content).includes(squash(o.marker)), `batch ${name}: no "${o.marker}" from ${other}`).toBe(false);
      }
    }
  }, { expect: "API only: four texts, each with its own file's marker, matched to the right file name", screenshot: false, soft: true });

  await softStep("legacy.doc is rejected with a clear 400", async () => {
    const { dec } = await uploadAndDecompose(["legacy.doc"]);
    const detail = detailOf(dec);
    note(`legacy.doc decompose: HTTP ${dec.status} detail "${detail}"`);
    expect(dec.status, "legacy.doc decompose status").toBe(400);
    expect(/\.doc\b/i.test(detail), "detail mentions .doc").toBe(true);
    // The app says "save the document in a modern OOXML or OpenDocument format" (OOXML = .docx).
    expect(/docx|OOXML/i.test(detail), "detail says to save it as .docx (OOXML)").toBe(true);
  }, { expect: "API only: HTTP 400 saying .doc isn't supported and to save it as .docx", screenshot: false, soft: true });

  await softStep("corrupt.pdf fails with a clear error naming the file", async () => {
    const { dec } = await uploadAndDecompose(["corrupt.pdf"]);
    const detail = detailOf(dec);
    note(`corrupt.pdf decompose: HTTP ${dec.status} detail "${detail}"`);
    expect(dec.status >= 400, "corrupt.pdf decompose is an error").toBe(true);
    expect(dec.status < 500, `corrupt.pdf: a clear 4xx, not a bare ${dec.status}`).toBe(true);
    expect(detail.includes("corrupt.pdf"), "detail names corrupt.pdf").toBe(true);
    expect(/could not|couldn't|cannot|unable|failed to/i.test(detail), "detail says it couldn't be read").toBe(true);
  }, { expect: "API only: a 4xx whose message names corrupt.pdf and says it couldn't be read", screenshot: false, soft: true });

  await step("on /upload, legacy.doc + generate shows the .doc toast and stays", async () => {
    await openUpload(page);
    await upload(page, '[data-testid="file-upload-input"]', FX["legacy.doc"]);
    await expect(page.locator('[data-testid="attached-file-item"]')).toHaveCount(1, { timeout: 15000 });
    // Documents need an explicit language ("Auto" is refused before any upload).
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
    const toast = page.locator("[data-sonner-toast]").filter({ hasText: ".doc files" });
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
  }, { expect: "/upload still open, legacy.doc attached, an error toast saying .doc isn't supported and to save as .docx" });

  await step("every check passed", async () => {
    if (softFailures.length) throw new Error(`${softFailures.length} step(s) failed: ${softFailures.join(" | ")}`);
  }, { expect: "No failed checks in the steps above", screenshot: false });
});
