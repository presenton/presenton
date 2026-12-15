// qa-assist flow: deck-end-to-end spec:5ea748e77690
// qa-assist flow: deck-end-to-end
import { flow, flowOptions, step, expect, env, skip, note, snap, artifact, api } from "../lib/qa.js";
// Not automated (judged on the screenshots and the exported files):
// - Step 6/9: text running off a slide, overlapping text, titles swallowing the subtitle (#1063), slides
//   "about pour-over coffee" beyond the keyword check, icons present.
// - Step 7/8: that the picture really shows a coffee dripper, and that it is fitted to its box.
// - Step 12: PDF page count, text and images; PPTX slide count, editable text and media; the generated
//   image inside both files. k6 can't read files: the script checks both downloads are real PDF / PPTX
//   bytes and notes their paths; the agent runs pdfinfo / pdftotext / pdfimages and unzips the PPTX.
// Cost control: the picker's variation count is lowered from 4 to 1 before generating (one FLUX image).

export const options = flowOptions({ timeout: "30m" });

const TEXT_KEY = env.get("CUSTOM_LLM_API_KEY") || env.get("OPENROUTER_API_KEY");
const TEXT_URL = env.get("CUSTOM_LLM_URL") || "https://openrouter.ai/api/v1";
const TEXT_MODEL = env.get("CUSTOM_MODEL") || "deepseek/deepseek-v4.1-flash";
const IMAGE_KEY = env.get("OPENAI_COMPAT_IMAGE_API_KEY") || env.get("OPENROUTER_API_KEY");
const IMAGE_URL = env.get("OPENAI_COMPAT_IMAGE_BASE_URL") || "https://openrouter.ai/api/v1";
const IMAGE_MODEL = env.get("OPENAI_COMPAT_IMAGE_MODEL") || "black-forest-labs/flux.2-klein-4b";

const PROMPT = "Three slides on how to brew pour-over coffee";
const IMAGE_PROMPT = "A pour-over coffee dripper on a wooden table in morning light, photo";
const SLIDES = 3;
// Built-in template with image layouts on most slides (templates/general).
const TEMPLATE = "General";
const TOPIC = /coffee|pour[- ]?over|brew|dripper|filter|grounds/i;
const PLACEHOLDERS = ["Your Name", "[Date]", "```"];

// Build-only switch: QA_REUSE_DECK=<id> reuses a deck an earlier run generated, so fixing steps 7–12
// doesn't pay for a new deck each time. Steps 4–6 are skipped with a note and a setup: step opens that
// deck instead. Never set for the recorded run or "run QA" (the journey must make its own deck).
const REUSE_DECK = env.get("QA_REUSE_DECK", "");
const REUSE_REASON = `QA_REUSE_DECK=${REUSE_DECK}: build run, reusing an existing deck`;
// Step options for a deck-creating step: skipped under the switch (qa-assist 0.5 `skip` option).
const creating = (expectText) => (REUSE_DECK ? { skip: REUSE_REASON, screenshot: false, expect: expectText } : { expect: expectText });
// Its body: with a qa-assist lib that predates the `skip` option, a no-op with a note.
const unlessReused = (fn) => async () => {
  if (REUSE_DECK) {
    note(`skipped: ${REUSE_REASON}`);
    return;
  }
  await fn();
};

// ---- settings locators (SettingPage.tsx, TextProvider.tsx, ImageProvider.tsx, OpenAICompatibleImageFields.tsx) ----
const textProviderButton = (page) =>
  page.locator('//label[normalize-space()="Select Text Provider"]/following-sibling::button[1]');
const imageProviderButton = (page) =>
  page.locator('//label[normalize-space()="Select Image Provider"]/following-sibling::div[1]//button[@role="combobox"]');
const modelIdButton = (page) =>
  page.locator('//label[normalize-space()="Custom model ID"]/following-sibling::button[1]');
const textKeyInput = (page) => page.getByPlaceholder("Enter your Custom LLM API Key");
const customUrlInput = (page) => page.getByPlaceholder("OpenAI-compatible URL");
const imageKeyInput = (page) => page.getByPlaceholder("Key for your image endpoint");
const imageUrlInput = (page) => page.getByPlaceholder("Base URL (include /v1)");
// The picker trigger directly follows the label (CreatableModelInput) or sits in the next div (older builds).
const imageModelButton = (page) =>
  page.locator('//label[normalize-space()="Select image model"]/following::button[@role="combobox"][1]');
// Shown instead of the list when the endpoint lists no models (ImageProvider.tsx:443).
const imageModelInput = (page) => page.getByPlaceholder("e.g. gpt-image-2, gpt-image-1");
// Header pill: "<text provider> (<model>) · <image provider> · <web search>".
const summaryPill = (page) => page.locator("main h3 + p").first();

// ---- editor ----
// The editor shows one slide at a time (#slide-<index>); the side panel's thumbnails switch slides.
const slideBox = (page, i) => page.locator(`#slide-${i}`);
const thumb = (page, i) => page.locator(`[data-slide-thumbnail-index="${i}"]`);
const exportButton = (page) => page.locator('button[aria-label="Export"]');

async function clickOption(page, label, prefix) {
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

// After "Check models": the model list (endpoint lists models) or the free "Image model id" box.
async function waitForImageModelControl(page) {
  const end = Date.now() + 60000;
  while (!(await imageModelButton(page).isVisible().catch(() => false)) && !(await imageModelInput(page).isVisible().catch(() => false))) {
    if (Date.now() > end) throw new Error("neither the image model list nor the model id box appeared after Check models");
    await page.waitForTimeout(500);
  }
}

async function secretInPlainText(page, secret) {
  return page.evaluate(
    (s) =>
      document.body.innerText.includes(s) ||
      Array.from(document.querySelectorAll("input, textarea")).some((el) => el.type !== "password" && el.value === s),
    secret,
  );
}

async function expectMaskedKey(page, input, secret, what) {
  await expect(input).toBeVisible({ timeout: 15000 });
  expect(await input.getAttribute("type"), `${what} input type`).toBe("password");
  expect((await input.inputValue()).length > 0, `${what} is set`).toBe(true);
  expect(await secretInPlainText(page, secret), `${what} shown in plain text`).toBe(false);
}

function savedSummary(c) {
  return `LLM=${c.LLM} url=${c.CUSTOM_LLM_URL} model=${c.CUSTOM_MODEL} image=${c.IMAGE_PROVIDER} ` +
    `imageUrl=${c.OPENAI_COMPAT_IMAGE_BASE_URL} imageModel=${c.OPENAI_COMPAT_IMAGE_MODEL} ` +
    `imageGenDisabled=${Boolean(c.DISABLE_IMAGE_GENERATION)} textKey=${c.CUSTOM_LLM_API_KEY ? "set" : "unset"} ` +
    `imageKey=${c.OPENAI_COMPAT_IMAGE_API_KEY ? "set" : "unset"}`;
}

const basename = (u) => String(u || "").split("?")[0].split("/").pop();

// The picture slots of slide `i`, read from its Konva stage (the editor draws slides on a canvas).
// Icons (SVG) and tiny images are left out. Coordinates are page pixels, ready for page.mouse.
async function imageSlots(page, i) {
  const raw = await page.evaluate((idx) => {
    const host = document.getElementById(`slide-${idx}`);
    if (!host) return JSON.stringify({ error: `no #slide-${idx}` });
    const K = window.Konva;
    const stages = K ? K.stages.filter((st) => host.contains(st.container())) : [];
    const out = { stages: stages.length, slots: [], htmlImgs: host.querySelectorAll("img").length };
    for (const st of stages) {
      const c = st.container().getBoundingClientRect();
      const sx = c.width / st.width();
      const sy = c.height / st.height();
      const nodes = st.find((n) => n.getClassName() === "Image" || (n.getClassName() === "Rect" && n.fill() === "#EEF1F5"));
      for (const n of nodes) {
        const r = n.getClientRect();
        const img = n.getClassName() === "Image" ? n.image() : null;
        const src = img && img.src ? img.src : "";
        const w = r.width * sx;
        const h = r.height * sy;
        if (w < 80 || h < 80) continue;
        if (/\.svg(\?|$)/i.test(src)) continue;
        if (/\/templates\/[^/]+\/static\//.test(src)) continue; // the template's decorative frame, not a picture slot
        out.slots.push({ x: c.x + (r.x + r.width / 2) * sx, y: c.y + (r.y + r.height / 2) * sy, w, h, src, placeholder: !img });
      }
    }
    return JSON.stringify(out);
  }, i);
  return JSON.parse(raw);
}

async function slideCountInEditor(page) {
  return page.locator("[data-slide-thumbnail-index]").count();
}

async function goToSlide(page, i) {
  await thumb(page, i).click();
  await expect(slideBox(page, i)).toBeVisible({ timeout: 20000 });
  await page.waitForTimeout(1500); // let the canvas draw its images
}

async function deckFromApi(id) {
  return api.json(`/api/v1/ppt/presentation/${id}`);
}

// Records the editor's own POST /api/export-presentation answers (k6 has no download events).
async function watchExports(page) {
  await page.evaluate(() => {
    if (window.__qaExportsInstalled) return;
    window.__qaExportsInstalled = true;
    window.__qaExports = {};
    const orig = window.fetch.bind(window);
    window.fetch = async (input, init) => {
      const url = typeof input === "string" ? input : input && input.url;
      const res = await orig(input, init);
      if (url && url.indexOf("/api/export-presentation") !== -1 && url.indexOf("/file") === -1) {
        let format = "unknown";
        try {
          format = JSON.parse((init && init.body) || "{}").format || "unknown";
        } catch (_) {}
        const rec = { status: res.status, path: null };
        window.__qaExports[format] = rec;
        res.clone().json().then((j) => (rec.path = j && j.path)).catch(() => (rec.path = ""));
      }
      return res;
    };
  });
}

async function exportAs(page, format, title) {
  await watchExports(page);
  const label = format.toUpperCase();
  const started = Date.now();
  await expect(exportButton(page)).toBeEnabled({ timeout: 60000 });
  await exportButton(page).click();
  await expect(page.getByText("Export as")).toBeVisible({ timeout: 10000 });
  await page.getByRole("button", { name: label, exact: true }).click();
  const done = page.getByText(`Your ${label} file has been downloaded.`);
  const failed = page.getByText("Export failed");
  const end = Date.now() + 300000;
  for (;;) {
    if (await done.first().isVisible().catch(() => false)) break;
    if (await failed.first().isVisible().catch(() => false)) throw new Error(`"Export failed" toast for ${label}`);
    if (Date.now() > end) throw new Error(`${label} export did not finish within 5 min`);
    await page.waitForTimeout(1000);
  }
  await expect(page.getByText("Export complete").first()).toBeVisible({ timeout: 5000 });
  const rec = JSON.parse(await page.evaluate((f) => JSON.stringify((window.__qaExports || {})[f] || null), format));
  expect(rec !== null, `POST /api/export-presentation for ${label} seen`).toBe(true);
  expect(rec.status, `${label} export HTTP status`).toBe(200);
  expect(String(rec.path || ""), `${label} export path`).toMatch(/^\/api\/export-presentation\/file\?name=/);
  // The download itself (same request the browser's download link makes).
  const file = await api.get(rec.path, { responseType: "binary" });
  expect(file.status, `${label} download HTTP status`).toBe(200);
  const bytes = new Uint8Array(file.body);
  const magic = String.fromCharCode(...bytes.slice(0, 4));
  if (format === "pdf") expect(magic, "PDF magic bytes").toBe("%PDF");
  else expect(magic.slice(0, 2), "PPTX (zip) magic bytes").toBe("PK");
  expect(bytes.length, `${label} size in bytes`).toBeGreaterThan(5000);
  const secs = Math.round((Date.now() - started) / 1000);
  note(`${label} export: ${bytes.length} bytes in ${secs}s, path ${rec.path}`);
  await artifact(`${title}.${format}`, rec.path);
  return { path: rec.path, bytes: bytes.length };
}

export default flow("A user sets up an OpenAI-compatible text model and a FLUX.2 klein image model, turns a prompt into a 3-slide deck, puts a generated image into one of its slides and exports it to PDF and PPTX", async ({ page }) => {
  if (!env.has("AUTH_USERNAME", "AUTH_PASSWORD")) skip("AUTH_USERNAME / AUTH_PASSWORD not set");
  if (!TEXT_KEY) skip("neither CUSTOM_LLM_API_KEY nor OPENROUTER_API_KEY is set");
  if (!IMAGE_KEY) skip("neither OPENAI_COMPAT_IMAGE_API_KEY nor OPENROUTER_API_KEY is set");

  let deckId = null;
  let deckTitle = "";
  let slideCount = 0;
  let imageSlide = -1; // index of the slide whose image step 7 replaces
  let slotBefore = null;
  let generatedUrl = null;
  const exported = {};

  await step("1. Sign in and open /settings", async () => {
    await page.goto(env.url("/"));
    await expect(page.getByRole("heading", { name: "Sign in to continue" })).toBeVisible({ timeout: 30000 });
    await page.locator("#username").fill(env.require("AUTH_USERNAME"));
    await page.locator("#password").fill(env.require("AUTH_PASSWORD"));
    await page.locator('form button[type="submit"]').click();
    await expect(page.locator("#password")).toBeHidden({ timeout: 30000 });
    expect((await api.json("/api/v1/auth/status")).authenticated, "auth status after sign-in").toBe(true);
    note(`before: ${savedSummary(await api.json("/api/user-config"))}`);
    await page.goto(env.url("/settings"));
    await expect(page).toHaveURL(/\/settings/, { timeout: 20000 });
    await expect(textProviderButton(page)).toBeVisible({ timeout: 30000 });
  }, { expect: "/settings open on Text Provider: the sidebar and the text provider picker" });

  await step("2. Choose Custom text and OpenAI Compatible image providers, fill in URLs, keys and models, and save", async () => {
    // Text provider: Custom (OpenAI-compatible).
    await textProviderButton(page).click();
    await page.getByPlaceholder("Search provider...").fill("custom");
    expect(await clickOption(page, "", "Custom"), "Custom text provider option").toBe(true);
    await expect(textProviderButton(page)).toContainText("Custom");
    await textKeyInput(page).fill(TEXT_KEY);
    await customUrlInput(page).fill(TEXT_URL);
    await page.getByRole("button", { name: "Check models" }).click();
    await expect(modelIdButton(page)).toBeVisible({ timeout: 60000 });
    await modelIdButton(page).click();
    await page.getByPlaceholder("Search or enter a model ID...").fill(TEXT_MODEL);
    expect(await clickOption(page, TEXT_MODEL, `Use “${TEXT_MODEL}”`), `text model option ${TEXT_MODEL}`).toBe(true);
    await expect(modelIdButton(page)).toContainText(TEXT_MODEL);
    await expectMaskedKey(page, textKeyInput(page), TEXT_KEY, "text API key");

    // Image provider: OpenAI Compatible (the picker labels it "Custom", described as an
    // "OpenAI-compatible /v1/images endpoint").
    await page.getByRole("button", { name: "Image Provider" }).click();
    const enabled = page.getByRole("switch", { name: "Enable image generation" });
    await expect(enabled).toBeVisible({ timeout: 15000 });
    if ((await enabled.getAttribute("aria-checked")) !== "true") await enabled.click();
    await imageProviderButton(page).click();
    await page.getByPlaceholder("Search provider...").fill("openai_compatible");
    expect(await clickOption(page, "", "Custom"), "OpenAI-compatible image provider option").toBe(true);
    await expect(imageProviderButton(page)).toContainText("Custom");
    await imageKeyInput(page).fill(IMAGE_KEY);
    await imageUrlInput(page).fill(IMAGE_URL);
    await expect(imageUrlInput(page)).toHaveValue(IMAGE_URL);
    await expectMaskedKey(page, imageKeyInput(page), IMAGE_KEY, "image API key");
    // Image model: "Check models" lists the endpoint's models (free); pick FLUX.2 klein.
    await page.getByRole("button", { name: "Check models" }).click();
    await waitForImageModelControl(page);
    if (await imageModelInput(page).isVisible().catch(() => false)) {
      await imageModelInput(page).fill(IMAGE_MODEL);
      note(`image model typed into the "Image model id" box (endpoint listed no models): ${IMAGE_MODEL}`);
    } else {
      await imageModelButton(page).click();
      // Newer builds take any model id ("Use “<id>”"); older ones only search the endpoint's list.
      const freeText = page.getByPlaceholder("Search or enter a model ID...");
      const listOnly = page.getByPlaceholder("Search models...");
      for (let end = Date.now() + 15000; Date.now() < end; await page.waitForTimeout(250)) {
        if ((await freeText.isVisible().catch(() => false)) || (await listOnly.isVisible().catch(() => false))) break;
      }
      let picked = false;
      if (await freeText.isVisible().catch(() => false)) {
        await freeText.fill(IMAGE_MODEL);
        picked = await clickOption(page, IMAGE_MODEL, `Use “${IMAGE_MODEL}”`).catch(() => false);
      } else {
        await listOnly.fill(IMAGE_MODEL.split("/").pop());
        picked = await clickOption(page, IMAGE_MODEL).catch(() => false);
      }
      if (!picked) {
        // The list has no free-text entry: a model the endpoint doesn't list can't be picked here.
        await page.keyboard.press("Escape");
        const shown = (await imageModelButton(page).innerText()).trim();
        note(`FINDING: "${IMAGE_MODEL}" is not in the image model list for ${IMAGE_URL} and the settings page has no ` +
          `free-text model id box; the model shown is "${shown}"`);
        expect(shown, `image model (not offered by the list; only an already-saved value can stay)`).toBe(IMAGE_MODEL);
      }
    }
    if (await imageModelButton(page).isVisible().catch(() => false)) await expect(imageModelButton(page)).toContainText(IMAGE_MODEL);
    else await expect(imageModelInput(page)).toHaveValue(IMAGE_MODEL);

    await page.getByRole("button", { name: "Save Configuration" }).click();
    await expect(page.getByText("Settings saved")).toBeVisible({ timeout: 30000 });
    expect(await page.getByText("Cannot save settings").isVisible(), "'Cannot save settings' warning").toBe(false);
    expect(await page.getByText("Image provider unavailable").isVisible(), "'Image provider unavailable' warning").toBe(false);
    const saved = await api.json("/api/user-config");
    note(`saved: ${savedSummary(saved)}`);
    expect(saved.LLM, "saved LLM").toBe("custom");
    expect(saved.CUSTOM_LLM_URL, "saved CUSTOM_LLM_URL").toBe(TEXT_URL);
    expect(saved.CUSTOM_MODEL, "saved CUSTOM_MODEL").toBe(TEXT_MODEL);
    expect(saved.IMAGE_PROVIDER, "saved IMAGE_PROVIDER").toBe("openai_compatible");
    expect(saved.OPENAI_COMPAT_IMAGE_BASE_URL, "saved OPENAI_COMPAT_IMAGE_BASE_URL").toBe(IMAGE_URL);
    expect(saved.OPENAI_COMPAT_IMAGE_MODEL, "saved OPENAI_COMPAT_IMAGE_MODEL").toBe(IMAGE_MODEL);
    expect(Boolean(saved.DISABLE_IMAGE_GENERATION), "image generation disabled").toBe(false);
    expect(Boolean(saved.CUSTOM_LLM_API_KEY), "saved text key present").toBe(true);
    expect(Boolean(saved.OPENAI_COMPAT_IMAGE_API_KEY), "saved image key present").toBe(true);
  }, { expect: "Image Provider tab: Custom (OpenAI-compatible) with the masked key, the base URL and the FLUX.2 klein model; a 'Settings saved' toast, no 'Image provider unavailable' warning" });

  // Soft: the Custom model ID box is known to be missing after a reload (major, open). The model is
  // still checked through the header pill, and the journey goes on.
  await step("3. Reload /settings", async () => {
    await page.reload();
    await expect(textProviderButton(page)).toBeVisible({ timeout: 30000 });
    await expect(textProviderButton(page)).toContainText("Custom");
    await expect(customUrlInput(page)).toHaveValue(TEXT_URL);
    await expect(summaryPill(page)).toContainText(`Custom (${TEXT_MODEL})`);
    await expectMaskedKey(page, textKeyInput(page), TEXT_KEY, "text API key");
    await page.getByRole("button", { name: "Image Provider" }).click();
    await expect(imageProviderButton(page)).toBeVisible({ timeout: 15000 });
    await expect(imageProviderButton(page)).toContainText("Custom");
    await expect(imageUrlInput(page)).toHaveValue(IMAGE_URL);
    await expectMaskedKey(page, imageKeyInput(page), IMAGE_KEY, "image API key");
    // The saved image model is only shown in the list box, which appears after "Check models" (free).
    await page.getByRole("button", { name: "Check models" }).click();
    await waitForImageModelControl(page);
    if (await imageModelButton(page).isVisible().catch(() => false)) await expect(imageModelButton(page)).toContainText(IMAGE_MODEL);
    else await expect(imageModelInput(page)).toHaveValue(IMAGE_MODEL);
    // Last: the Custom model ID box (known to be missing after a reload).
    await page.getByRole("button", { name: "Text Provider" }).click();
    await expect(modelIdButton(page)).toBeVisible({ timeout: 15000 });
    await expect(modelIdButton(page)).toContainText(TEXT_MODEL);
  }, { soft: true, expect: "Still Custom with the same URL and model (header pill 'Custom (<model>)'), keys masked; the image provider still Custom/OpenAI-compatible with FLUX.2 klein" });

  await step("4. Open /upload, type the prompt, set 3 slides, pick English, and continue", unlessReused(async () => {
    await page.goto(env.url("/upload"));
    // First visit shows a 3-step user guide over the page (it can take a few seconds to appear).
    const skipGuide = page.getByRole("button", { name: "Skip guide" });
    const prompt = page.getByPlaceholder("Describe your topic, audience, and key points, or attach supporting documents.");
    await expect(prompt).toBeVisible({ timeout: 30000 });
    const guideEnd = Date.now() + 8000;
    while (Date.now() < guideEnd) {
      if (await skipGuide.isVisible().catch(() => false)) {
        await skipGuide.click();
        await expect(skipGuide).toBeHidden({ timeout: 5000 });
        break;
      }
      await page.waitForTimeout(500);
    }
    // Standard mode: the prompt goes to the outline page first (Smart would stream the deck directly).
    const standard = page.locator('[role="group"][aria-label="Presentation mode"] button').filter({ hasText: "Standard" });
    await standard.click();
    await expect(page.locator('[role="group"][aria-label="Presentation mode"] button[aria-pressed="true"]')).toHaveText("Standard");
    await prompt.fill(PROMPT);
    await expect(prompt).toHaveValue(PROMPT);
    // Slides: 3 is not a preset (5+), so type it in the popover's number box.
    await page.locator('[data-testid="slides-select"]').click();
    await page.locator("#slides-options input").fill(String(SLIDES));
    await page.locator("#slides-options input").press("Enter");
    // Label is "{n} slides", or "Slides {n}" in the compact control on /upload.
    await expect(page.locator('[data-testid="slides-select"]')).toHaveText(new RegExp(`^\\s*(${SLIDES} slides|Slides ${SLIDES})\\s*$`));
    // Language: exactly "English" (not "Auto (English)").
    await page.locator('[data-testid="language-select"]').click();
    await page.getByPlaceholder("Search language...").fill("English");
    await page.getByRole("option", { name: "English", exact: true }).click();
    await expect(page.locator('[data-testid="language-select"]')).toHaveText("English");
    await snap("4 upload filled in");
    await page.getByRole("button", { name: "Generate presentation" }).click();
    await expect(page).toHaveURL(/\/outline\?/, { timeout: 60000 });
  }), creating("Outline page opened (template choice first) after the prompt, 3 slides, English and Standard mode were set on /upload"));

  await step("5. On the outline page, check the outline and generate the presentation", unlessReused(async () => {
    // The outline page asks for a template first; pick the built-in General template explicitly.
    const card = page.getByRole("button", { name: `Open ${TEMPLATE} template`, exact: true });
    await expect(card).toBeVisible({ timeout: 60000 });
    await card.click();
    // The outline streams in; "Continue" is enabled once it's done.
    const cont = page.getByRole("button", { name: "Continue" });
    await expect(cont).toBeEnabled({ timeout: 300000 });
    const items = page.locator('[aria-label^="Move slide "]');
    await expect(items).toHaveCount(SLIDES, { timeout: 30000 });
    const text = await page.locator("body").innerText();
    expect(text, "outline about pour-over coffee").toMatch(TOPIC);
    const url = page.url();
    const m = url.match(/[?&]id=([^&]+)/);
    note(`outline: ${SLIDES} items, presentation id in the outline URL ${m ? m[1] : "(none)"}`);
    await snap("5 outline ready");
    await cont.click();
    await expect(page).toHaveURL(/\/presentation\?/, { timeout: 120000 });
  }), creating("An outline of 3 items about pour-over coffee with short titles; Continue starts the deck generation in the editor"));

  await step("6. Wait for the presentation to finish in the editor", unlessReused(async () => {
    // The editor drops `stream=true` from its URL when the stream completes.
    const started = Date.now();
    await expect(page).not.toHaveURL(/[?&]stream=true/, { timeout: 600000 });
    const m = page.url().match(/[?&]id=([^&]+)/);
    expect(Boolean(m), "presentation id in the editor URL").toBe(true);
    deckId = decodeURIComponent(m[1]);
    expect(await page.getByText("Presentation streaming failed").isVisible().catch(() => false), "'Presentation streaming failed' toast").toBe(false);
    const someImagesFailed = await page.getByText("Some images could not be generated").isVisible().catch(() => false);
    if (someImagesFailed) note("WATCH: 'Some images could not be generated' warning shown during generation");
    await expect(thumb(page, SLIDES - 1)).toBeVisible({ timeout: 60000 });
    const deck = await deckFromApi(deckId);
    deckTitle = deck.title || "";
    slideCount = (deck.slides || []).length;
    note(`deck id=${deckId} title="${deckTitle}" slides=${slideCount} (generation ${Math.round((Date.now() - started) / 1000)}s after Continue)`);
    expect(slideCount, "slides in the deck (API)").toBe(SLIDES);
    expect(await slideCountInEditor(page), "slides in the editor").toBe(SLIDES);
    const body = JSON.stringify(deck.slides);
    for (const p of PLACEHOLDERS) expect(body.includes(p), `placeholder "${p}" in the slides`).toBe(false);
    expect(body, "slides about pour-over coffee").toMatch(TOPIC);
    expect(String(deck.language || "English"), "deck language").toMatch(/English/);
  }), creating("The editor with 3 slides about pour-over coffee: short titles, no 'Your Name' / '[Date]' placeholders, no code fences, nothing running off a slide"));

  if (REUSE_DECK) {
    await step("setup: open the reused deck (QA_REUSE_DECK)", async () => {
      deckId = REUSE_DECK;
      await page.goto(env.url(`/presentation?id=${encodeURIComponent(deckId)}`));
      await expect(thumb(page, 0)).toBeVisible({ timeout: 60000 });
      const deck = await deckFromApi(deckId);
      deckTitle = deck.title || "";
      slideCount = (deck.slides || []).length;
      note(`REUSED deck id=${deckId} title="${deckTitle}" slides=${slideCount}: steps 4–6 did not run in this build run`);
      expect(slideCount, "slides in the reused deck (API)").toBe(SLIDES);
      await expect(thumb(page, SLIDES - 1)).toBeVisible({ timeout: 30000 });
    }, { expect: "The editor open on the reused deck, 3 slides" });
  }

  await step("7. In this deck, click an image on a slide, open the picker's generate tab, type the prompt and generate", async () => {
    expect(Boolean(deckId), "deck id from step 6").toBe(true);
    expect(page.url(), "still on this deck").toContain(deckId);
    // First slide of this deck that has a picture slot.
    const seen = [];
    for (let i = 0; i < slideCount && imageSlide < 0; i++) {
      await goToSlide(page, i);
      const info = await imageSlots(page, i);
      seen.push(`slide ${i + 1}: stages=${info.stages} slots=${info.slots ? info.slots.length : 0} htmlImgs=${info.htmlImgs}${info.error ? " " + info.error : ""}`);
      if (info.slots && info.slots.length) {
        imageSlide = i;
        slotBefore = info.slots[0];
      }
    }
    note(`image slots: ${seen.join("; ")}`);
    if (imageSlide < 0) throw new Error("no image slot in the generated deck");
    note(`using slide ${imageSlide + 1}; its image before: ${slotBefore.placeholder ? "(gray placeholder)" : basename(slotBefore.src)}`);
    // Click the image: it gets selected and its toolbar offers "Replace image" (the picker). An image
    // inside a group selects the group first ("Ungroup" toolbar); a double-click selects the image.
    await page.mouse.click(slotBefore.x, slotBefore.y);
    const replace = page.locator('button[aria-label="Replace image"]');
    const clickEnd = Date.now() + 3000;
    while (Date.now() < clickEnd && !(await replace.isVisible().catch(() => false))) await page.waitForTimeout(300);
    if (!(await replace.isVisible().catch(() => false))) {
      await page.mouse.dblClick(slotBefore.x, slotBefore.y); // k6: dblClick, not Playwright's dblclick
      note("the image sits in a group: a single click selected the group, a double-click selected the image");
    }
    await expect(replace).toBeVisible({ timeout: 10000 });
    await replace.click();
    await expect(page.getByRole("dialog").getByText("Change Image")).toBeVisible({ timeout: 15000 });
    // Generate tab ("Discover Image", the AI provider's generate view).
    await page.getByRole("button", { name: "Discover Image" }).click();
    const box = page.getByPlaceholder("Describe your image");
    await expect(box).toBeVisible({ timeout: 10000 });
    await box.fill(IMAGE_PROMPT);
    // One variation instead of the default four: one paid image.
    const fewer = page.locator('button[aria-label="Fewer variations"]');
    for (let k = 0; k < 3 && (await fewer.isEnabled()); k++) await fewer.click();
    await expect(page.getByRole("dialog").getByText("1 Variation", { exact: true })).toBeVisible();
    const before = JSON.parse(await page.evaluate(() => JSON.stringify(Array.from(document.querySelectorAll('[role="dialog"] button[aria-label="Use this image"] img')).map((i) => i.getAttribute("src")))));
    const run = page.locator('button[aria-label^="Generate 1 image variations with "]');
    await expect(run).toBeEnabled({ timeout: 30000 });
    const started = Date.now();
    await run.click();
    const errorBox = page.locator('[role="dialog"] .bg-red-50');
    const end = Date.now() + 180000;
    for (;;) {
      const now = JSON.parse(await page.evaluate(() => JSON.stringify(Array.from(document.querySelectorAll('[role="dialog"] button[aria-label="Use this image"] img')).map((i) => ({ src: i.getAttribute("src"), ok: i.complete && i.naturalWidth > 0 })))));
      const fresh = now.find((x) => before.indexOf(x.src) === -1);
      if (fresh && fresh.ok) {
        generatedUrl = fresh.src;
        break;
      }
      if (await errorBox.first().isVisible().catch(() => false)) {
        const msg = (await errorBox.first().innerText()).trim();
        throw new Error(`image generation failed in the picker: ${msg}${/402|credit/i.test(msg) ? " (OUT OF CREDITS: environment blocker)" : ""}`);
      }
      if (Date.now() > end) throw new Error("no generated image in the picker after 3 min");
      await page.waitForTimeout(1000);
    }
    note(`image generated in ${Math.round((Date.now() - started) / 1000)}s: ${basename(generatedUrl)}`);
  }, { expect: "The 'Change Image' picker on Discover Image with the coffee-dripper prompt, 1 variation, and a real generated photo of a coffee dripper (not a gray placeholder)" });

  await step("8. Use the generated image in the slide", async () => {
    expect(Boolean(generatedUrl), "generated image from step 7").toBe(true);
    const name = basename(generatedUrl);
    await page.locator(`[role="dialog"] button[aria-label="Use this image"]:has(img[src="${generatedUrl}"])`).click();
    await expect(page.getByRole("dialog").getByText("Change Image")).toBeHidden({ timeout: 15000 });
    // The same slot on the same slide now draws the new picture.
    const end = Date.now() + 30000;
    let srcs = [];
    for (;;) {
      const info = await imageSlots(page, imageSlide);
      srcs = (info.slots || []).map((s) => basename(s.src));
      if (srcs.indexOf(name) !== -1) break;
      if (Date.now() > end) throw new Error(`slide ${imageSlide + 1} doesn't show ${name} (shows ${srcs.join(", ") || "no images"})`);
      await page.waitForTimeout(500);
    }
    if (!slotBefore.placeholder) expect(basename(slotBefore.src) !== name, "the image changed").toBe(true);
    // Saved to this deck (the exports read the saved deck).
    const saveEnd = Date.now() + 60000;
    for (;;) {
      const deck = await deckFromApi(deckId);
      if (JSON.stringify(deck.slides[imageSlide]).indexOf(name) !== -1) break;
      if (Date.now() > saveEnd) throw new Error(`slide ${imageSlide + 1} of deck ${deckId} not saved with ${name} after 60s`);
      await page.waitForTimeout(2000);
    }
    note(`slide ${imageSlide + 1} now shows and has saved ${name}`);
    await page.keyboard.press("Escape"); // deselect so the screenshot shows the slide, not the toolbar
  }, { expect: "The slide shows the new coffee-dripper photo in the image's box (not the old picture), fitted to it" });

  await step("9. Look at every slide once", async () => {
    expect(await slideCountInEditor(page), "slides in the editor").toBe(slideCount);
    for (let i = 0; i < slideCount; i++) {
      await goToSlide(page, i);
      await snap(`9 slide ${i + 1} of ${slideCount}`);
    }
    await goToSlide(page, imageSlide);
    const info = await imageSlots(page, imageSlide);
    expect((info.slots || []).map((s) => basename(s.src)), `slide ${imageSlide + 1} images`).toContain(basename(generatedUrl));
  }, { expect: "3 slides, each with its text, images and icons; the slide from step 8 shows the generated photo" });

  await step("10. Export the deck as PDF", async () => {
    await goToSlide(page, 0);
    exported.pdf = await exportAs(page, "pdf", "deck");
  }, { expect: "'Export complete' – 'Your PDF file has been downloaded.'" });

  await step("11. Export the deck as PPTX", async () => {
    exported.pptx = await exportAs(page, "pptx", "deck");
  }, { expect: "'Export complete' – 'Your PPTX file has been downloaded.'" });

  await step("12. Check both exported files against the deck", async () => {
    expect(Boolean(exported.pdf && exported.pptx), "both exports produced").toBe(true);
    note(`artifacts: artifacts/deck-end-to-end/deck.pdf (${exported.pdf.bytes} bytes), deck.pptx (${exported.pptx.bytes} bytes); ` +
      `expect ${slideCount} pages/slides, generated image ${basename(generatedUrl)} on slide ${imageSlide + 1}, deck "${deckTitle}" (${deckId})`);
  }, { screenshot: false, expect: "Checked after the run: PDF 3 pages with text and images, PPTX 3 slides with editable text and media, the generated image in both" });
});
