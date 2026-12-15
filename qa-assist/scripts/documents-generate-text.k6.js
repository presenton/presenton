// qa-assist flow: documents-generate-text spec:1c14f58f0201
// qa-assist flow: documents-generate-text
import { flow, flowOptions, step, fixture } from "../lib/qa.js";
import { requireTextKey, signInToSettings, setupProviders, deckFromDocuments, eachDeck, mimeOf } from "./presenton.js";
// Step → element map (from the source):
//   1 /settings: TextProvider "Select Text Provider" → Custom, "Check models", "Custom model ID"; ImageProvider
//     "Enable image generation" + "Select Image Provider" → Pexels (or image generation off without a Pexels
//     key); "Save Configuration" → "Settings saved"; GET /api/user-config.
//   2+ /upload: [data-testid=file-upload-input], listed files [data-testid=attached-file-item], prompt left
//     empty, [data-testid=slides-select] 3, [data-testid=language-select] exactly "English" (documents refuse
//     Auto), mode group aria-label "Presentation mode", "Generate presentation" → /outline ("Open General
//     template", items "Move slide N", "Continue") or, in Smart, /presentation?…type=smart → the editor drops
//     `stream` when done; GET /api/v1/ppt/presentation/<id> for slide count and text.
// Markers: fixtures/README.md; compared on letters and digits, lowercase (OCR can merge spaces).
// Not automated (judged on the screenshots): each deck is really about its document (not a generic topic),
// OCR didn't garble names or numbers.

export const options = flowOptions({ timeout: "14m" });

const JOBS = [["halvorsen.txt", ["Halvorsen Ferry Company"]], ["quillfeather.csv", ["Quillfeather Bakery"]], ["marrowfield.docx", ["Marrowfield Cooperative"]], ["tarnbrook.xlsx", ["Tarnbrook Cycles"]]];
const FX = {};
for (const [name] of JOBS) FX[name] = fixture(`../fixtures/docs/${name}`, mimeOf(name));

export default flow("Decks generated from text and office documents (txt, csv, docx, xlsx) are about that document", async ({ page }) => {
  requireTextKey();

  await step("1. Sign in, set Custom text and images (Pexels, or off) in /settings, and save", async () => {
    await signInToSettings(page);
    await setupProviders(page, "pexels-or-off");
  }, { expect: "/settings: 'Settings saved'; Pexels selected (or image generation off without a Pexels key)" });

  await step("2. For each of halvorsen.txt, quillfeather.csv, marrowfield.docx, tarnbrook.xlsx: attach only that file, no prompt, 3 slides, English, outline, then the deck", async () => {
    await eachDeck(JOBS, ([name, markers]) => deckFromDocuments(page, { files: [FX[name]], names: [name], markers }));
  }, { expect: "4 decks, each with 3 slides about its document and naming its marker (snaps: one per deck)" });
});
