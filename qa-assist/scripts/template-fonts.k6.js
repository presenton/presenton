// qa-assist flow: template-fonts spec:7b7e25bdf8e3
// qa-assist flow: template-fonts
import http from "k6/http";
import { flow, flowOptions, step, expect, env, fixture, note, upload, snap, api, artifact } from "../lib/qa.js";
import { requireTextKey, signInToSettings, setupProviders, openCustomTemplate, uploadTemplatePptx, fontChips, checkTemplatePreviews, createTemplate, findTemplate, deckWithTemplate, expectTemplateUsed, waitForDeck, snapEverySlide, deckText } from "./presenton.js";
// Step → element map (from the source, PG = nextjs/app/(presentation-generator)):
//   1-2 as template-plain.
//   3 section[aria-label="Analyze fonts"] chips: enabled + title "<font>: upload the original font or choose a
//     replacement" = missing; click → modal h3 "Resolve Missing Font", hidden input
//     input[type=file][accept=".ttf,.otf,.woff,.woff2,.eot"] → toast "Font added", button "Font file uploaded";
//     "Continue to slide preview". Chilanka is not in the bundled fonts (fastapi templates/assets/fonts.json),
//     but an uploaded font counts as available from then on: step 2 first deletes earlier Chilanka uploads
//     (GET /api/v1/ppt/fonts/uploaded → DELETE /api/v1/ppt/fonts/delete/<id>).
//   4 previews as template-plain.  5 as template-plain steps 4-5.  6-7 as template-plain.
//   8 POST /api/export-presentation { id, format: "pptx", title } → { path } → artifact(); checked after the run.

export const options = flowOptions({ timeout: "45m" });

async function deleteFont(id) {
  const r = http.del(env.url(`/api/v1/ppt/fonts/delete/${encodeURIComponent(id)}`), null, { headers: await api.headers() });
  return r.status;
}

const PPTX = fixture("../fixtures/template-custom-font.pptx");
const FONT = fixture("../fixtures/Chilanka-Regular.otf", "font/otf");
const SLIDES = 3;
const PROMPT = "Three slides on a quarterly team review";
const NAME = `QA font template ${new Date().toISOString().slice(0, 16).replace("T", " ")}`;

export default flow("A custom template keeps a custom font (Chilanka) from upload to the exported PPTX", async ({ page }) => {
  requireTextKey();
  let templateId = null;
  let deck = null;
  let deckId = null;

  await step("1. Sign in and open /settings, set the Custom text provider, and save", async () => {
    await signInToSettings(page);
    await setupProviders(page, "keep");
  }, { expect: "/settings: 'Settings saved', Custom (OpenAI-compatible) text provider with the model set" });

  await step("2. Open /custom-template and upload fixtures/template-custom-font.pptx", async () => {
    // An earlier run's upload would make Chilanka "available" and skip the font prompt.
    const up = await api.json("/api/v1/ppt/fonts/uploaded");
    const old = (up.fonts || []).filter((f) => /chilanka/i.test(String(f.name)));
    for (const f of old) {
      const res = await deleteFont(f.id);
      expect(res, `DELETE earlier upload ${f.name}`).toBe(200);
    }
    note(`earlier Chilanka uploads removed: ${old.length}`);
    await openCustomTemplate(page);
    await uploadTemplatePptx(page, PPTX);
  }, { expect: "/custom-template on the Analyze step with template-custom-font.pptx accepted" });

  await step("3. Upload Chilanka-Regular.otf for Chilanka when the app lists the fonts", async () => {
    const chips = await fontChips(page);
    await snap("fonts found");
    note(`fonts found: ${chips.map((c) => `${c.label}${c.missing ? " (missing)" : ""}`).join(", ") || "none"}`);
    const font = chips.find((c) => /chilanka/i.test(c.label));
    expect(Boolean(font), "Chilanka listed among the PowerPoint's fonts").toBe(true);
    expect(font.missing, "Chilanka flagged as a font to supply").toBe(true);
    await page.locator('section[aria-label="Analyze fonts"] button[title]', { hasText: font.label }).first().click();
    await expect(page.getByRole("heading", { name: "Resolve Missing Font" })).toBeVisible({ timeout: 15000 });
    await upload(page, 'input[type=file][accept=".ttf,.otf,.woff,.woff2,.eot"]', FONT);
    await expect(page.getByText("Font added").first()).toBeVisible({ timeout: 15000 });
    await expect(page.getByText("Font file uploaded").first()).toBeVisible({ timeout: 15000 });
    await snap("font uploaded");
    await page.getByRole("button", { name: "Save", exact: true }).click();
    await expect(page.getByText("Fonts ready")).toBeVisible({ timeout: 15000 });
    await page.getByRole("button", { name: "Continue to slide preview" }).click();
  }, { expect: "Chilanka flagged as missing; the .otf upload accepted ('Font added', chip turns green, 'Fonts ready')" });

  await step("4. Go on to the slide previews and check them", async () => {
    await checkTemplatePreviews(page, SLIDES);
  }, { expect: "3 previews in the handwritten Chilanka face (not Arial), no 'Preview unavailable'" });

  await step("5. Name the template 'QA font template <run time>', create it, and find it on /templates", async () => {
    templateId = await createTemplate(page, NAME);
    await findTemplate(page, NAME, templateId);
  }, { expect: "'Template generation started', the job completes, and the Custom tab lists the template with its thumbnail" });

  await step("6. Open /upload, choose the new template, type the team-review prompt, 3 slides, English, and generate", async () => {
    const text = await deckWithTemplate(page, { name: NAME, id: templateId, prompt: PROMPT, slides: SLIDES });
    expect(text, "outline about a team review").toMatch(/review|team|quarter/i);
  }, { expect: "On /outline the 'Custom' section shows the new template; a 3-item outline about a quarterly team review" });

  await step("7. Wait for the presentation to finish in the editor", async () => {
    const r = await waitForDeck(page);
    deck = r.deck;
    deckId = r.id;
    const n = (deck.slides || []).length;
    note(`deck id=${deckId} title="${deck.title}" slides=${n} (generation ${r.secs}s) fonts=${JSON.stringify(deck.fonts || null).slice(0, 300)}`);
    expect(n, "slides in the deck").toBe(SLIDES);
    expectTemplateUsed(deck, templateId);
    expect(deckText(deck), "slides about a team review").toMatch(/review|team|quarter/);
    expect(JSON.stringify(deck).toLowerCase().includes("chilanka"), "deck data names Chilanka").toBe(true);
    await snapEverySlide(page, SLIDES);
  }, { expect: "3 slides in the template's layouts, text drawn in the handwritten Chilanka face" });

  await step("8. Export it as PPTX", async () => {
    const title = String(deck.title || "deck").replace(/[^\w -]/g, "").slice(0, 60) || "deck";
    const r = await api.post("/api/export-presentation", { id: deckId, format: "pptx", title }, { timeout: "300s" });
    expect(r.status, "POST /api/export-presentation status").toBe(200);
    const path = String(r.json("path") || "");
    note(`export path: ${path}`);
    expect(path.length > 0, "export path returned").toBe(true);
    await artifact(`${title}.pptx`, path);
  }, { expect: "The PPTX downloads; its text runs name 'Chilanka' (checked on the artifact after the run)" });
});
