import { getPresentation } from "../../lib/api";
import { recordDeck } from "../../lib/artifacts";
import { hasLlm, hasPexels } from "../../lib/env";
import { expect, messages, snap, test } from "../../lib/ui";

const en = messages("en");
const PROMPT = "Three slides on how to brew pour-over coffee: equipment, the pour, and common mistakes.";
const N_SLIDES = 3;
const TEMPLATE = "General";

// One paid generation through the browser: upload -> outline (template, streamed
// outline) -> presentation editor (streamed slides). Gated like setup-providers.
test("prompt -> outline -> presentation renders in the editor", async ({ page }) => {
  test.skip(!hasLlm() || !hasPexels(), "QA_LLM_* / QA_PEXELS_API_KEY not set (or QA_RUN_PAID=0)");
  test.setTimeout(15 * 60_000); // outline (≤ 3 min) + slides (≤ 6 min) + PDF/PPTX export for recordDeck

  // First visit to /upload opens a 3-step user guide over the form.
  await page.addLocatorHandler(page.getByRole("button", { name: en.upload.guide.skip }), async (skip) => {
    await skip.click();
  });

  await page.goto("/upload");
  await page.getByTestId("prompt-input").fill(PROMPT);
  // Slide count: the popover takes a typed number (presets start at 5).
  await page.getByTestId("slides-select").click();
  const custom = page.getByRole("dialog").getByRole("textbox");
  await custom.fill(String(N_SLIDES));
  await custom.press("Enter");
  await expect(page.getByTestId("slides-select")).toContainText(String(N_SLIDES));

  await page.getByRole("button", { name: en.upload.attachments.generateAria }).click();
  await expect(page).toHaveURL(/\/outline\?id=/, { timeout: 60_000 });
  const presentationId = new URL(page.url()).searchParams.get("id")!;

  // Template first, then the outline streams in; Continue enables when it's done.
  await page.getByRole("button", { name: en.templates.openAria.replace("{name}", TEMPLATE) }).click();
  await snap(page, "template picked");
  const continueBtn = page.getByRole("button", { name: en.loading.outlineContinue, exact: true });
  await expect(continueBtn).toBeEnabled({ timeout: 3 * 60_000 });
  // Continue also enables after a failed stream with an empty outline, so check the items.
  await expect(page.getByText("No outlines available"), "outline stream returned nothing").toBeHidden();
  await expect.poll(() => page.getByRole("button", { name: /^Move slide \d+$/ }).count(), { message: "outline items" })
    .toBeGreaterThanOrEqual(N_SLIDES);
  await snap(page, "outline");
  await continueBtn.click();

  // Editor streams slides, then drops `stream=true` from the URL when complete.
  await expect(page).toHaveURL(new RegExp(`/presentation\\?id=${presentationId}`), { timeout: 2 * 60_000 });
  await expect(page).not.toHaveURL(/stream=true/, { timeout: 6 * 60_000 });
  await expect(page.locator("#slide-0 [data-layout]")).toBeVisible();
  // The model may add a slide (e.g. a title); the request is a floor, like deck.setup.ts.
  await expect.poll(() => page.locator("[data-slide-thumbnail-index]").count(), { timeout: 30_000 })
    .toBeGreaterThanOrEqual(N_SLIDES);
  await snap(page, "presentation");

  const p = await getPresentation(page.request, presentationId);
  expect(p.slides.length, "slides saved for the UI-generated deck").toBeGreaterThanOrEqual(N_SLIDES);

  await recordDeck(page.request, "ui-generate-flow", presentationId, {
    prompt: PROMPT,
    template: TEMPLATE.toLowerCase(),
    language: "English",
    mode: "standard",
  });
});
