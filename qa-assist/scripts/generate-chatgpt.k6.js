// qa-assist flow: generate-chatgpt spec:d2d5daa56872
// qa-assist flow: generate-chatgpt
import { flow, flowOptions, step, expect, env, skip, note, api } from "../lib/qa.js";
import { signInToSettings, clickOption, openUpload, setMode, setPrompt, setSlides, pickEnglish, clickGenerate, pickTemplateOnOutline, outlineThenContinue, waitForDeck, deckText } from "./presenton.js";
// Step → element map (from the source):
//   1 sign-in form #username/#password; /settings.
//   2 GET /api/v1/ppt/codex/auth/status → { status: "authenticated" | "not_authenticated" | "expired" }
//     (codex_auth.py:279); not authenticated → skip (the ChatGPT sign-in is manual only). Text provider picker
//     "Select Text Provider" → option "ChatGPT"; connected card text "Signed in to ChatGPT", no "Sign in with
//     ChatGPT" button (SettingCodex.tsx:381/424); model combobox aria-label "ChatGPT model"
//     (CodexModelPicker.tsx), search "Search models…", options role=option; "Save Configuration" →
//     "Settings saved"; GET /api/user-config → LLM "codex", CODEX_MODEL.
//   3 /upload as the other flows: Standard, prompt, [data-testid=slides-select], [data-testid=language-select].
//   4 /outline: "Open General template", items "Move slide N", "Continue".
//   5 the editor drops `stream` when done; GET /api/v1/ppt/presentation/<id>.
// Not automated (judged on the screenshots): no text running off a slide; no silent fallback to another
// provider beyond the saved config check.

export const options = flowOptions({ timeout: "20m" });

const SLIDES = 3;
const PROMPT = "Three slides on the history of the bicycle";
const textProviderButton = (page) =>
  page.locator('//label[normalize-space()="Select Text Provider"]/following-sibling::button[1]');

export default flow("A user signed in to ChatGPT can pick a ChatGPT model and generate a deck with it", async ({ page }) => {
  if (!env.has("AUTH_USERNAME", "AUTH_PASSWORD")) skip("AUTH_USERNAME / AUTH_PASSWORD not set");
  let model = "";

  await step("1. Sign in and open /settings", async () => {
    await signInToSettings(page);
  }, { expect: "/settings open on Text Provider" });

  await step("2. Choose ChatGPT (connected), pick a model from its list, and save", async () => {
    const status = await api.json("/api/v1/ppt/codex/auth/status").catch(() => ({ status: "unreachable" }));
    note(`ChatGPT auth status: ${status.status}`);
    if (status.status !== "authenticated") skip(`app not signed in to ChatGPT (${status.status}); the sign-in is manual: /settings → Text Provider → ChatGPT → "Sign in with ChatGPT"`);
    await textProviderButton(page).click();
    await page.getByPlaceholder("Search provider...").fill("chatgpt");
    expect(await clickOption(page, "ChatGPT", "ChatGPT"), "ChatGPT text provider option").toBe(true);
    await expect(textProviderButton(page)).toContainText("ChatGPT");
    await expect(page.getByText("Signed in to ChatGPT")).toBeVisible({ timeout: 20000 });
    expect(await page.getByRole("button", { name: "Sign in with ChatGPT" }).isVisible(), "'Sign in with ChatGPT' button").toBe(false);
    const picker = page.getByRole("combobox", { name: "ChatGPT model" });
    await expect(picker).toBeEnabled({ timeout: 60000 });
    await picker.click();
    const options = page.getByRole("option");
    await expect(options).toHaveCount(1, { atLeast: true, timeout: 15000 });
    await options.first().click();
    model = (await picker.innerText()).trim();
    note(`ChatGPT model picked: ${model}`);
    expect(model === "" || model === "Select a model", "a model is selected").toBe(false);
    await page.getByRole("button", { name: "Save Configuration" }).click();
    await expect(page.getByText("Settings saved")).toBeVisible({ timeout: 30000 });
    const saved = await api.json("/api/user-config");
    expect(saved.LLM, "saved LLM").toBe("codex");
    expect(Boolean(saved.CODEX_MODEL), "saved CODEX_MODEL").toBe(true);
    note(`saved: LLM=codex CODEX_MODEL=${saved.CODEX_MODEL}`);
  }, { expect: "ChatGPT selected, 'Signed in to ChatGPT', a model in the ChatGPT model box, 'Settings saved'" });

  await step("3. Open /upload, type the bicycle prompt, set 3 slides, English, and continue", async () => {
    await openUpload(page);
    await setMode(page, "Standard");
    await setPrompt(page, PROMPT);
    await setSlides(page, SLIDES);
    await pickEnglish(page);
    await clickGenerate(page, "Standard");
  }, { expect: "The outline page after the prompt, 3 slides and English" });

  await step("4. On the outline page, generate the presentation", async () => {
    await pickTemplateOnOutline(page, "General");
    const text = await outlineThenContinue(page, SLIDES);
    expect(text, "outline about the bicycle").toMatch(/bicycle|bike|cycl/i);
  }, { expect: "A 3-item outline about the history of the bicycle; Continue starts generation" });

  await step("5. Wait for the presentation to finish in the editor", async () => {
    const r = await waitForDeck(page);
    const n = (r.deck.slides || []).length;
    note(`deck id=${r.id} title="${r.deck.title}" slides=${n} model=${model} (generation ${r.secs}s)`);
    expect(n, "slides in the deck").toBe(SLIDES);
    expect(deckText(r.deck), "slides about the bicycle").toMatch(/bicycle|bike|cycl/);
    const body = JSON.stringify(r.deck.slides);
    for (const p of ["Your Name", "[Date]", "```"]) expect(body.includes(p), `"${p}" in the slides`).toBe(false);
    expect(await page.getByText(/Session refresh failed|sign-in expired/i).isVisible().catch(() => false), "ChatGPT session error").toBe(false);
  }, { expect: "3 finished slides about the history of the bicycle, no placeholders, no session errors" });
});
