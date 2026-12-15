// qa-assist flow: settings-restart spec:0b88f3038612
import { flow, flowOptions, step, expect, env, skip, note, api } from "../lib/qa.js";

export const options = flowOptions({ timeout: "5m" });

// Values settings-persistence saved (same env, same defaults).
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

export default flow("Saved provider settings survive an app restart", async ({ page }) => {
  if (!env.has("AUTH_USERNAME", "AUTH_PASSWORD")) skip("AUTH_USERNAME / AUTH_PASSWORD not set");
  if (!TEXT_KEY) skip("neither CUSTOM_LLM_API_KEY nor OPENROUTER_API_KEY is set");
  if (!env.has("PEXELS_API_KEY")) skip("PEXELS_API_KEY not set");

  await step("sign in and open /settings", async () => {
    await signIn(page);
    await openSettings(page);
  }, { expect: "Settings with the sidebar and the Text Generation Settings panel, no provider-setup warning" });

  await step("text provider, URL and model", async () => {
    await expect(textProviderButton(page)).toContainText("Custom");
    await expect(customUrlInput(page)).toHaveValue(TEXT_URL);
    await expect(summaryPill(page)).toContainText(`Custom (${TEXT_MODEL})`);
    await expect(summaryPill(page)).toContainText("Pexels");
    await expectMaskedKey(page, textKeyInput(page), TEXT_KEY, "text API key");
    const saved = await api.json("/api/user-config");
    expect(saved.LLM, "stored LLM").toBe("custom");
    expect(saved.CUSTOM_LLM_URL, "stored CUSTOM_LLM_URL").toBe(TEXT_URL);
    expect(saved.CUSTOM_MODEL, "stored CUSTOM_MODEL").toBe(TEXT_MODEL);
    expect(saved.LLM_GENERATION_PROFILE, "stored LLM_GENERATION_PROFILE").toBe("model_max");
    expect(saved.IMAGE_PROVIDER, "stored IMAGE_PROVIDER").toBe("pexels");
    note(`after restart: provider=${saved.LLM} url=${saved.CUSTOM_LLM_URL} model=${saved.CUSTOM_MODEL} profile=${saved.LLM_GENERATION_PROFILE} image=${saved.IMAGE_PROVIDER}`);
  }, { expect: "Custom selected, the saved URL, the header pill 'Custom (<model>) · Pexels', the key set but masked" });

  await step("max-output toggle still ticked", async () => {
    await advancedSummary(page).click();
    await expect(maxOutputToggle(page)).toBeVisible({ timeout: 10000 });
    expect(await maxOutputToggle(page).isChecked(), "max-output toggle after restart").toBe(true);
  }, { expect: "Advanced text-provider settings: 'Use the selected model's maximum output limit' ticked" });

  await step("Pexels still the image provider, key masked", async () => {
    await page.getByRole("button", { name: "Image Provider" }).click();
    await expect(imageProviderButton(page)).toBeVisible({ timeout: 15000 });
    await expect(imageProviderButton(page)).toContainText("Pexels");
    await expectMaskedKey(page, pexelsKeyInput(page), env.require("PEXELS_API_KEY"), "Pexels API key");
  }, { expect: "Image Provider: generation on, Pexels selected, its key set but masked" });

  await step("Custom model ID box still there and filled in", async () => {
    await page.getByRole("button", { name: "Text Provider" }).click();
    await expect(textProviderButton(page)).toContainText("Custom", { timeout: 15000 });
    await expect(modelIdButton(page)).toBeVisible({ timeout: 15000 });
    await expect(modelIdButton(page)).toContainText(TEXT_MODEL);
  }, { expect: "The 'Custom model ID' box is shown with the saved model, without clicking 'Check models' (checked last so the other checks still run)" });
});
