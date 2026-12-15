import { test, expect } from "@playwright/test";
import { collectAssetUrls, getPresentation } from "../../lib/api";
import { loadState, type BaseDeck } from "../../lib/state";

// No extra cost: checks the base deck from tests/deck.setup.ts (Pexels images, icons).
test("base deck has the requested slides, resolvable images and icons", async ({ request }) => {
  const deck = loadState<BaseDeck>("base-deck");
  test.skip(!deck, "base deck not generated (setup-deck skipped: no paid keys)");
  const p = await getPresentation(request, deck!.presentationId);
  expect(p.slides.length).toBeGreaterThanOrEqual(5); // a title slide may add one

  const images = collectAssetUrls(p.slides, "__image_url__");
  const icons = collectAssetUrls(p.slides, "__icon_url__");
  expect(images.length, "no images in deck").toBeGreaterThan(0);
  expect(icons.length, "no icons in deck").toBeGreaterThan(0);
  // With Pexels configured, a placeholder means image search failed.
  expect(images.filter((u) => u.includes("placeholder")), "placeholder images in deck").toEqual([]);

  for (const url of [...images.slice(0, 5), ...icons.slice(0, 5)]) {
    const res = await request.get(url);
    expect(res.status(), url).toBe(200);
    expect((await res.body()).length, `empty asset: ${url}`).toBeGreaterThan(0);
  }
});
