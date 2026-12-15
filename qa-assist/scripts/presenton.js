// Shared helpers for the Presenton flows (not a flow: qa-assist runs only scripts/<id>.k6.js).
// Each flow still calls step() itself, one per numbered spec step; these helpers do the work inside.
// Selectors come from the app source; see NOTES.md for where each one lives.
import { expect, env, skip, note, snap, upload, api } from "../lib/qa.js";

export const TEXT_KEY = env.get("CUSTOM_LLM_API_KEY") || env.get("OPENROUTER_API_KEY");
export const TEXT_URL = env.get("CUSTOM_LLM_URL") || "https://openrouter.ai/api/v1";
export const TEXT_MODEL = env.get("CUSTOM_MODEL") || "deepseek/deepseek-v4.1-flash";
export const PEXELS_KEY = env.get("PEXELS_API_KEY");
export const PROMPT_PLACEHOLDER = "Describe your topic, audience, and key points, or attach supporting documents.";

export function requireTextKey() {
  if (!env.has("AUTH_USERNAME", "AUTH_PASSWORD")) skip("AUTH_USERNAME / AUTH_PASSWORD not set");
  if (!TEXT_KEY) skip("neither CUSTOM_LLM_API_KEY nor OPENROUTER_API_KEY is set");
}

// ---- settings (SettingPage.tsx, TextProvider.tsx, ImageProvider.tsx) ----
const textProviderButton = (page) =>
  page.locator('//label[normalize-space()="Select Text Provider"]/following-sibling::button[1]');
const imageProviderButton = (page) =>
  page.locator('//label[normalize-space()="Select Image Provider"]/following-sibling::div[1]//button[@role="combobox"]');
const modelIdButton = (page) =>
  page.locator('//label[normalize-space()="Custom model ID"]/following-sibling::button[1]');
const textKeyInput = (page) => page.getByPlaceholder("Enter your Custom LLM API Key");
const customUrlInput = (page) => page.getByPlaceholder("OpenAI-compatible URL");
const pexelsKeyInput = (page) => page.getByPlaceholder("Enter your Pexels API Key");

// Clicks the cmdk option whose text is exactly `label` (or starts with `prefix`).
export async function clickOption(page, label, prefix) {
  const options = page.getByRole("option");
  await expect(options).toHaveCount(1, { atLeast: true, timeout: 15000 });
  const n = await options.count();
  for (let i = 0; i < n; i++) {
    const text = (await options.nth(i).innerText()).trim();
    if (text === label || (prefix && text.startsWith(prefix))) {
      await options.nth(i).click();
      return true;
    }
  }
  return false;
}

async function expectMaskedKey(page, input, secret, what) {
  await expect(input).toBeVisible({ timeout: 15000 });
  expect(await input.getAttribute("type"), `${what} input type`).toBe("password");
  expect((await input.inputValue()).length > 0, `${what} is set`).toBe(true);
  const plain = await page.evaluate(
    (s) => document.body.innerText.includes(s) || Array.from(document.querySelectorAll("input, textarea")).some((el) => el.type !== "password" && el.value === s),
    secret,
  );
  expect(plain, `${what} shown in plain text`).toBe(false);
}

export async function signInToSettings(page) {
  await page.goto(env.url("/"));
  await expect(page.getByRole("heading", { name: "Sign in to continue" })).toBeVisible({ timeout: 30000 });
  await page.locator("#username").fill(env.require("AUTH_USERNAME"));
  await page.locator("#password").fill(env.require("AUTH_PASSWORD"));
  await page.locator('form button[type="submit"]').click();
  await expect(page.locator("#password")).toBeHidden({ timeout: 30000 });
  expect((await api.json("/api/v1/auth/status")).authenticated, "auth status after sign-in").toBe(true);
  await page.goto(env.url("/settings"));
  await expect(page).toHaveURL(/\/settings/, { timeout: 20000 });
  await expect(textProviderButton(page)).toBeVisible({ timeout: 30000 });
}

/**
 * On /settings: text provider Custom (OpenAI-compatible) with URL, key and model; then images:
 * "pexels" (Pexels + PEXELS_API_KEY), "off" (image generation off), "pexels-or-off" (Pexels when the key
 * is set) or "keep" (don't touch). Saves and checks what the server stored. Returns the images choice made.
 */
export async function setupProviders(page, images = "keep") {
  if (images === "pexels-or-off") images = PEXELS_KEY ? "pexels" : "off";
  await textProviderButton(page).click();
  await page.getByPlaceholder("Search provider...").fill("custom");
  expect(await clickOption(page, "", "Custom"), "Custom text provider option").toBe(true);
  await expect(textProviderButton(page)).toContainText("Custom");
  await textKeyInput(page).fill(TEXT_KEY);
  await customUrlInput(page).fill(TEXT_URL);
  // The model box only appears after "Check models" (lists the endpoint's models: free).
  await page.getByRole("button", { name: "Check models" }).click();
  await expect(modelIdButton(page)).toBeVisible({ timeout: 60000 });
  await modelIdButton(page).click();
  await page.getByPlaceholder("Search or enter a model ID...").fill(TEXT_MODEL);
  expect(await clickOption(page, TEXT_MODEL, `Use “${TEXT_MODEL}”`), `text model option ${TEXT_MODEL}`).toBe(true);
  await expect(modelIdButton(page)).toContainText(TEXT_MODEL);
  await expectMaskedKey(page, textKeyInput(page), TEXT_KEY, "text API key");

  if (images !== "keep") {
    await page.getByRole("button", { name: "Image Provider" }).click();
    const enabled = page.getByRole("switch", { name: "Enable image generation" });
    await expect(enabled).toBeVisible({ timeout: 15000 });
    const want = images === "pexels" ? "true" : "false";
    if ((await enabled.getAttribute("aria-checked")) !== want) await enabled.click();
    await expect(page.locator(`[role="switch"][aria-checked="${want}"][aria-label="Enable image generation"]`)).toHaveCount(1, { timeout: 10000 });
    if (images === "pexels") {
      await imageProviderButton(page).click();
      await page.getByPlaceholder("Search provider...").fill("pexels");
      expect(await clickOption(page, "Pexels", "Pexels"), "Pexels option").toBe(true);
      await expect(imageProviderButton(page)).toContainText("Pexels");
      await pexelsKeyInput(page).fill(PEXELS_KEY);
      await expectMaskedKey(page, pexelsKeyInput(page), PEXELS_KEY, "Pexels API key");
    }
  }

  await page.getByRole("button", { name: "Save Configuration" }).click();
  await expect(page.getByText("Settings saved")).toBeVisible({ timeout: 30000 });
  expect(await page.getByText("Cannot save settings").isVisible(), "'Cannot save settings' warning").toBe(false);
  expect(await page.getByText("Image provider unavailable").isVisible(), "'Image provider unavailable' warning").toBe(false);
  const saved = await api.json("/api/user-config");
  expect(saved.LLM, "saved LLM").toBe("custom");
  expect(saved.CUSTOM_LLM_URL, "saved CUSTOM_LLM_URL").toBe(TEXT_URL);
  expect(saved.CUSTOM_MODEL, "saved CUSTOM_MODEL").toBe(TEXT_MODEL);
  expect(Boolean(saved.CUSTOM_LLM_API_KEY), "saved text key present").toBe(true);
  if (images === "pexels") {
    expect(saved.IMAGE_PROVIDER, "saved IMAGE_PROVIDER").toBe("pexels");
    expect(Boolean(saved.DISABLE_IMAGE_GENERATION), "image generation disabled").toBe(false);
  }
  if (images === "off") expect(Boolean(saved.DISABLE_IMAGE_GENERATION), "image generation disabled").toBe(true);
  note(`saved: text=custom ${TEXT_MODEL} @ ${TEXT_URL}; images=${images === "keep" ? `unchanged (${saved.DISABLE_IMAGE_GENERATION ? "off" : saved.IMAGE_PROVIDER})` : images}`);
  return images;
}

// ---- /upload (UploadPage.tsx, ConfigurationSelects.tsx, SupportingDoc.tsx) ----
export async function openUpload(page) {
  await page.goto(env.url("/upload"));
  await expect(page.getByPlaceholder(PROMPT_PLACEHOLDER)).toBeVisible({ timeout: 60000 });
  // First visit per browser: a 3-step "User guide" tour over the page (it can take a few seconds).
  const skipGuide = page.getByRole("button", { name: "Skip guide" });
  for (let i = 0; i < 16 && !(await skipGuide.isVisible().catch(() => false)); i++) await page.waitForTimeout(500);
  if (await skipGuide.isVisible().catch(() => false)) {
    await skipGuide.click();
    await expect(skipGuide).toBeHidden({ timeout: 5000 });
  }
}

export async function setMode(page, mode /* "Standard" | "Smart" */) {
  await page.locator('[role="group"][aria-label="Presentation mode"] button').filter({ hasText: mode }).click();
  await expect(page.locator('[role="group"][aria-label="Presentation mode"] button[aria-pressed="true"]')).toHaveText(mode);
}

export async function setPrompt(page, text) {
  const prompt = page.getByPlaceholder(PROMPT_PLACEHOLDER);
  await prompt.fill(text);
  await expect(prompt).toHaveValue(text);
}

export async function setSlides(page, n) {
  await page.locator('[data-testid="slides-select"]').click();
  await page.locator("#slides-options input").fill(String(n));
  await page.locator("#slides-options input").press("Enter");
  // "{n} slides", or "Slides {n}" in the compact control on /upload.
  await expect(page.locator('[data-testid="slides-select"]')).toHaveText(new RegExp(`^\\s*(${n} slides|Slides ${n})\\s*$`));
}

// Exactly "English" (not "Auto (English)"); with the keyboard, which is reliable in the popover.
export async function pickEnglish(page) {
  await page.locator('[data-testid="language-select"]').click();
  await page.getByPlaceholder("Search language...").fill("English");
  await expect(page.locator('[role="option"][data-value="English"]')).toBeVisible({ timeout: 10000 });
  const highlighted = page.locator('[role="option"][data-selected="true"]');
  for (let i = 0; i < 5 && (await highlighted.getAttribute("data-value")) !== "English"; i++) await page.keyboard.press("ArrowDown");
  expect(await highlighted.getAttribute("data-value"), "highlighted language").toBe("English");
  await page.keyboard.press("Enter");
  await expect(page.locator('[data-testid="language-select"]')).toHaveText("English");
}

export async function attach(page, files, names) {
  await upload(page, '[data-testid="file-upload-input"]', files);
  const items = page.locator('[data-testid="attached-file-item"]');
  await expect(items).toHaveCount(names.length, { timeout: 20000 });
  for (let i = 0; i < names.length; i++) {
    const all = [];
    for (let k = 0; k < (await items.count()); k++) all.push((await items.nth(k).innerText()).trim());
    expect(all.some((t) => t.includes(names[i])), `${names[i]} listed`).toBe(true);
  }
  expect(await page.getByText("Some files are not supported").isVisible(), "unsupported-file toast").toBe(false);
}

/** Clicks "Generate presentation"; Standard → /outline, Smart → /presentation?…stream=true. */
export async function clickGenerate(page, mode = "Standard") {
  await page.getByRole("button", { name: "Generate presentation" }).click();
  const target = mode === "Smart" ? /\/presentation\?/ : /\/outline\?/;
  // Documents are uploaded and read first: allow time.
  const end = Date.now() + 240000;
  for (;;) {
    if (target.test(page.url())) break;
    const toast = page.locator("[data-sonner-toast]");
    if ((await toast.count()) && /error|failed|could not|unsupported/i.test(await toast.first().innerText().catch(() => ""))) {
      throw new Error(`toast on /upload: ${(await toast.first().innerText()).replace(/\s+/g, " ")}`);
    }
    if (Date.now() > end) throw new Error(`still on ${page.url()} 4 min after Generate`);
    await page.waitForTimeout(1000);
  }
}

// ---- /outline (template choice first, then the outline streams in) ----
export async function pickTemplateOnOutline(page, name) {
  const card = page.getByRole("button", { name: `Open ${name} template`, exact: true });
  await expect(card).toBeVisible({ timeout: 120000 });
  await card.click();
}

/** Waits for the outline, checks its item count, notes it, and clicks Continue. Returns the outline text. */
export async function outlineThenContinue(page, slides) {
  const cont = page.getByRole("button", { name: "Continue" });
  await expect(cont).toBeEnabled({ timeout: 300000 });
  await expect(page.locator('[aria-label^="Move slide "]')).toHaveCount(slides, { timeout: 30000 });
  const text = await page.locator("main").first().innerText().catch(() => page.locator("body").innerText());
  await snap("outline ready");
  await cont.click();
  await expect(page).toHaveURL(/\/presentation\?/, { timeout: 120000 });
  return text;
}

// ---- editor ----
export const thumb = (page, i) => page.locator(`[data-slide-thumbnail-index="${i}"]`);

export async function deckFromApi(id) {
  return api.json(`/api/v1/ppt/presentation/${id}`);
}

/** Waits until the editor's stream ends; returns { id, deck, secs }. Fails on the stream-failed toast. */
export async function waitForDeck(page, { timeout = 600000 } = {}) {
  const started = Date.now();
  const failed = page.getByText("Presentation streaming failed");
  for (;;) {
    if (!/[?&]stream=true/.test(page.url())) break;
    if (await failed.isVisible().catch(() => false)) throw new Error("'Presentation streaming failed' toast");
    if (Date.now() - started > timeout) throw new Error(`deck still streaming after ${Math.round(timeout / 60000)} min`);
    await page.waitForTimeout(1000);
  }
  const m = page.url().match(/[?&]id=([^&]+)/);
  expect(Boolean(m), "presentation id in the editor URL").toBe(true);
  const id = decodeURIComponent(m[1]);
  expect(await failed.isVisible().catch(() => false), "'Presentation streaming failed' toast").toBe(false);
  if (await page.getByText("Some images could not be generated").isVisible().catch(() => false))
    note("WATCH: 'Some images could not be generated' warning shown during generation");
  const deck = await deckFromApi(id);
  return { id, deck, secs: Math.round((Date.now() - started) / 1000) };
}

/** Slide text of a deck from the API, normalised to letters and digits, lowercase. */
export const squash = (s) => String(s || "").toLowerCase().replace(/[^a-z0-9]/g, "");
export const deckText = (deck) => squash(JSON.stringify(deck.slides || []));

/** One snap per slide (thumbnails switch slides). */
export async function snapEverySlide(page, count, label = "slide") {
  await expect(thumb(page, count - 1)).toBeVisible({ timeout: 60000 });
  for (let i = 0; i < count; i++) {
    await thumb(page, i).click();
    await expect(page.locator(`#slide-${i}`)).toBeVisible({ timeout: 20000 });
    await page.waitForTimeout(2000); // let the canvas draw its images
    await snap(`${label} ${i + 1} of ${count}`);
  }
}

/** Every <img> in the editor's slide area that failed to load (HTML-rendered slides only). */
export async function brokenImages(page) {
  return JSON.parse(await page.evaluate(() => JSON.stringify(
    Array.from(document.querySelectorAll('[id^="slide-"] img')).filter((i) => i.complete && i.naturalWidth === 0).map((i) => i.getAttribute("src")),
  )));
}

// ---- decks from documents (documents-generate-*) ----
const MIME = {
  txt: "text/plain", csv: "text/csv", pdf: "application/pdf", png: "image/png", jpg: "image/jpeg",
  docx: "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
  xlsx: "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
  pptx: "application/vnd.openxmlformats-officedocument.presentationml.presentation",
};
export const mimeOf = (name) => MIME[name.split(".").pop()];

/**
 * One deck from documents, through the UI: /upload, attach only `names`, empty prompt, 3 slides, English,
 * then (Standard) the General template, the outline and Continue, or (Smart) straight to the editor; wait
 * for the deck and check 3 slides and every marker in its slide text. Returns a one-line result; throws
 * with what was wrong.
 */
export async function deckFromDocuments(page, { files, names, markers, mode = "Standard", slides = 3 }) {
  await openUpload(page);
  await setMode(page, mode);
  await attach(page, files, names);
  await setSlides(page, slides);
  await pickEnglish(page);
  await clickGenerate(page, mode);
  if (mode === "Standard") {
    await pickTemplateOnOutline(page, "General");
    await outlineThenContinue(page, slides);
  }
  const r = await waitForDeck(page, { timeout: 900000 });
  const n = (r.deck.slides || []).length;
  const text = deckText(r.deck);
  const found = markers.map((m) => `${m}:${text.includes(squash(m)) ? "yes" : "NO"}`);
  const line = `${names.join(" + ")} (${mode}): deck ${r.id} "${r.deck.title}" slides=${n} markers ${found.join(" ")} (${r.secs}s)`;
  note(line);
  await snap(`deck from ${names.join(" + ")}`);
  const problems = [];
  if (n !== slides) problems.push(`${n} slides, expected ${slides}`);
  for (const m of markers) if (!text.includes(squash(m))) problems.push(`marker "${m}" not in the slides`);
  if (problems.length) throw new Error(`${names.join(" + ")}: ${problems.join("; ")} (deck ${r.id})`);
  return line;
}

/** Runs each deck, keeps going after a failure, then fails with every problem (one bad format doesn't hide the rest). */
export async function eachDeck(jobs, run) {
  const failures = [];
  for (const job of jobs) {
    try {
      await run(job);
    } catch (e) {
      if (e?.name === "QaSkip") throw e;
      failures.push(String(e?.message || e).split("\n")[0]);
      note(`FAILED: ${failures[failures.length - 1]}`);
    }
  }
  if (failures.length) throw new Error(`${failures.length} of ${jobs.length} decks failed: ${failures.join(" | ")}`);
}

// ---- custom templates (/custom-template → /templates → /outline) ----
const ANALYZE = 'section[aria-label="Analyze fonts"]';
const MODEL_WARNING = "[data-sonner-toast].template-v2-model-warning-toast";

/** Opens /custom-template (Upload step); notes and dismisses the "Template model warning" toast if shown. */
export async function openCustomTemplate(page) {
  await page.goto(env.url("/custom-template"));
  await expect(page.getByRole("heading", { name: "Create a New Template" })).toBeVisible({ timeout: 30000 });
  await expect(page.locator('nav[aria-label="Template creation progress"] [aria-current="step"]')).toContainText("Upload");
  const warn = page.locator(MODEL_WARNING);
  if (await warn.isVisible({ timeout: 4000 }).catch(() => false)) {
    note(`toast: ${(await warn.innerText()).replace(/\s+/g, " ").trim()}`);
    await snap("template model warning");
    await warn.locator("[data-close-button]").click().catch(() => {});
  }
}

/** Puts the PPTX in the Upload step, checks it is listed, and clicks "Analyze PowerPoint". */
export async function uploadTemplatePptx(page, file) {
  await upload(page, 'input[type=file][accept=".pptx"][aria-label="PowerPoint file"]', file);
  await expect(page.getByText(file.name.replace(/\.pptx$/, ""), { exact: false }).first()).toBeVisible({ timeout: 15000 });
  await page.getByRole("button", { name: "Analyze PowerPoint" }).click();
  await expect(page.locator(ANALYZE)).toBeVisible({ timeout: 120000 });
}

/** The font chips of the Analyze step: [{ label, missing }]. Read at once: all-available decks move on by themselves. */
export async function fontChips(page) {
  const chips = page.locator(`${ANALYZE} button[title]`);
  const out = [];
  for (let i = 0; i < (await chips.count()); i++) {
    const c = chips.nth(i);
    out.push({ label: (await c.innerText()).trim(), missing: !(await c.isDisabled()) });
  }
  return out;
}

/** Waits for the Preview step and checks every slide preview. Returns the number of previews. */
export async function checkTemplatePreviews(page, expected) {
  const first = page.locator('img[alt="Slide 1"]').first();
  const end = Date.now() + 900000;
  for (;;) {
    if (await first.isVisible().catch(() => false)) break;
    const toast = page.locator("[data-sonner-toast]");
    const t = (await toast.count()) ? await toast.first().innerText().catch(() => "") : "";
    if (/failed|invalid|too large/i.test(t)) throw new Error(`toast on /custom-template: ${t.replace(/\s+/g, " ")}`);
    if (Date.now() > end) throw new Error("no slide preview 15 min after Analyze");
    await page.waitForTimeout(2000);
  }
  await expect(page.locator('nav[aria-label="Template creation progress"] [aria-current="step"]')).toContainText("Preview");
  const thumbs = page.locator("button[data-slide-thumbnail-index]");
  await expect(thumbs).toHaveCount(expected, { timeout: 30000 });
  expect(await page.getByText("Preview unavailable").isVisible().catch(() => false), "'Preview unavailable'").toBe(false);
  for (let i = 0; i < expected; i++) {
    await thumbs.nth(i).click();
    const img = page.locator(`img[alt="Slide ${i + 1}"]`).first();
    await expect(img).toBeVisible({ timeout: 30000 });
    const w = await img.evaluate((el) => el.naturalWidth);
    expect(w > 0, `preview ${i + 1} image loaded`).toBe(true);
    await snap(`preview slide ${i + 1}`);
  }
  return expected;
}

/** "Generate Template" → name it → Create; waits for the background job and returns the template id. */
export async function createTemplate(page, name) {
  await page.getByRole("button", { name: "Generate Template" }).click();
  await expect(page.getByRole("heading", { name: "Create Template" })).toBeVisible({ timeout: 30000 });
  const input = page.getByPlaceholder("e.g. Modern Tech Pitch Deck");
  await input.fill("");
  await input.fill(name);
  await snap("name the template");
  await page.getByRole("button", { name: "Create", exact: true }).click();
  await expect(page.getByText("Template generation started")).toBeVisible({ timeout: 60000 });
  await expect(page).toHaveURL(/\/templates\?tab=custom/, { timeout: 60000 });
  const started = Date.now();
  for (;;) {
    const r = await api.json("/api/v1/async-tasks?type=template.create&order_by=created_at&order=desc&limit=20");
    const list = Array.isArray(r) ? r : r.items || r.tasks || r.data || [];
    const task = list.find((t) => t.data && t.data.name === name);
    if (task && task.status === "completed") {
      note(`template "${name}" built in ${Math.round((Date.now() - started) / 1000)}s, id=${task.data.template_v2_id}`);
      return task.data.template_v2_id;
    }
    if (task && task.status === "error") throw new Error(`template job failed: ${JSON.stringify(task.error || task.data).slice(0, 300)}`);
    if (Date.now() - started > 1200000) throw new Error(`template "${name}" still ${task ? task.status : "not listed"} after 20 min`);
    await page.waitForTimeout(5000);
  }
}

/** /templates (Custom tab): searches for the template and checks its card. */
export async function findTemplate(page, name, id) {
  await page.goto(env.url("/templates?tab=custom"));
  await expect(page.getByRole("heading", { name: "Templates" })).toBeVisible({ timeout: 30000 });
  await page.getByPlaceholder("Search by title or keyword").fill(name);
  const card = page.getByRole("button", { name: `Open ${name} template`, exact: true });
  await expect(card).toBeVisible({ timeout: 30000 });
  const all = await api.json("/api/v1/ppt/template/all?page_size=100&default=false");
  const item = (all.items || []).find((t) => t.id === id);
  expect(Boolean(item), "template in /template/all").toBe(true);
  note(`template card: layouts=${item.layout_count} thumbnail=${Boolean(item.thumbnail)}`);
  expect(item.layout_count > 0, "template layouts").toBe(true);
  return item;
}

/** Prompt → /outline → picks the template by name → outline → editor → finished deck that uses the template. */
export async function deckWithTemplate(page, { name, id, prompt, slides }) {
  await openUpload(page);
  await setMode(page, "Standard");
  await setPrompt(page, prompt);
  await setSlides(page, slides);
  await pickEnglish(page);
  await clickGenerate(page, "Standard");
  await expect(page.getByRole("heading", { name: "Custom", exact: true })).toBeVisible({ timeout: 120000 });
  await pickTemplateOnOutline(page, name);
  return outlineThenContinue(page, slides);
}

/** Checks every slide's layout_group is the custom template (no silent fallback to a built-in one). */
export function expectTemplateUsed(deck, id) {
  const groups = (deck.slides || []).map((s) => s.layout_group);
  note(`layout_group per slide: ${groups.join(", ")}`);
  for (let i = 0; i < groups.length; i++) expect(groups[i], `slide ${i + 1} layout_group`).toBe(id);
}
