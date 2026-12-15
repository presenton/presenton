---
id: documents-generate
title: Decks generated from each document format are about that document
tags: [paid, documents, expensive]
requires: []
---
<!-- EXPENSIVE: 11 decks per run (9 formats + mixed files + Smart). Run it on purpose, not in every run. -->

## Steps
1. Sign in and open /settings. Text provider: Custom (OpenAI-compatible) with the URL, key and model (see
   notes). Images: Pexels with `PEXELS_API_KEY` if it is set, otherwise turn image generation off. Save
2. For each of the nine good fixtures in `fixtures/docs/` (txt, csv, docx, xlsx, pptx, text PDF, scanned PDF,
   png, jpg): open /upload, attach only that file, leave the prompt empty, set 3 slides, English, generate
   the outline, then the presentation, and wait for it to finish
3. Same with three files at once: quillfeather.csv, osterveld.pptx and corrigan.jpg
4. Same with kelpie-text.pdf in Smart mode (Presentation Mode → Smart)

## What good looks like
- Every deck finishes with 3 slides
- Step 2: each deck is about its file and mentions its marker (e.g. the halvorsen.txt deck is about the
  Halvorsen Ferry Company, ideally with 4812 crossings); markers are in `fixtures/README.md`
- Step 3: the deck covers all three companies
- Step 4: the Smart deck is about Kelpie Robotics

## Watch for
- Decks that ignore the document and invent a generic topic
- OCR garbling names or numbers on the slides (scanned PDF, png, jpg)
- A format that extracts fine in `documents-extract` but fails or hangs here

## Notes for the agent
- Text model: key `CUSTOM_LLM_API_KEY`, falling back to `OPENROUTER_API_KEY`; URL `CUSTOM_LLM_URL` (default
  https://openrouter.ai/api/v1); model `CUSTOM_MODEL` (default `deepseek/deepseek-v4.1-flash`). Treat empty
  values as unset; when neither key is set, `skip()`.
- Run it on purpose (`qa-assist run --only documents-generate`). The runner can't exclude a tag, so a plain
  `qa-assist run` or `--tag paid` includes it; tell the user before such a run.
- The file input on /upload is `[data-testid="file-upload-input"]`. Declare all fixtures at the top level
  (k6 reads files only in its init stage).
- Assert in the script: each deck finishes with 3 slides, and its slide text (normalised: letters and
  digits, lowercase) contains the marker; `note()` the presentation id per file. Use `soft: true` per
  deck so one bad format doesn't hide the rest.
- 11 decks take far longer than the default 10-minute flow timeout (see the PR notes); set
  `flowOptions({ timeout })` accordingly.
- Login: `AUTH_USERNAME` / `AUTH_PASSWORD`, else `qa-admin` / `qa-assist-local` (see `smoke`).
