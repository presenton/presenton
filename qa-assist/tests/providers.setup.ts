import { test as setup, expect } from "@playwright/test";
import { getSettings, openAiCompatibleSettings, putSettings } from "../lib/api";
import { env, hasLlm, hasPexels } from "../lib/env";

// Providers are configured through the settings API, not container env, so this
// also exercises the real save path. Nothing here calls a paid API.
setup("configure DeepSeek (OpenAI-compatible) + Pexels", async ({ request }) => {
  setup.skip(!hasLlm() || !hasPexels(), "QA_LLM_* / QA_PEXELS_API_KEY not set (or QA_RUN_PAID=0)");
  await putSettings(request, openAiCompatibleSettings());
  const s = await getSettings(request);
  expect(s.LLM).toBe("custom");
  expect(s.CUSTOM_MODEL).toBe(env.llm.model);
  expect(s.CUSTOM_LLM_URL).toBe(env.llm.baseUrl);
  expect(s.IMAGE_PROVIDER).toBe("pexels");
  // Compare without printing the keys themselves.
  expect(s.CUSTOM_LLM_API_KEY === env.llm.apiKey, "CUSTOM_LLM_API_KEY was not saved").toBeTruthy();
  expect(s.PEXELS_API_KEY === env.pexelsKey, "PEXELS_API_KEY was not saved").toBeTruthy();
});
