import { test, expect } from "@playwright/test";
import { readFileSync } from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import {
  createTemplate,
  deleteTemplate,
  download,
  exportPresentation,
  generateStandard,
  getPresentation,
  presentationIdOf,
  previewTemplate,
} from "../../lib/api";
import { recordDeck } from "../../lib/artifacts";
import { hasLlm } from "../../lib/env";
import { inspectPptx } from "../../lib/files";

const FIXTURES = path.join(path.dirname(fileURLToPath(import.meta.url)), "..", "..", "fixtures");
const PPTX = path.join(FIXTURES, "template-custom-font.pptx");
// Patrick Hand (OFL), copied from servers/nextjs/public/vendor/fonts/handwritten/patrickhand/.
const FONT = { file: path.join(FIXTURES, "PatrickHand-Regular.ttf"), originalName: "Patrick Hand" };
const PROMPT = "Team quarterly review.";

const hasPatrick = (names: Iterable<string>) => [...names].some((n) => n.includes("Patrick"));

test("custom-font PPTX: preview accepts the uploaded font and keeps it (no LLM)", async ({ request }) => {
  const preview = await previewTemplate(request, PPTX, FONT);
  expect(preview.slide_image_urls).toHaveLength(3);
  // The uploaded file is registered under the original_font_names value and served from /app_data/fonts/.
  // (Without the upload the server resolves the family itself, as "Patrick Hand Regular".)
  const fontUrl = preview.fonts[FONT.originalName];
  expect(fontUrl, `preview fonts: ${JSON.stringify(preview.fonts)}`).toMatch(/^\/app_data\/fonts\/.+\.ttf$/);
  expect((await download(request, fontUrl)).equals(readFileSync(FONT.file)), "served font = uploaded file").toBe(true);
  const pptx = await inspectPptx(await download(request, preview.modified_pptx_url));
  expect(hasPatrick(pptx.fontNames), `modified PPTX fonts: ${[...pptx.fontNames]}`).toBe(true);
});

test("custom-font PPTX: create template, generate, font survives to the exported PPTX, delete", async ({ request }) => {
  test.skip(!hasLlm(), "template creation + generation need the LLM");
  test.setTimeout(25 * 60_000); // preview + template (≤ 10 min) + generation (≤ 6 min) + exports

  const preview = await previewTemplate(request, PPTX, FONT);
  const templateId = await createTemplate(request, preview, `QA font ${Date.now()}`);
  try {
    const res = await request.get(`/api/v1/ppt/template/${templateId}`);
    expect(res.status()).toBe(200);
    const { fonts } = (await res.json()) as { fonts: Record<string, string> };
    expect(hasPatrick(Object.keys(fonts)), `template fonts: ${JSON.stringify(fonts)}`).toBe(true);

    const template = `custom-${templateId}`;
    const task = await generateStandard(request, { content: PROMPT, n_slides: 3, template });
    const p = await getPresentation(request, presentationIdOf(task));
    expect(p.slides.length).toBeGreaterThanOrEqual(3);
    const pptx = await inspectPptx(await download(request, (await exportPresentation(request, p.id, "pptx")).path));
    console.log(`exported PPTX fonts: ${[...pptx.fontNames].join(", ")}`);
    expect(hasPatrick(pptx.fontNames), `exported PPTX fonts: ${[...pptx.fontNames]}`).toBe(true);

    await recordDeck(request, "custom-template-font", p.id, { prompt: PROMPT, template, language: "English", mode: "standard" });
  } finally {
    await deleteTemplate(request, templateId);
  }
  expect((await request.get(`/api/v1/ppt/template/${templateId}`)).status()).toBe(404);
});
