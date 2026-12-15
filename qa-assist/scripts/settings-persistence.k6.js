// qa-assist flow: settings-persistence spec:d5bf63b205d2
import { flow, flowOptions, step, expect, env, skip, note, api } from "../lib/qa.js";

export const options = flowOptions({ timeout: "6m" });

// Values this flow saves; settings-restart expects the same ones (same env, same defaults).
const TEXT_KEY = env.get("CUSTOM_LLM_API_KEY") || env.get("OPENROUTER_API_KEY");
const TEXT_URL = env.get("CUSTOM_LLM_URL", "https://openrouter.ai/api/v1");
const TEXT_MODEL = env.get("CUSTOM_MODEL", "deepseek/deepseek-v4.1-flash");

const MAX_OUTPUT_LABEL = "Use the selected model's maximum output limit";

// Sign-in pattern shared by every flow (see NOTES.md → "Signing in").
async function signIn(page) {
  await page.goto(env.url("/"));
  await expect(page.getByRole("heading", { name: "Sign in to continue" })).toBeVisible({ timeout: 30000 });
  await page.locator("#username").fill(env.require("AUTH_USERNAME"));
  await page.locator("#password").fill(env.require("AUTH_PASSWORD"));
  await page.locator('form button[type="submit"]').click();
  await expect(page.locator("#password")).toBeHidden({ timeout: 30000 });
  const status = await api.json("/api/v1/auth/status");
  expect(status.authenticated, "auth status after sign-in").toBe(true);
  return status;
}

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

async function openSettings(page) {
  await page.goto(env.url("/settings"));
  await expect(page).toHaveURL(/\/settings/, { timeout: 20000 });
  await expect(page.getByRole("button", { name: "Text Provider" })).toBeVisible({ timeout: 30000 });
  await expect(textProviderButton(page)).toBeVisible({ timeout: 30000 });
}

// Clicks the cmdk option whose text is exactly `label` (or starts with `prefix`).
async function clickOption(page, label, prefix) {
  const options = page.getByRole("option");
  await expect(options).toHaveCount(1, { atLeast: true, timeout: 15000 });
  const n = await options.count();
  for (let i = 0; i < n; i++) {
    const text = (await options.nth(i).innerText()).trim();
    if (text === label || (prefix && text.startsWith(prefix))) {
      await options.nth(i).click();
      return;
    }
  }
  throw new Error(`no option "${label}" in the open list`);
}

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

export default flow("Saved provider settings (text model, Pexels images, a toggle) survive a page reload", async ({ page }) => {
  if (!env.has("AUTH_USERNAME", "AUTH_PASSWORD")) skip("AUTH_USERNAME / AUTH_PASSWORD not set");
  if (!TEXT_KEY) skip("neither CUSTOM_LLM_API_KEY nor OPENROUTER_API_KEY is set");
  if (!env.has("PEXELS_API_KEY")) skip("PEXELS_API_KEY not set");

  await step("sign in and open /settings", async () => {
    await signIn(page);
    await openSettings(page);
  }, { expect: "Settings with the sidebar (Text Provider, Image Provider…) and the Text Generation Settings panel" });

  await step("text provider: Custom (OpenAI-compatible) with URL, key and model", async () => {
    await textProviderButton(page).click();
    await page.getByPlaceholder("Search provider...").fill("custom");
    await clickOption(page, "", "Custom");
    await expect(textProviderButton(page)).toContainText("Custom");
    await textKeyInput(page).fill(TEXT_KEY);
    await customUrlInput(page).fill(TEXT_URL);
    // The model box only appears after "Check models" (lists the endpoint's models, no generation).
    await page.getByRole("button", { name: "Check models" }).click();
    await expect(modelIdButton(page)).toBeVisible({ timeout: 60000 });
    await modelIdButton(page).click();
    await page.getByPlaceholder("Search or enter a model ID...").fill(TEXT_MODEL);
    await clickOption(page, TEXT_MODEL, `Use “${TEXT_MODEL}”`);
    await expect(modelIdButton(page)).toContainText(TEXT_MODEL);
    await expect(customUrlInput(page)).toHaveValue(TEXT_URL);
  }, { expect: "Custom selected; masked API key, the OpenAI-compatible URL and the Custom model ID box showing the model" });

  await step("advanced settings: tick the model's maximum output limit", async () => {
    await advancedSummary(page).click();
    await expect(maxOutputToggle(page)).toBeVisible({ timeout: 10000 });
    if (!(await maxOutputToggle(page).isChecked())) await maxOutputToggle(page).click();
    expect(await maxOutputToggle(page).isChecked(), "max-output toggle after click").toBe(true);
  }, { expect: "Advanced text-provider settings open; 'Use the selected model's maximum output limit' ticked and the token field disabled" });

  await step("image provider: Pexels with its key", async () => {
    await page.getByRole("button", { name: "Image Provider" }).click();
    const enabled = page.getByRole("switch", { name: "Enable image generation" });
    await expect(enabled).toBeVisible({ timeout: 15000 });
    if ((await enabled.getAttribute("aria-checked")) !== "true") await enabled.click();
    await imageProviderButton(page).click();
    await page.getByPlaceholder("Search provider...").fill("pexels");
    await clickOption(page, "", "Pexels");
    await expect(imageProviderButton(page)).toContainText("Pexels");
    await pexelsKeyInput(page).fill(env.require("PEXELS_API_KEY"));
  }, { expect: "Image generation on, Pexels selected, its API key filled in and masked" });

  await step("save configuration", async () => {
    await page.getByRole("button", { name: "Save Configuration" }).click();
    await expect(page.getByText("Settings saved")).toBeVisible({ timeout: 30000 });
    await expect(page.getByText("Your configuration was saved successfully.")).toBeVisible();
    expect(await page.getByText("Cannot save settings").isVisible(), "'Cannot save settings' warning").toBe(false);
    // What the server stored (admin endpoint the settings page itself reads). Only non-secret fields are compared.
    const saved = await api.json("/api/user-config");
    expect(saved.LLM, "saved LLM").toBe("custom");
    expect(saved.CUSTOM_LLM_URL, "saved CUSTOM_LLM_URL").toBe(TEXT_URL);
    expect(saved.CUSTOM_MODEL, "saved CUSTOM_MODEL").toBe(TEXT_MODEL);
    expect(saved.LLM_GENERATION_PROFILE, "saved LLM_GENERATION_PROFILE").toBe("model_max");
    expect(saved.IMAGE_PROVIDER, "saved IMAGE_PROVIDER").toBe("pexels");
    expect(Boolean(saved.CUSTOM_LLM_API_KEY), "saved text key present").toBe(true);
    expect(Boolean(saved.PEXELS_API_KEY), "saved Pexels key present").toBe(true);
    note(`saved: provider=custom url=${TEXT_URL} model=${TEXT_MODEL} maxOutputToggle=on image=pexels (both keys set)`);
  }, { expect: "A 'Settings saved' toast ('Your configuration was saved successfully.'), no warning toast" });

  await step("reload: text provider, URL and model", async () => {
    await page.reload();
    await expect(textProviderButton(page)).toBeVisible({ timeout: 30000 });
    await expect(textProviderButton(page)).toContainText("Custom");
    await expect(customUrlInput(page)).toHaveValue(TEXT_URL);
    await expect(summaryPill(page)).toContainText(`Custom (${TEXT_MODEL})`);
    await expect(summaryPill(page)).toContainText("Pexels");
    await expectMaskedKey(page, textKeyInput(page), TEXT_KEY, "text API key");
  }, { expect: "After the reload: Custom still selected, the same URL, the header pill 'Custom (<model>) · Pexels', the key masked" });

  await step("reload: max-output toggle still ticked", async () => {
    await advancedSummary(page).click();
    await expect(maxOutputToggle(page)).toBeVisible({ timeout: 10000 });
    expect(await maxOutputToggle(page).isChecked(), "max-output toggle after reload").toBe(true);
  }, { expect: "Advanced text-provider settings: 'Use the selected model's maximum output limit' still ticked" });

  await step("reload: Pexels still the image provider, key masked", async () => {
    await page.getByRole("button", { name: "Image Provider" }).click();
    await expect(imageProviderButton(page)).toBeVisible({ timeout: 15000 });
    await expect(imageProviderButton(page)).toContainText("Pexels");
    await expectMaskedKey(page, pexelsKeyInput(page), env.require("PEXELS_API_KEY"), "Pexels API key");
  }, { expect: "Image Provider: generation on, Pexels selected, its key set but masked" });

  await step("reload: Custom model ID box still there and filled in", async () => {
    await page.getByRole("button", { name: "Text Provider" }).click();
    await expect(textProviderButton(page)).toContainText("Custom", { timeout: 15000 });
    await expect(modelIdButton(page)).toBeVisible({ timeout: 15000 });
    await expect(modelIdButton(page)).toContainText(TEXT_MODEL);
  }, { expect: "The 'Custom model ID' box is shown with the saved model, without clicking 'Check models' (checked last so the other reload checks still run)" });
});
