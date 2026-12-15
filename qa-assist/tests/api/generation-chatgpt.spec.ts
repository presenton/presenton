import { test, expect } from "@playwright/test";
import { generateStandard, getPresentation, getSettings, presentationIdOf, putSettings } from "../../lib/api";
import { recordDeck } from "../../lib/artifacts";
import { env } from "../../lib/env";

const PROMPT = "Two-slide intro to compound interest.";

// Paid and opt-in: runs only when the QA container already holds a ChatGPT login.
test("standard generation with ChatGPT (Codex OAuth)", async ({ request }) => {
  test.skip(!env.runCodex || !env.runPaid, "Codex disabled via QA_RUN_CODEX/QA_RUN_PAID");
  // StatusResponse.status in servers/fastapi/api/v1/ppt/endpoints/codex_auth.py:
  // "authenticated" | "not_authenticated" | "expired".
  const res = await request.get("/api/v1/ppt/codex/auth/status");
  expect(res.status(), "codex auth status").toBe(200);
  const { status } = (await res.json()) as { status: string };
  test.skip(
    status !== "authenticated",
    `QA container has no ChatGPT login (codex status: ${status}). Open ${env.baseURL}/settings → ChatGPT and ` +
      "sign in once; it persists in qa-assist/.data.",
  );
  test.setTimeout(12 * 60_000);

  // Restore only what this spec changes, so the DeepSeek setup stays intact.
  const before = await getSettings(request);
  try {
    await putSettings(request, { LLM: "codex", ...(env.codexModel ? { CODEX_MODEL: env.codexModel } : {}) });
    const task = await generateStandard(request, { content: PROMPT, n_slides: 2, template: "general" });
    const p = await getPresentation(request, presentationIdOf(task));
    expect(p.slides.length).toBeGreaterThanOrEqual(2);

    await recordDeck(request, "chatgpt-general", p.id, {
      prompt: PROMPT,
      template: "general",
      language: "English",
      mode: "standard",
    });
  } finally {
    // undefined values drop out of the JSON body, so keys that weren't set stay untouched.
    await putSettings(request, { LLM: before.LLM, CODEX_MODEL: before.CODEX_MODEL });
  }
});
