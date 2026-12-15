import { test, expect } from "@playwright/test";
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

const PPTX = path.join(path.dirname(fileURLToPath(import.meta.url)), "..", "..", "fixtures", "template-plain.pptx");
const PROMPT = "Team quarterly review.";

test("plain PPTX: slide preview renders all 3 slides (no LLM)", async ({ request }) => {
  const preview = await previewTemplate(request, PPTX);
  expect(preview.slide_image_urls).toHaveLength(3);
  expect(preview.modified_pptx_url).toBeTruthy();
  expect(preview.fonts, "an Arial-only deck needs no font assets").toEqual({});
  const pptx = await inspectPptx(await download(request, preview.modified_pptx_url));
  expect(pptx.slideCount).toBe(3);
});

test("plain PPTX: create template, generate a deck with it, delete", async ({ request }) => {
  test.skip(!hasLlm(), "template creation + generation need the LLM");
  test.setTimeout(25 * 60_000); // preview + template (≤ 10 min) + generation (≤ 6 min) + exports

  const preview = await previewTemplate(request, PPTX);
  const templateId = await createTemplate(request, preview, `QA plain ${Date.now()}`);
  try {
    const all = await request.get("/api/v1/ppt/template/all", { params: { page_size: 100, default: false } });
    expect(all.status()).toBe(200);
    expect(await all.text()).toContain(templateId);

    const template = `custom-${templateId}`;
    const task = await generateStandard(request, { content: PROMPT, n_slides: 3, template });
    const p = await getPresentation(request, presentationIdOf(task));
    expect(p.slides.length).toBeGreaterThanOrEqual(3);
    const pptx = await inspectPptx(await download(request, (await exportPresentation(request, p.id, "pptx")).path));
    expect(pptx.slideCount).toBe(p.slides.length);

    await recordDeck(request, "custom-template-plain", p.id, { prompt: PROMPT, template, language: "English", mode: "standard" });
  } finally {
    await deleteTemplate(request, templateId);
  }
  const gone = await request.get(`/api/v1/ppt/template/${templateId}`);
  expect(gone.status()).toBe(404);
});
