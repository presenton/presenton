// qa-assist flow: settings-persistence spec:508271bd42c6
import { flow, flowOptions, step, expect, env, skip, note, api } from "../lib/qa.js";
// Not automated (judged on the screenshots): nothing; every "What good looks like" / "Watch for" line
// has an assertion. The screenshots double-check that the key inputs are blacked out (masked).

export const options = flowOptions({ timeout: "6m" });

// Values this flow saves; settings-restart expects the same ones (same env, same defaults).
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
  throw new Error(`no option "${label || prefix}" in the open list`);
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

// Non-secret summary of the saved config (never includes a key value).
function savedSummary(c) {
  return `LLM=${c.LLM} url=${c.CUSTOM_LLM_URL} model=${c.CUSTOM_MODEL} profile=${c.LLM_GENERATION_PROFILE} ` +
    `image=${c.IMAGE_PROVIDER} imageGenDisabled=${Boolean(c.DISABLE_IMAGE_GENERATION)} ` +
    `imageModel=${c.OPENAI_COMPAT_IMAGE_MODEL} textKey=${c.CUSTOM_LLM_API_KEY ? "set" : "unset"} ` +
    `pexelsKey=${c.PEXELS_API_KEY ? "set" : "unset"} imageKey=${c.OPENAI_COMPAT_IMAGE_API_KEY ? "set" : "unset"}`;
}

export default flow("Saved provider settings (text model, Pexels images, a toggle) survive a page reload", async ({ page }) => {
  if (!env.has("AUTH_USERNAME", "AUTH_PASSWORD")) skip("AUTH_USERNAME / AUTH_PASSWORD not set");
  if (!TEXT_KEY) skip("neither CUSTOM_LLM_API_KEY nor OPENROUTER_API_KEY is set");
  if (!env.has("PEXELS_API_KEY")) skip("PEXELS_API_KEY not set");

  let before = null; // saved config before this flow (non-secret fields only are ever noted)
  let failure = null;
  try {
    await step("1. Sign in and open /settings", async () => {
      await page.goto(env.url("/"));
      // AuthGate shows a ~1 s "Loading Presenton…" splash before the form.
      await expect(page.getByRole("heading", { name: "Sign in to continue" })).toBeVisible({ timeout: 30000 });
      await page.locator("#username").fill(env.require("AUTH_USERNAME"));
      await page.locator("#password").fill(env.require("AUTH_PASSWORD"));
      await page.locator('form button[type="submit"]').click();
      await expect(page.locator("#password")).toBeHidden({ timeout: 30000 });
      expect((await api.json("/api/v1/auth/status")).authenticated, "auth status after sign-in").toBe(true);
      before = await api.json("/api/user-config");
      note(`before: ${savedSummary(before)}`);
      await page.goto(env.url("/settings"));
      await expect(page).toHaveURL(/\/settings/, { timeout: 20000 });
      await expect(page.getByRole("button", { name: "Text Provider" })).toBeVisible({ timeout: 30000 });
      await expect(textProviderButton(page)).toBeVisible({ timeout: 30000 });
    }, { expect: "/settings open on Text Provider: the sidebar (Text Provider, Image Provider…) and the text provider picker" });

    await step("2. Text provider: choose Custom (OpenAI-compatible) and fill in the URL, API key and model", async () => {
      await textProviderButton(page).click();
      await page.getByPlaceholder("Search provider...").fill("custom");
      await clickOption(page, "", "Custom");
      await expect(textProviderButton(page)).toContainText("Custom");
      await textKeyInput(page).fill(TEXT_KEY);
      await customUrlInput(page).fill(TEXT_URL);
      // The model box only appears after "Check models" (lists the endpoint's models: free, no generation).
      await page.getByRole("button", { name: "Check models" }).click();
      await expect(modelIdButton(page)).toBeVisible({ timeout: 60000 });
      await modelIdButton(page).click();
      await page.getByPlaceholder("Search or enter a model ID...").fill(TEXT_MODEL);
      await clickOption(page, TEXT_MODEL, `Use “${TEXT_MODEL}”`);
      await expect(modelIdButton(page)).toContainText(TEXT_MODEL);
      await expect(customUrlInput(page)).toHaveValue(TEXT_URL);
      await expectMaskedKey(page, textKeyInput(page), TEXT_KEY, "text API key");
      note(`entered: provider=Custom url=${TEXT_URL} model=${TEXT_MODEL}`);
    }, { expect: "Custom selected; the API key masked, the OpenAI-compatible URL, and the Custom model ID box showing the model" });

    await step("3. In the text provider's advanced settings, tick \"Use the selected model's maximum output limit\"", async () => {
      await advancedSummary(page).click();
      await expect(maxOutputToggle(page)).toBeVisible({ timeout: 10000 });
      if (!(await maxOutputToggle(page).isChecked())) await maxOutputToggle(page).click();
      expect(await maxOutputToggle(page).isChecked(), "max-output toggle after click").toBe(true);
      note("entered: max-output toggle on");
    }, { expect: "Advanced text-provider settings open; 'Use the selected model's maximum output limit' ticked" });

    await step("4. Image provider: choose Pexels and fill in PEXELS_API_KEY", async () => {
      await page.getByRole("button", { name: "Image Provider" }).click();
      const enabled = page.getByRole("switch", { name: "Enable image generation" });
      await expect(enabled).toBeVisible({ timeout: 15000 });
      if ((await enabled.getAttribute("aria-checked")) !== "true") await enabled.click();
      await expect(page.locator('[role="switch"][aria-checked="true"][aria-label="Enable image generation"]')).toHaveCount(1, { timeout: 10000 });
      await imageProviderButton(page).click();
      await page.getByPlaceholder("Search provider...").fill("pexels");
      await clickOption(page, "Pexels", "Pexels");
      await expect(imageProviderButton(page)).toContainText("Pexels");
      await pexelsKeyInput(page).fill(env.require("PEXELS_API_KEY"));
      await expectMaskedKey(page, pexelsKeyInput(page), env.require("PEXELS_API_KEY"), "Pexels API key");
    }, { expect: "Image generation on, Pexels selected, its API key filled in and masked" });

    await step("5. Click \"Save Configuration\"", async () => {
      await page.getByRole("button", { name: "Save Configuration" }).click();
      await expect(page.getByText("Settings saved")).toBeVisible({ timeout: 30000 });
      await expect(page.getByText("Your configuration was saved successfully.")).toBeVisible();
      expect(await page.getByText("Cannot save settings").isVisible(), "'Cannot save settings' warning").toBe(false);
      expect(await page.getByText("Image provider unavailable").isVisible(), "'Image provider unavailable' warning").toBe(false);
      // What the server stored (the endpoint the settings page reads). Only non-secret fields are compared.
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

    await step("6. Reload /settings and look at the text provider, the advanced settings and the image provider again", async () => {
      await page.reload();
      await expect(textProviderButton(page)).toBeVisible({ timeout: 30000 });
      // Text provider, URL, model (header pill) and the key, masked.
      await expect(textProviderButton(page)).toContainText("Custom");
      await expect(customUrlInput(page)).toHaveValue(TEXT_URL);
      await expect(summaryPill(page)).toContainText(`Custom (${TEXT_MODEL})`);
      await expect(summaryPill(page)).toContainText("Pexels");
      await expectMaskedKey(page, textKeyInput(page), TEXT_KEY, "text API key");
      // Advanced: the toggle is still ticked.
      await advancedSummary(page).click();
      await expect(maxOutputToggle(page)).toBeVisible({ timeout: 10000 });
      expect(await maxOutputToggle(page).isChecked(), "max-output toggle after reload").toBe(true);
      // Image provider: Pexels, key masked.
      await page.getByRole("button", { name: "Image Provider" }).click();
      await expect(imageProviderButton(page)).toBeVisible({ timeout: 15000 });
      await expect(imageProviderButton(page)).toContainText("Pexels");
      await expectMaskedKey(page, pexelsKeyInput(page), env.require("PEXELS_API_KEY"), "Pexels API key");
      // Last, so every other reload check above still runs: the Custom model ID box (missing after a
      // reload in 0.9.13, TextProvider.tsx:833) must be there and filled in without "Check models".
      await page.getByRole("button", { name: "Text Provider" }).click();
      await expect(textProviderButton(page)).toContainText("Custom", { timeout: 15000 });
      await expect(modelIdButton(page)).toBeVisible({ timeout: 15000 });
      await expect(modelIdButton(page)).toContainText(TEXT_MODEL);
    }, { expect: "After the reload, back on Text Provider: Custom, the same URL, header pill 'Custom (<model>) · Pexels', the key masked, and the Custom model ID box filled in (the toggle and Pexels were checked on the way)" });
  } catch (e) {
    failure = e;
  }

  // Later (paid) flows reuse what is saved now: confirm it is complete and the FLUX image model wasn't
  // wiped by the save. Soft when a spec step already failed, so that failure stays the flow's error.
  await step("setup: the saved provider settings are left working for the next flows", async () => {
    const c = await api.json("/api/user-config");
    note(`after: ${savedSummary(c)}`);
    expect(c.LLM, "LLM").toBe("custom");
    expect(c.CUSTOM_LLM_URL, "CUSTOM_LLM_URL").toBe(TEXT_URL);
    expect(c.CUSTOM_MODEL, "CUSTOM_MODEL").toBe(TEXT_MODEL);
    expect(Boolean(c.CUSTOM_LLM_API_KEY), "text key set").toBe(true);
    expect(c.IMAGE_PROVIDER, "IMAGE_PROVIDER").toBe("pexels");
    expect(Boolean(c.PEXELS_API_KEY), "Pexels key set").toBe(true);
    expect(Boolean(c.DISABLE_IMAGE_GENERATION), "image generation disabled").toBe(false);
    if (before && before.OPENAI_COMPAT_IMAGE_MODEL) {
      expect(c.OPENAI_COMPAT_IMAGE_MODEL, "OPENAI_COMPAT_IMAGE_MODEL kept").toBe(before.OPENAI_COMPAT_IMAGE_MODEL);
      expect(Boolean(c.OPENAI_COMPAT_IMAGE_API_KEY), "image key kept").toBe(Boolean(before.OPENAI_COMPAT_IMAGE_API_KEY));
    }
  }, { expect: "API check only (the page is unchanged): text model, Pexels and the FLUX image model are all still saved", screenshot: false, soft: Boolean(failure) });

  if (failure) throw failure;
});
