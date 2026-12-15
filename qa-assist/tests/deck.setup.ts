import { test as setup, expect } from "@playwright/test";
import { generateStandard, getPresentation, presentationIdOf } from "../lib/api";
import { recordDeck } from "../lib/artifacts";
import { hasLlm, hasPexels } from "../lib/env";
import { saveState, type BaseDeck } from "../lib/state";

const PROMPT = "A short briefing on urban beekeeping: benefits, equipment, seasonal tasks, and common mistakes.";
const N_SLIDES = 5;

// One paid generation, reused by the asset and export specs (they read .state/base-deck.json).
setup("generate shared base deck (general template, Pexels images, icons)", async ({ request }) => {
  setup.skip(!hasLlm() || !hasPexels(), "paid LLM or Pexels not configured");
  setup.setTimeout(12 * 60_000); // generation (≤ 6 min poll) + PDF and PPTX export for recordDeck

  const task = await generateStandard(request, {
    content: PROMPT,
    n_slides: N_SLIDES,
    template: "general",
    export_as: "pptx",
  });
  const presentationId = presentationIdOf(task);
  const p = await getPresentation(request, presentationId);
  expect(p.slides.length, "base deck slide count").toBeGreaterThanOrEqual(N_SLIDES);

  saveState("base-deck", { presentationId, path: task.data?.path } satisfies BaseDeck);
  await recordDeck(request, "base-general", presentationId, {
    prompt: PROMPT,
    template: "general",
    language: "English",
    mode: "standard",
  });
});
