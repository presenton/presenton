import { test, expect } from "@playwright/test";
import { generateSmart, getPresentation, presentationIdOf } from "../../lib/api";
import { recordDeck } from "../../lib/artifacts";
import { hasLlm } from "../../lib/env";

const PROMPT = "Quarterly update for a small coffee roaster: sales, new blends, next steps.";

// One paid generation. Smart mode needs PRESENTATION_GENERATION_MODE smart|both;
// the server defaults to "both" when unset (utils/get_env.py), as stack-up.sh leaves it.
test("smart generation (v2) completes and produces a deck", async ({ request }) => {
  test.skip(!hasLlm(), "QA_LLM_* not set (or QA_RUN_PAID=0)");
  test.setTimeout(12 * 60_000);

  const task = await generateSmart(request, { content: PROMPT, n_slides: 4 });
  expect(task.data?.path, "smart task has no export path").toBeTruthy();
  const p = await getPresentation(request, presentationIdOf(task));
  expect(p.slides.length).toBeGreaterThanOrEqual(4);

  await recordDeck(request, "smart", p.id, {
    prompt: PROMPT,
    template: "smart",
    language: "English",
    mode: "smart",
  });
});
