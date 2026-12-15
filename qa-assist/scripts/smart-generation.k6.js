// qa-assist flow: smart-generation spec:6fe22d44b661
// qa-assist flow: smart-generation
import { flow, flowOptions, step, expect, note } from "../lib/qa.js";
import { requireTextKey, signInToSettings, setupProviders, openUpload, setMode, setPrompt, setSlides, pickEnglish, clickGenerate, waitForDeck, snapEverySlide, deckText } from "./presenton.js";
// Step → element map (from the source):
//   1 /settings: as deck-elements (Custom text; Pexels if PEXELS_API_KEY, else "Enable image generation" off).
//   2 /upload: [role=group][aria-label="Presentation mode"] button "Smart" (aria-pressed=true).
//   3 prompt, [data-testid=slides-select], [data-testid=language-select] "English", "Generate presentation":
//     loading text "Starting Smart presentation..." (messages/en.json loading.startingSmart), then
//     /presentation?id=…&stream=true&type=smart (UploadPage.tsx:314); no outline page.
//   4 the editor drops `stream` when the deck is complete (usePresentationStreaming.ts:612).
//   5 thumbnails [data-slide-thumbnail-index], #slide-<i>.
// Not automated (judged on the screenshots): layouts that fit the content, readable text, images that load
// and match, no overflow, titles not swallowing the subtitle, icons as icons.

export const options = flowOptions({ timeout: "20m" });

const SLIDES = 5;
const PROMPT = "Five slides introducing composting at home for beginners";
const TOPIC = /compost/;

export default flow("Smart mode turns a prompt into a finished, well laid-out deck", async ({ page }) => {
  requireTextKey();
  let images = "";

  await step("1. Sign in, set Custom text and images (Pexels, or off) in /settings, and save", async () => {
    await signInToSettings(page);
    images = await setupProviders(page, "pexels-or-off");
  }, { expect: "/settings: 'Settings saved'; Pexels selected (or image generation off when there's no Pexels key)" });

  await step("2. Open /upload and set Presentation Mode to Smart", async () => {
    await openUpload(page);
    await setMode(page, "Smart");
  }, { expect: "/upload with Smart pressed in the Presentation mode switch" });

  await step("3. Type the composting prompt, set 5 slides, English, and generate", async () => {
    await setPrompt(page, PROMPT);
    await setSlides(page, SLIDES);
    await pickEnglish(page);
    await clickGenerate(page, "Smart");
    expect(page.url(), "Smart opens the editor directly").toMatch(/type=smart/);
  }, { expect: "Straight to the editor (no outline page), streaming the Smart deck, no error toast" });

  await step("4. Wait for the deck to finish in the editor", async () => {
    const r = await waitForDeck(page, { timeout: 900000 });
    const n = (r.deck.slides || []).length;
    note(`deck id=${r.id} title="${r.deck.title}" slides=${n} mode=${r.deck.generation_mode || r.deck.type || "?"} images=${images} (generation ${r.secs}s)`);
    expect(n, "slides in the deck").toBe(SLIDES);
    expect(deckText(r.deck), "slides about composting").toMatch(TOPIC);
    const body = JSON.stringify(r.deck.slides);
    for (const p of ["Your Name", "[Date]", "```", "undefined"]) expect(body.includes(p), `"${p}" in the slides`).toBe(false);
  }, { expect: "5 finished slides about home composting in the editor" });

  await step("5. Look at every slide", async () => {
    await snapEverySlide(page, SLIDES);
  }, { expect: "5 slides with layouts that fit the content, readable text, images that load and match the slide (if on)" });
});
