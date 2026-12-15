// qa-assist flow: documents-generate-images spec:b409edb7c1db
// qa-assist flow: documents-generate-images
import { flow, flowOptions, step, fixture } from "../lib/qa.js";
import { requireTextKey, signInToSettings, setupProviders, deckFromDocuments, eachDeck, mimeOf } from "./presenton.js";
// Step → element map (from the source):
//   1 /settings: TextProvider "Select Text Provider" → Custom, "Check models", "Custom model ID"; ImageProvider
//     "Enable image generation" + "Select Image Provider" → Pexels (or image generation off without a Pexels
//     key); "Save Configuration" → "Settings saved"; GET /api/user-config.
//   2–4 /upload: [data-testid=file-upload-input] (several files at once in step 3), listed files
//     [data-testid=attached-file-item], prompt left empty, [data-testid=slides-select] 3,
//     [data-testid=language-select] exactly "English", mode group aria-label "Presentation mode" (Smart in
//     step 4), "Generate presentation" → /outline ("Open General template", "Move slide N", "Continue") or,
//     in Smart, /presentation?…type=smart; the editor drops `stream` when done; GET /api/v1/ppt/presentation/<id>.
// Markers: fixtures/README.md; compared on letters and digits, lowercase (OCR can merge spaces).
// Not automated (judged on the screenshots): each deck is really about its documents, OCR didn't garble
// names or numbers.

export const options = flowOptions({ timeout: "14m" });

const FILES = ["vantor.png", "corrigan.jpg", "quillfeather.csv", "osterveld.pptx", "kelpie-text.pdf"];
const FX = {};
for (const name of FILES) FX[name] = fixture(`../fixtures/docs/${name}`, mimeOf(name));
const one = (name) => ({ files: [FX[name]], names: [name] });

export default flow("Decks generated from images, from several files at once, and in Smart mode are about those documents", async ({ page }) => {
  requireTextKey();

  await step("1. Sign in, set Custom text and images (Pexels, or off) in /settings, and save", async () => {
    await signInToSettings(page);
    await setupProviders(page, "pexels-or-off");
  }, { expect: "/settings: 'Settings saved'; Pexels selected (or image generation off without a Pexels key)" });

  await step("2. For each of vantor.png and corrigan.jpg: attach only that file, no prompt, 3 slides, English, outline, then the deck", async () => {
    const jobs = [["vantor.png", ["Vantor Solar"]], ["corrigan.jpg", ["Corrigan Tea House"]]];
    await eachDeck(jobs, ([name, markers]) => deckFromDocuments(page, { ...one(name), markers }));
  }, { expect: "2 decks, each with 3 slides about its image's company (Vantor Solar, Corrigan Tea House)" });

  await step("3. Same with quillfeather.csv, osterveld.pptx and corrigan.jpg at once", async () => {
    const names = ["quillfeather.csv", "osterveld.pptx", "corrigan.jpg"];
    await deckFromDocuments(page, { files: names.map((n) => FX[n]), names, markers: ["Quillfeather Bakery", "Osterveld Observatory", "Corrigan Tea House"] });
  }, { expect: "1 deck with 3 slides that covers all three companies" });

  await step("4. Same with kelpie-text.pdf in Smart mode", async () => {
    await deckFromDocuments(page, { ...one("kelpie-text.pdf"), markers: ["Kelpie Robotics"], mode: "Smart" });
  }, { expect: "A Smart deck with 3 slides about Kelpie Robotics" });
});
