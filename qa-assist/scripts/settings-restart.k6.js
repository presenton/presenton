// qa-assist flow: settings-restart spec:74925f0b8b42
import { flow, flowOptions, step, expect, env, skip, note, api } from "../lib/qa.js";
// Part two of settings-persistence: the runner restarts the app before this flow (`restart: before`,
// `app.restart` in qa.config.json). Not automated: that the restart really happened; judge it from the
// run's "restarted app before settings-restart" line / app-start.log.

export const options = flowOptions({ timeout: "5m" });

// Values settings-persistence saved (same env, same defaults).
const TEXT_KEY = env.get("CUSTOM_LLM_API_KEY") || env.get("OPENROUTER_API_KEY");
const TEXT_URL = env.get("CUSTOM_LLM_URL") || "https://openrouter.ai/api/v1";
const TEXT_MODEL = env.get("CUSTOM_MODEL") || "deepseek/deepseek-v4.1-flash";

const MAX_OUTPUT_LABEL = "Use the selected model's maximum output limit";

// ---- settings page locators (SettingPage.tsx, TextProvider.tsx, ImageProvider.tsx) ----
const textProviderButton = (page) =>
  page.locator('//label[normalize-space()="Select Text Provider"]/following-sibling::button[1]');
const imageProviderButton = (page) =>
  page.locator('//label[normalize-space()="Select Image Provider"]/following-sibling::div[1]//button[@role="combobox"]');
const modelIdButton = (page) =>
  page.locator('//label[normalize-space()="Custom model ID"]/following-sibling::button[1]');
const textKeyInput = (page) => page.getByPlaceholder("Enter your Custom LLM API Key");
const customUrlInput = (page) => page.getByPlaceholder("OpenAI-compatible URL");
const pexelsKeyInput = (page) => page.getByPlaceholder("Enter your Pexels API Key");
const advancedSummary = (page) => page.locator("details > summary").filter({ hasText: "Advanced text-provider settings" });
const maxOutputToggle = (page) => page.getByLabel(MAX_OUTPUT_LABEL);
// Header pill: "<text provider> (<model>) · <image provider> · <web search>".
const summaryPill = (page) => page.locator("main h3 + p").first();

// True when `secret` is visible anywhere as plain text: page text or a non-password input.
async function secretInPlainText(page, secret) {
  return page.evaluate(
    (s) =>
      document.body.innerText.includes(s) ||
      Array.from(document.querySelectorAll("input, textarea")).some((el) => el.type !== "password" && el.value === s),
    secret,
  );
}

async function expectMaskedKey(page, input, secret, what) {
  await expect(input).toBeVisible({ timeout: 15000 });
  expect(await input.getAttribute("type"), `${what} input type`).toBe("password");
  expect((await input.inputValue()).length > 0, `${what} is set`).toBe(true);
  expect(await secretInPlainText(page, secret), `${what} shown in plain text`).toBe(false);
}

export default flow("The provider settings saved by settings-persistence survive an app restart", async ({ page }) => {
  if (!env.has("AUTH_USERNAME", "AUTH_PASSWORD")) skip("AUTH_USERNAME / AUTH_PASSWORD not set");
  if (!TEXT_KEY) skip("neither CUSTOM_LLM_API_KEY nor OPENROUTER_API_KEY is set");
  if (!env.has("PEXELS_API_KEY")) skip("PEXELS_API_KEY not set");

  await step("1. Sign in and open /settings", async () => {
    await page.goto(env.url("/"));
    // AuthGate shows a ~1 s "Loading Presenton…" splash before the form.
    await expect(page.getByRole("heading", { name: "Sign in to continue" })).toBeVisible({ timeout: 30000 });
    await page.locator("#username").fill(env.require("AUTH_USERNAME"));
    await page.locator("#password").fill(env.require("AUTH_PASSWORD"));
    await page.locator('form button[type="submit"]').click();
    await expect(page.locator("#password")).toBeHidden({ timeout: 30000 });
    expect((await api.json("/api/v1/auth/status")).authenticated, "auth status after sign-in").toBe(true);
    await page.goto(env.url("/settings"));
    await expect(page).toHaveURL(/\/settings/, { timeout: 20000 });
    await expect(page.getByRole("button", { name: "Text Provider" })).toBeVisible({ timeout: 30000 });
    await expect(textProviderButton(page)).toBeVisible({ timeout: 30000 });
  }, { expect: "/settings open on Text Provider after the restart, no provider-setup screen" });

  await step("2. Look at the text provider, its advanced settings and the image provider", async () => {
    // What the server holds after the restart (non-secret fields only).
    const saved = await api.json("/api/user-config");
    note(`after restart: provider=${saved.LLM} url=${saved.CUSTOM_LLM_URL} model=${saved.CUSTOM_MODEL} profile=${saved.LLM_GENERATION_PROFILE} image=${saved.IMAGE_PROVIDER}`);
    expect(saved.LLM, "stored LLM").toBe("custom");
    expect(saved.CUSTOM_LLM_URL, "stored CUSTOM_LLM_URL").toBe(TEXT_URL);
    expect(saved.CUSTOM_MODEL, "stored CUSTOM_MODEL").toBe(TEXT_MODEL);
    expect(saved.LLM_GENERATION_PROFILE, "stored LLM_GENERATION_PROFILE").toBe("model_max");
    expect(saved.IMAGE_PROVIDER, "stored IMAGE_PROVIDER").toBe("pexels");
    // Text provider, URL, model (header pill) and the key, masked.
    await expect(textProviderButton(page)).toContainText("Custom");
    await expect(customUrlInput(page)).toHaveValue(TEXT_URL);
    await expect(summaryPill(page)).toContainText(`Custom (${TEXT_MODEL})`);
    await expect(summaryPill(page)).toContainText("Pexels");
    await expectMaskedKey(page, textKeyInput(page), TEXT_KEY, "text API key");
    // Advanced: the toggle is still ticked.
    await advancedSummary(page).click();
    await expect(maxOutputToggle(page)).toBeVisible({ timeout: 10000 });
    expect(await maxOutputToggle(page).isChecked(), "max-output toggle after restart").toBe(true);
    // Image provider: Pexels, key masked.
    await page.getByRole("button", { name: "Image Provider" }).click();
    await expect(imageProviderButton(page)).toBeVisible({ timeout: 15000 });
    await expect(imageProviderButton(page)).toContainText("Pexels");
    await expectMaskedKey(page, pexelsKeyInput(page), env.require("PEXELS_API_KEY"), "Pexels API key");
    // Last, so every check above still runs: the Custom model ID box (missing after a reload in 0.9.13,
    // TextProvider.tsx:833) must be there and filled in without "Check models".
    await page.getByRole("button", { name: "Text Provider" }).click();
    await expect(textProviderButton(page)).toContainText("Custom", { timeout: 15000 });
    await expect(modelIdButton(page)).toBeVisible({ timeout: 15000 });
    await expect(modelIdButton(page)).toContainText(TEXT_MODEL);
  }, { expect: "Back on Text Provider: Custom, the same URL, header pill 'Custom (<model>) · Pexels', the key masked, and the Custom model ID box filled in (the toggle and Pexels were checked on the way)" });
});
