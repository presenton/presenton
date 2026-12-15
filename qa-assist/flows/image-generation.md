---
id: image-generation
title: With an OpenAI-compatible image model (FLUX.2 klein), a user can generate an image into a slide
tags: [paid, images]
requires: [AUTH_USERNAME, AUTH_PASSWORD]
---
<!-- Paid: 1 generated image. No text-model calls. -->

## Steps
1. Sign in and open /settings
2. Image provider: choose OpenAI Compatible; fill in the URL, API key and image model id (see notes).
   Click "Save Configuration"
3. Open the newest QA-made deck in the editor (see notes)
4. Click an image on a slide to open the image picker, go to its generate tab, type
   "A red lighthouse on a rocky coast at sunset, photo" and generate
5. Use the generated image in the slide

## What good looks like
- Step 2: "Settings saved", no "Image provider unavailable" warning
- Step 4: within about a minute, a real picture of a red lighthouse at sunset appears in the picker, not the gray placeholder
- Step 5: the slide shows the new image, fitted to its box

## Watch for
- "Out of credits" (HTTP 402 from the provider) shown as a broken image or a spinner forever instead of a clear error
- The gray placeholder or a broken-image icon where the picture should be
- Very slow generation (note how long it took)

## Notes for the agent
- Image provider: key `OPENAI_COMPAT_IMAGE_API_KEY`, falling back to `OPENROUTER_API_KEY`; URL
  `OPENAI_COMPAT_IMAGE_BASE_URL` (default https://openrouter.ai/api/v1); model `OPENAI_COMPAT_IMAGE_MODEL`
  (default `black-forest-labs/flux.2-klein-4b`). Treat empty values as unset; when neither key is set, `skip()`.
- Needs an existing deck with an image slot (e.g. from `generate-deck` or `deck-elements`, which run before
  it in id order). Find it with `GET /api/v1/ppt/presentation/all`, picking the newest one whose title is
  about a QA prompt topic (pour-over coffee, urban cycling, home composting, bicycle history): the app runs
  on the user's real `./app_data`, so never edit one of the user's own decks. If there is none, `skip()`
  with "no QA deck to edit: run generate-deck first". Don't generate a deck here.
- `note()` the generation time. Give step 4 a long timeout (2–3 min).
