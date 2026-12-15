import { test, expect } from "@playwright/test";
import { download, generateStandard, getPresentation, presentationIdOf } from "../../lib/api";
import { recordDeck } from "../../lib/artifacts";
import { inspectPdf } from "../../lib/files";
import { hasLlm } from "../../lib/env";

const PROMPT = "Three tips for writing clear meeting notes.";

// One paid generation. The provider (LLM=custom, DeepSeek via OpenRouter) is
// configured by tests/providers.setup.ts; this spec doesn't touch settings.
test("standard generation with DeepSeek via OpenAI-compatible provider, export_as=pdf", async ({ request }) => {
  test.skip(!hasLlm(), "QA_LLM_* not set (or QA_RUN_PAID=0)");
  test.setTimeout(12 * 60_000); // generation (≤ 6 min poll) + recordDeck exports

  const task = await generateStandard(request, {
    content: PROMPT,
    n_slides: 3,
    template: "standard",
    export_as: "pdf",
  });
  expect(task.data?.path, "generation task has no export path").toBeTruthy();
  const p = await getPresentation(request, presentationIdOf(task));
  expect(p.slides.length).toBeGreaterThanOrEqual(3);

  // The export made in the same call is a real PDF with one page per slide.
  const pdf = await inspectPdf(await download(request, task.data!.path!));
  expect(pdf.pageCount).toBe(p.slides.length);

  await recordDeck(request, "deepseek-standard", p.id, {
    prompt: PROMPT,
    template: "standard",
    language: "English",
    mode: "standard",
  });
});
