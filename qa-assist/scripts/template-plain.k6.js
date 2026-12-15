// qa-assist flow: template-plain spec:29fb458ce184
// qa-assist flow: template-plain
import { flow, flowOptions, step, expect, fixture, note, snap } from "../lib/qa.js";
import { requireTextKey, signInToSettings, setupProviders, openCustomTemplate, uploadTemplatePptx, fontChips, checkTemplatePreviews, createTemplate, findTemplate, deckWithTemplate, expectTemplateUsed, waitForDeck, snapEverySlide, deckText } from "./presenton.js";
// Step → element map (from the source, PG = nextjs/app/(presentation-generator)):
//   1 /settings: as deck-end-to-end (Custom text provider), "Save Configuration".
//   2 PG/custom-template/CustomTemplatePage.tsx: h1 "Create a New Template", hidden input
//     input[type=file][accept=".pptx"][aria-label="PowerPoint file"], button "Analyze PowerPoint" → POST
//     /api/v1/ppt/fonts/check. Toast .template-v2-model-warning-toast for non-frontier models (dismissed).
//   3 section[aria-label="Analyze fonts"] chips (disabled = font available); with every font available the
//     page moves to Preview by itself; previews img[alt="Slide N"], thumbnails button[data-slide-thumbnail-index].
//   4 "Generate Template" → h2 "Create Template", name placeholder "e.g. Modern Tech Pitch Deck", "Create" →
//     toast "Template generation started" → /templates?tab=custom; job = GET /api/v1/async-tasks?type=template.create
//     (data.name, data.template_v2_id, status pending|completed|error).
//   5 /templates?tab=custom: search placeholder "Search by title or keyword", card "Open <name> template";
//     GET /api/v1/ppt/template/all?default=false (layout_count, thumbnail).
//   6 /upload has no template picker: the template is chosen on /outline (h3 "Custom", card "Open <name> template").
//   7 editor; GET /api/v1/ppt/presentation/<id>: slides[*].layout_group == the template id.

export const options = flowOptions({ timeout: "40m" });

const PPTX = fixture("../fixtures/template-plain.pptx");
const SLIDES = 3;
const PROMPT = "Three slides on a quarterly team review";
const NAME = `QA plain template ${new Date().toISOString().slice(0, 16).replace("T", " ")}`;

export default flow("A user can turn a plain PowerPoint into a custom template and generate a deck with it", async ({ page }) => {
  requireTextKey();
  let templateId = null;

  await step("1. Sign in and open /settings, set the Custom text provider, and save", async () => {
    await signInToSettings(page);
    await setupProviders(page, "keep");
  }, { expect: "/settings: 'Settings saved', Custom (OpenAI-compatible) text provider with the model set" });

  await step("2. Open /custom-template and upload fixtures/template-plain.pptx", async () => {
    await openCustomTemplate(page);
    await uploadTemplatePptx(page, PPTX);
  }, { expect: "/custom-template on the Analyze step with template-plain.pptx accepted" });

  await step("3. Go through Upload → Analyze → Preview and check the slide previews", async () => {
    const chips = await fontChips(page);
    note(`fonts found: ${chips.map((c) => `${c.label}${c.missing ? " (missing)" : ""}`).join(", ") || "none"}`);
    const missing = chips.filter((c) => c.missing);
    if (missing.length) {
      // Arial is not in the bundled fonts, so a plain Arial deck stops here instead of moving on by itself.
      note(`WATCH: flagged as missing in a plain deck: ${missing.map((c) => c.label).join(", ")}; continuing with the preselected fallback`);
      await snap("fonts flagged missing");
      for (const c of missing) {
        const fb = page.getByRole("combobox", { name: `Fallback font for ${c.label}` });
        if (await fb.count()) note(`fallback for ${c.label}: ${(await fb.first().innerText()).trim() || "(none)"}`);
      }
      await page.getByRole("button", { name: "Continue to slide preview" }).click();
    }
    await checkTemplatePreviews(page, SLIDES);
  }, { expect: "3 previews: 'Quarterly Review', 'Key Metrics', 'Next Steps' in Arial, same layout as the PPTX, no 'Preview unavailable'" });

  await step("4. Name the template 'QA plain template <run time>' and create it", async () => {
    templateId = await createTemplate(page, NAME);
  }, { expect: "'Template generation started', then the background job completes with a template id" });

  await step("5. Open /templates and find the new template", async () => {
    await findTemplate(page, NAME, templateId);
  }, { expect: "The Custom tab lists the new template with its own preview thumbnail and a layout count" });

  await step("6. Open /upload, choose the new template, type the team-review prompt, 3 slides, English, and generate", async () => {
    const text = await deckWithTemplate(page, { name: NAME, id: templateId, prompt: PROMPT, slides: SLIDES });
    expect(text, "outline about a team review").toMatch(/review|team|quarter/i);
  }, { expect: "On /outline the 'Custom' section shows the new template; a 3-item outline about a quarterly team review" });

  await step("7. Wait for the presentation to finish in the editor", async () => {
    const r = await waitForDeck(page);
    const n = (r.deck.slides || []).length;
    note(`deck id=${r.id} title="${r.deck.title}" slides=${n} (generation ${r.secs}s)`);
    expect(n, "slides in the deck").toBe(SLIDES);
    expectTemplateUsed(r.deck, templateId);
    expect(deckText(r.deck), "slides about a team review").toMatch(/review|team|quarter/);
    await snapEverySlide(page, SLIDES);
  }, { expect: "3 slides in the template's layouts and colors, with new text about a team review" });
});
