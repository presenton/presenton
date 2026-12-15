import { test, expect } from "@playwright/test";
import { download, exportPresentation, getPresentation } from "../../lib/api";
import { inspectPdf, inspectPptx } from "../../lib/files";
import { loadState, type BaseDeck } from "../../lib/state";

// No LLM: re-exports the base deck from tests/deck.setup.ts.
const deck = () => loadState<BaseDeck>("base-deck");
const NO_DECK = "base deck not generated (setup-deck skipped: no paid keys)";

test("export PPTX: valid zip, one slide per slide, embedded media", async ({ request }) => {
  test.skip(!deck(), NO_DECK);
  const id = deck()!.presentationId;
  const { slides } = await getPresentation(request, id);
  const { path } = await exportPresentation(request, id, "pptx");
  expect(path).toMatch(/\.pptx$/);
  const info = await inspectPptx(await download(request, path));
  expect(info.slideCount).toBe(slides.length);
  expect(info.mediaCount).toBeGreaterThan(0);
});

test("export PDF: valid PDF, one page per slide", async ({ request }) => {
  test.skip(!deck(), NO_DECK);
  const id = deck()!.presentationId;
  const { slides } = await getPresentation(request, id);
  const { path } = await exportPresentation(request, id, "pdf");
  expect(path).toMatch(/\.pdf$/);
  const info = await inspectPdf(await download(request, path));
  expect(info.pageCount).toBe(slides.length);
});
