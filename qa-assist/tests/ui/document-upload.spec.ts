/**
 * Browser path for documents: attach a .docx on /upload, press Generate, and check that the
 * page's own upload + decompose calls extract the document text. Free: the follow-up
 * POST /presentation/create (which leads to paid outline generation) is aborted, so the
 * run stops right after document processing. The old /documents-preview page no longer
 * exists; the UI goes straight from decompose to /outline or /presentation.
 */
import { putSettings, readExtracted } from "../../lib/api";
import { hasLlm } from "../../lib/env";
import { expect, snap, test } from "../../lib/ui";
import { fixture, fixturePath, norm } from "../../fixtures/docs";

test("upload a .docx in the UI and its text is extracted for generation", async ({ page }) => {
  const fx = fixture("docx");
  test.setTimeout(4 * 60_000);
  if (!hasLlm()) {
    // Without a valid provider config the app sends /upload to onboarding. setup-providers
    // skipped (no keys), so save a placeholder. No LLM is ever called: create is aborted below.
    await putSettings(page.request, {
      LLM: "custom",
      CUSTOM_LLM_URL: "http://127.0.0.1:9/v1",
      CUSTOM_LLM_API_KEY: "qa-placeholder",
      CUSTOM_MODEL: "qa-placeholder",
      DISABLE_IMAGE_GENERATION: true,
    });
  }
  let createCalls = 0;
  await page.route("**/api/v1/ppt/presentation/create", (route) => {
    createCalls += 1;
    return route.abort();
  });

  await page.goto("/upload");
  // First-visit user guide (GenerateUserGuide.tsx) covers the page; skip it whenever it shows.
  const guide = page.getByRole("dialog").filter({ hasText: /User guide/ });
  await page.addLocatorHandler(guide, () => guide.getByRole("button", { name: /skip/i }).click());
  const uploader = page.getByTestId("attachments-uploader");
  await uploader.getByTestId("file-upload-input").setInputFiles(fixturePath(fx.file));
  await expect(uploader.getByTestId("attached-file-item").filter({ hasText: fx.file })).toBeVisible();

  // Documents need an explicit language ("Auto" is refused when files are attached).
  await page.getByTestId("language-select").first().click();
  await page.getByRole("option", { name: "English", exact: true }).click();
  await page.getByTestId("prompt-input").fill("Summarize the attached document.");
  await snap(page, "upload with file attached");

  const uploaded = page.waitForResponse((r) => r.url().includes("/api/v1/ppt/files/upload") && r.request().method() === "POST");
  const decomposed = page.waitForResponse(
    (r) => r.url().includes("/api/v1/ppt/files/decompose") && r.request().method() === "POST",
    { timeout: 3 * 60_000 },
  );
  await uploader.getByRole("button", { name: "Generate presentation" }).click();

  const up = await uploaded;
  expect(up.status(), await up.text()).toBe(200);
  const dec = await decomposed;
  expect(dec.status(), await dec.text()).toBe(200);
  const [info] = (await dec.json()) as { name: string; file_path: string }[];
  expect(info.name).toBe(fx.file);

  // Same session cookie as the page, so /api/read-file sees the owner's temp file.
  const text = await readExtracted(page.request, info.file_path);
  expect(norm(text), `marker missing; got: ${text.slice(0, 300)}`).toContain(norm(fx.marker));
  expect(norm(text)).toContain(fx.fact);

  await expect.poll(() => createCalls, { message: "UI should create the presentation next" }).toBe(1);
  await expect(page).toHaveURL(/\/upload/);
  await snap(page, "after decompose");
});
