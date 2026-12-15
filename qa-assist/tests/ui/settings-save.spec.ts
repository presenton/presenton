import { getSettings, putSettings } from "../../lib/api";
import { acceptBeforeUnload, expect, messages, snap, test } from "../../lib/ui";

const en = messages("en");
// Keys this spec changes; afterAll puts back what was there (null on a free run).
const TOUCHED = ["LLM", "CUSTOM_LLM_URL", "CUSTOM_MODEL"] as const;
// Nothing listens here: model discovery fails fast and the UI falls back to a free-text model ID.
const UNREACHABLE_URL = "http://127.0.0.1:9/v1";

let before: Record<string, unknown> = {};

test.beforeAll(async ({ request }) => {
  const s = await getSettings(request);
  before = Object.fromEntries(TOUCHED.map((k) => [k, s[k] ?? null]));
});

test.afterAll(async ({ request }) => {
  await putSettings(request, before);
});

test("Save Configuration persists the text model across reload (POST /api/user-config)", async ({ page }) => {
  acceptBeforeUnload(page);
  const marker = `qa-ui-model-${Date.now()}`;
  await page.goto("/settings");
  await expect(page.getByRole("heading", { name: en.settings.heading, exact: true })).toBeVisible({ timeout: 30_000 });

  // Text provider: Custom (OpenAI-compatible). Keep a configured URL (keyed runs); else use a dead one.
  const providerSelect = page.getByRole("main").getByRole("combobox").first();
  if (!/^Custom\b/.test((await providerSelect.textContent()) ?? "")) {
    await providerSelect.click();
    await page.getByRole("option", { name: /^Custom\b/ }).click();
  }
  const url = page.getByPlaceholder("OpenAI-compatible URL");
  if (!(await url.inputValue())) await url.fill(UNREACHABLE_URL);
  // The API key field is type="text": snap refuses to shoot unless it can mask it.
  await snap(page, "before edit", { requireMask: true });
  await page.getByRole("button", { name: "Check models" }).click();

  // CreatableModelInput (the 2nd combobox; its label isn't tied to it): open it, type any ID, pick "use <id>".
  await page.getByRole("main").getByRole("combobox").nth(1).click({ timeout: 30_000 });
  await page.getByRole("dialog").getByRole("combobox").fill(marker);
  await page.getByRole("option", { name: new RegExp(marker) }).click();

  const saved = page.waitForResponse((r) => r.url().endsWith("/api/user-config") && r.request().method() === "POST");
  await page.getByRole("button", { name: en.settings.save }).click();
  expect((await saved).ok(), "POST /api/user-config").toBeTruthy();
  await expect(page.getByText(en.settings.savedTitle)).toBeVisible();
  await snap(page, "after save", { requireMask: true });

  await page.reload();
  // The header summary reads "<provider> (<model>) · images · web search".
  await expect(page.getByText(`Custom (${marker})`)).toBeVisible({ timeout: 30_000 });
  await snap(page, "after reload, value persisted", { requireMask: true });
  const s = await getSettings(page.request);
  expect(s.LLM).toBe("custom");
  expect(s.CUSTOM_MODEL).toBe(marker);
});
