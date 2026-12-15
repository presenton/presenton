/**
 * Paid: one LLM generation per document format (9 standard decks), plus one mixed
 * standard deck and one smart deck = 11 decks. Gated by QA_RUN_DOC_MATRIX (and QA_RUN_PAID + LLM keys).
 * The marker check is the only text assertion on LLM output: the document is the deck's only
 * subject, so a deck that never names the made-up company ignored the document.
 */
import { test, expect, type APIRequestContext } from "@playwright/test";
import { generateSmart, generateStandard, getPresentation, presentationIdOf, slideText, uploadDocs } from "../../lib/api";
import { recordDeck } from "../../lib/artifacts";
import { env, hasLlm } from "../../lib/env";
import { DOC_FIXTURES, fixture, norm, uploadSpec, type DocFixture } from "../../fixtures/docs";

test.skip(() => !hasLlm(), "paid LLM not configured (QA_RUN_PAID=0 or no QA_LLM_API_KEY/QA_LLM_MODEL)");
test.skip(() => !env.runDocMatrix, "paid document matrix disabled (QA_RUN_DOC_MATRIX=0)");
// Generation (≤ 6 min poll) plus the PDF and PPTX exports recordDeck makes.
test.describe.configure({ timeout: 12 * 60_000 });

const PROMPT = "Create a short presentation based only on the attached document.";

async function upload(request: APIRequestContext, fxs: DocFixture[]): Promise<string[]> {
  const up = await uploadDocs(request, fxs.map(uploadSpec));
  expect(up.status(), await up.text()).toBe(200);
  return (await up.json()) as string[];
}

for (const fx of DOC_FIXTURES) {
  test(`generate from ${fx.key} (${fx.parser}): deck is about the document`, async ({ request }) => {
    const files = await upload(request, [fx]);
    const task = await generateStandard(request, { content: PROMPT, n_slides: 3, template: "general", files });
    const p = await getPresentation(request, presentationIdOf(task));
    expect(p.slides.length).toBeGreaterThanOrEqual(3);
    expect(norm(slideText(p)), `deck never mentions ${fx.marker}`).toContain(norm(fx.marker));
    await recordDeck(request, `doc-${fx.key}`, p.id, {
      prompt: PROMPT, template: "general", language: "English", mode: "standard",
      sourceFiles: [fx.file], expectTerms: [fx.marker, fx.fact],
    });
  });
}

test("generate from three mixed files (csv + docx + scanned pdf): all three appear", async ({ request }) => {
  const fxs = ["csv", "docx", "scan"].map(fixture);
  const files = await upload(request, fxs);
  const content = "Create one presentation that covers every attached document, one section per document.";
  const task = await generateStandard(request, { content, n_slides: 5, template: "general", files });
  const p = await getPresentation(request, presentationIdOf(task));
  const text = norm(slideText(p));
  for (const f of fxs) expect(text, `missing ${f.marker}`).toContain(norm(f.marker));
  await recordDeck(request, "doc-mixed", p.id, {
    prompt: content, template: "general", language: "English", mode: "standard",
    sourceFiles: fxs.map((f) => f.file), expectTerms: fxs.map((f) => f.marker),
  });
});

test("smart generation from a docx file", async ({ request }) => {
  const fx = fixture("docx");
  const files = await upload(request, [fx]);
  // Smart mode takes no template (GeneratePresentationRequest).
  const task = await generateSmart(request, { content: PROMPT, n_slides: 3, files });
  const p = await getPresentation(request, presentationIdOf(task));
  expect(norm(slideText(p)), `deck never mentions ${fx.marker}`).toContain(norm(fx.marker));
  await recordDeck(request, "doc-smart-docx", p.id, {
    prompt: PROMPT, template: "smart", language: "English", mode: "smart",
    sourceFiles: [fx.file], expectTerms: [fx.marker, fx.fact],
  });
});
