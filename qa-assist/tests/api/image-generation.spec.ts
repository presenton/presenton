import { test, expect } from "@playwright/test";
import { download, fluxImageSettings, getSettings, putSettings } from "../../lib/api";
import { hasImageModel } from "../../lib/env";

// One paid image (FLUX.2 klein through the OpenAI-compatible images API).
test("one image via OpenAI-compatible image model (FLUX klein)", async ({ request }) => {
  test.skip(!hasImageModel(), "QA_IMAGE_* not set (or QA_RUN_PAID=0)");
  test.setTimeout(5 * 60_000);

  const before = await getSettings(request);
  try {
    await putSettings(request, { ...fluxImageSettings(), DISABLE_IMAGE_GENERATION: false });
    const res = await request.get("/api/v1/ppt/images/generate", {
      params: { prompt: "a single red apple on a white table, studio photo", width: 1024, height: 768 },
      timeout: 3 * 60_000,
    });
    // A provider error (402/429/5xx) surfaces here with the server's detail.
    expect(res.status(), (await res.text()).slice(0, 500)).toBe(200);
    const url = String(await res.json());
    // The disabled/no-provider fallback is /static/images/placeholder.jpg; a real image is saved under app_data.
    expect(url).toMatch(/\/app_data\/images\//);
    const bytes = await download(request, url);
    expect(bytes.length).toBeGreaterThan(5_000);
  } finally {
    await putSettings(request, {
      IMAGE_PROVIDER: before.IMAGE_PROVIDER ?? "pexels",
      DISABLE_IMAGE_GENERATION: before.DISABLE_IMAGE_GENERATION ?? false,
    });
  }
});
