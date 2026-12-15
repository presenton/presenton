---
id: deck-end-to-end
title: A user sets up an OpenAI-compatible model, turns a prompt into a deck, generates a FLUX.2 klein image into one of its slides, and exports it to PDF and PPTX
tags: [paid, generation, images, export]
requires: [AUTH_USERNAME, AUTH_PASSWORD]
timeout: 30m
---
<!-- Paid: 1 deck (3 slides) with the text model; its images and 1 more image in the editor from FLUX.2 klein.
     Replaces the old `generate-deck`, `image-generation` and `export` flows: the journey acts on the deck it
     makes, never on "the newest QA deck". -->

## Steps
1. Sign in and open /settings
2. Text provider: choose Custom (OpenAI-compatible); fill in the URL, API key and model (see notes). Image
   provider: choose OpenAI Compatible; fill in the URL, API key and image model id (FLUX.2 klein, see notes).
   Click "Save Configuration"
3. Reload /settings
4. Open /upload, type "Three slides on how to brew pour-over coffee", set 3 slides, pick English, and continue
5. On the outline page, check the outline and generate the presentation
6. Wait for the presentation to finish in the editor
7. In this deck, click an image on a slide to open the image picker, go to its generate tab, type
   "A pour-over coffee dripper on a wooden table in morning light, photo" and generate
8. Use the generated image in the slide
9. Look at every slide once (one screenshot per slide), to compare with the exports
10. Export the deck as PDF
11. Export the deck as PPTX
12. Check both exported files against the deck (see notes)

## What good looks like
- Step 2: a "Settings saved" confirmation, no error, no "Image provider unavailable" warning
- Step 3: the text provider, URL and model are still filled in, and so is the image provider with its model
  (the keys stay masked)
- Step 4: the language control shows exactly "English" (not "Auto (English)")
- Step 5: an outline with 3 items about pour-over coffee, each with a short title
- Step 6: 3 slides in the editor, all about pour-over coffee; titles are short headings, no "Your Name" /
  "[Date]" placeholders, no Markdown code fences, no text running off a slide
- Step 7: within about a minute, a real picture of a coffee dripper appears in the picker, not the gray placeholder
- Step 8: the slide shows the new image (not the one it had before), fitted to its box
- Step 9: 3 slides, each with its text, images and icons; the slide from step 8 shows the generated image
- Steps 10–11: "Export complete" for each; a PDF and a PPTX are produced and download
- Step 12: PDF: one page per slide (3), each page with the slide's text, images and icons, as in the editor,
  and the generated image on its slide's page. PPTX: one slide per slide (3), text kept as editable text (not
  a picture of the slide), images and icons kept, the generated image among its media

## Watch for
- Text overflowing or overlapping on slides, empty image boxes or broken images
- Titles that swallow the subtitle or the next heading (fixed in #1063; it has broken before)
- Generation hanging with no progress, or an error toast mid-generation
- "Out of credits" (HTTP 402 from the provider) shown as a broken image or a spinner forever instead of a clear error
- The gray placeholder or a broken-image icon where the picture should be
- Very slow image generation (note how long it took)
- Blank or half-rendered pages in the PDF
- A page count that differs from the slide count
- Text missing from the PPTX, or slides exported as one flat image
- "Export failed" or an export that never finishes

## Notes for the agent
- Text model: key `CUSTOM_LLM_API_KEY`, falling back to `OPENROUTER_API_KEY`; URL `CUSTOM_LLM_URL` (default
  https://openrouter.ai/api/v1); model `CUSTOM_MODEL` (default `deepseek/deepseek-v4.1-flash`). Treat empty
  values as unset. When neither key is set, `skip()`: never fail for a missing key.
- Image provider: key `OPENAI_COMPAT_IMAGE_API_KEY`, falling back to `OPENROUTER_API_KEY`; URL
  `OPENAI_COMPAT_IMAGE_BASE_URL` (default https://openrouter.ai/api/v1); model `OPENAI_COMPAT_IMAGE_MODEL`
  (default `black-forest-labs/flux.2-klein-4b`). Treat empty values as unset; when neither key is set, `skip()`.
- "This deck" is the one this flow generated: take its presentation id from the editor URL after step 6,
  `note()` the id, title and slide count, and use only that id for steps 7–12. Never look up another deck.
- Step 7: use the first slide of this deck that has an image. If no slide has one, fail the step with
  "no image slot in the generated deck" (the model picks the layouts: judge whether that's an app finding).
  `note()` the image generation time; give the step a long timeout (2–3 min).
- Generation can take a few minutes; use long timeouts on steps 5–6.
- Downloads: the editor's Export menu calls `POST /api/export-presentation` with `{ id, format, title }` and
  gets `{ path }`; hand that path to `artifact()` (k6 has no download events).
- Step 12: k6 can't read the files. The script checks what it can (both artifacts were produced and aren't
  empty, `note()` their paths); after the run, check both artifacts yourself: PDF page count, text and images
  (`pdfinfo`, `pdftotext`, `pdfimages -list`), PPTX slide count, text and media (unzip, `ppt/slides/*.xml`,
  `ppt/media/`), and whether the generated image is in both. Put the numbers in the judgment.
- This flow leaves OpenAI Compatible (FLUX.2 klein) as the image provider; flows that need Pexels set it
  themselves.
