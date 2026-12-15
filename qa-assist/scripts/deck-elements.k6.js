// qa-assist flow: deck-elements spec:e48a9198fd40
// qa-assist flow: deck-elements
import { flow, flowOptions, step, expect, env, skip, note } from "../lib/qa.js";
import { requireTextKey, PEXELS_KEY, signInToSettings, setupProviders, openUpload, setMode, setPrompt, setSlides, pickEnglish, clickGenerate, pickTemplateOnOutline, outlineThenContinue, waitForDeck, snapEverySlide, deckText } from "./presenton.js";
// Step → element map (from the source):
//   1 /settings: TextProvider "Select Text Provider" (cmdk), "Check models", "Custom model ID"; ImageProvider
//     switch "Enable image generation", "Select Image Provider" → Pexels, "Enter your Pexels API Key";
//     "Save Configuration" → toast "Settings saved"; GET /api/user-config.
//   2 /upload: mode group aria-label "Presentation mode" (Standard), prompt placeholder (PromptInput),
//     [data-testid=slides-select] + #slides-options input, [data-testid=language-select], button
//     "Generate presentation" → /outline.
//   3 /outline: template cards "Open General template", outline items aria-label "Move slide N", "Continue".
//   4 /presentation?id=…&stream=true: the editor drops `stream` when done; GET /api/v1/ppt/presentation/<id>.
//   5 thumbnails [data-slide-thumbnail-index=i], slide #slide-<i> (Konva canvas).
// Not automated (judged on the screenshots): photos load and fit their boxes, icons render as icons (not
// names), the chart has labelled bars with numbers, the table has a header row and filled cells, no
// overlapping text. The model picks the layouts: a missing chart or table is judged, not asserted.

export const options = flowOptions({ timeout: "20m" });

const SLIDES = 6;
const PROMPT = "Six slides on the growth of urban cycling in European cities: include photos of cyclists, icons for health, cost and climate, a bar chart of bike-lane kilometres per city, and a table comparing three cities";

export default flow("A generated deck shows its stock photos, icons, a chart and a table correctly", async ({ page }) => {
  requireTextKey();
  if (!PEXELS_KEY) skip("PEXELS_API_KEY not set");
  let deck = null;
  let deckId = null;

  await step("1. Sign in, set Custom text and Pexels images in /settings, and save", async () => {
    await signInToSettings(page);
    await setupProviders(page, "pexels");
  }, { expect: "/settings: 'Settings saved', Pexels selected on Image Provider with its key masked" });

  await step("2. Open /upload, type the urban-cycling prompt, set 6 slides, English, and continue", async () => {
    await openUpload(page);
    await setMode(page, "Standard");
    await setPrompt(page, PROMPT);
    await setSlides(page, SLIDES);
    await pickEnglish(page);
    await clickGenerate(page, "Standard");
  }, { expect: "The outline page (template choice first) after the prompt, 6 slides and English were set" });

  await step("3. On the outline page, generate the presentation", async () => {
    await pickTemplateOnOutline(page, "General");
    const text = await outlineThenContinue(page, SLIDES);
    expect(text, "outline about urban cycling").toMatch(/cycl|bike|bicycle/i);
  }, { expect: "A 6-item outline about urban cycling; Continue starts generation in the editor" });

  await step("4. Wait for the presentation to finish in the editor", async () => {
    const r = await waitForDeck(page);
    deckId = r.id;
    deck = r.deck;
    const n = (deck.slides || []).length;
    note(`deck id=${deckId} title="${deck.title}" slides=${n} (generation ${r.secs}s)`);
    expect(n, "slides in the deck").toBe(SLIDES);
    expect(deckText(deck), "slides about urban cycling").toMatch(/cycl|bike|bicycle/);
    const body = JSON.stringify(deck.slides);
    for (const p of ["Your Name", "[Date]", "```", "NaN", "undefined"]) expect(body.includes(p), `"${p}" in the slides`).toBe(false);
  }, { expect: "The editor with 6 finished slides about urban cycling" });

  await step("5. Look at every slide", async () => {
    await snapEverySlide(page, SLIDES);
    const body = JSON.stringify(deck.slides);
    note(`elements in the slide data: chart=${/"chart|"type":\s*"chart|bar_chart|chartData/i.test(body)} table=${/"table|"type":\s*"table|rows"/i.test(body)} images=${(body.match(/\/app_data\/images|pexels|https?:[^"]+\.(jpe?g|png|webp)/gi) || []).length}`);
  }, { expect: "6 slides: cyclist photos loaded and fitted, icons for health/cost/climate, a bar chart with labelled bars and numbers, a table with a header row and filled cells, no empty boxes or overlap" });
});
