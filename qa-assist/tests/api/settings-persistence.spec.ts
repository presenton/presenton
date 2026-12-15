import { test, expect } from "@playwright/test";
import { execFileSync } from "node:child_process";
import { getSettings, putSettings, login } from "../../lib/api";

// Free: no LLM or image calls. Restarts the QA container (scripts/restart-app.sh
// honours QA_CONTAINER), so it touches nothing else. Only non-secret keys are
// written; nothing here logs the settings body, which can hold API keys.
test("provider settings survive a read-back and a container restart", async ({ request }) => {
  test.setTimeout(5 * 60_000);
  const marker = `qa-marker-${Date.now()}`;
  const before = await getSettings(request);

  try {
    await putSettings(request, { CUSTOM_MODEL: marker, WEB_SEARCH_MAX_RESULTS: 4 });
    const readBack = await getSettings(request);
    expect(readBack.CUSTOM_MODEL).toBe(marker);
    expect(String(readBack.WEB_SEARCH_MAX_RESULTS)).toBe("4");

    // Playwright runs with cwd qa-assist/, so the script path is relative to it.
    execFileSync("bash", ["scripts/restart-app.sh"], { stdio: "inherit" });
    await login(request); // the session cookie may not survive a restart

    const after = await getSettings(request);
    expect(after.CUSTOM_MODEL).toBe(marker);
    expect(String(after.WEB_SEARCH_MAX_RESULTS)).toBe("4");
  } finally {
    // undefined keys would be dropped from the JSON body; null clears them.
    await putSettings(request, {
      CUSTOM_MODEL: before.CUSTOM_MODEL ?? null,
      WEB_SEARCH_MAX_RESULTS: before.WEB_SEARCH_MAX_RESULTS ?? null,
    });
  }
});
