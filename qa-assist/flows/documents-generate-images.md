---
id: documents-generate-images
title: Decks generated from images, from several files at once, and in Smart mode are about those documents
tags: [paid, documents, expensive]
requires: [AUTH_USERNAME, AUTH_PASSWORD]
---
<!-- EXPENSIVE: 4 decks per run. Run it on purpose, not in every run. -->

## Steps
1. Sign in and open /settings. Text provider: Custom (OpenAI-compatible) with the URL, key and model (see
   notes). Images: Pexels with `PEXELS_API_KEY` if it is set, otherwise turn image generation off. Save
2. For each of vantor.png and corrigan.jpg in `fixtures/docs/`:
   open /upload, attach only that file, leave the prompt empty, set 3 slides, English, generate the outline,
   then the presentation, and wait for it to finish
3. Same with three files at once: quillfeather.csv, osterveld.pptx and corrigan.jpg
4. Same with kelpie-text.pdf in Smart mode (Presentation Mode → Smart)

## What good looks like
- Every deck finishes with 3 slides
- Step 2: each deck is about its image and mentions its marker (Vantor Solar, Corrigan Tea House)
- Step 3: the deck covers all three companies
- Step 4: the Smart deck is about Kelpie Robotics

## Watch for
- Decks that ignore the document and invent a generic topic
- OCR garbling names or numbers on the slides (png, jpg)
- A format that extracts fine in `documents-extract` but fails or hangs here

## Notes for the agent
- Text model: key `CUSTOM_LLM_API_KEY`, falling back to `OPENROUTER_API_KEY`; URL `CUSTOM_LLM_URL` (default
  https://openrouter.ai/api/v1); model `CUSTOM_MODEL` (default `deepseek/deepseek-v4.1-flash`). Treat empty
  values as unset; when neither key is set, `skip()`.
- Part of a set of three (`documents-generate-*`, about 11 decks together). Run them on purpose
  (`qa-assist run --tag expensive`). The runner can't exclude a tag, so a plain `qa-assist run` or
  `--tag paid` includes them; tell the user before such a run.
- The file input on /upload is `[data-testid="file-upload-input"]`. Declare all fixtures at the top level
  (k6 reads files only in its init stage).
- Assert in the script: each deck finishes with 3 slides, and its slide text (normalised: letters and
  digits, lowercase) contains the marker; `note()` the presentation id per file. Use `soft: true` per
  deck so one bad format doesn't hide the rest.
- Each deck takes a few minutes: set `flowOptions({ timeout: "14m" })` (the runner stops a flow at
  `qa.config.json` → `flowTimeout` + 2 min).
