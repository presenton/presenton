---
id: generate-deck
title: A user can set up an OpenAI-compatible model, go from a prompt to a finished deck, and export it as PDF and PPTX
tags: [paid, generation]
requires: []
---
<!-- Paid: one cheap generation per run (1 deck, 3 slides). -->

## Steps
1. Sign in and open /settings
2. Choose the Custom (OpenAI-compatible) text provider; fill in the URL, API key and model (see notes). Set
   images to Pexels with `PEXELS_API_KEY` if it is set, otherwise turn image generation off. Click "Save Configuration"
3. Reload /settings
4. Open /upload, type "Three slides on how to brew pour-over coffee", set 3 slides, English, and continue
5. On the outline page, check the outline and generate the presentation
6. Wait for the presentation to finish in the editor
7. Export it as PDF
8. Export it as PPTX

## What good looks like
- Step 2: a "Settings saved" confirmation, no error
- Step 3: the provider, URL and model are still filled in (the key stays masked)
- Step 5: an outline with 3 items about pour-over coffee, each with a short title
- Step 6: 3 slides in the editor, all about pour-over coffee; titles are short headings, no "Your Name" /
  "[Date]" placeholders, no Markdown code fences, no text running off a slide
- Steps 7–8: "Export complete"; a PDF and a PPTX are produced and download

## Watch for
- Text overflowing or overlapping on slides, empty image boxes or broken images
- Titles that swallow the subtitle or the next heading (fixed in #1063; it has broken before)
- Generation hanging with no progress, or an error toast mid-generation

## Notes for the agent
- Login: `AUTH_USERNAME` / `AUTH_PASSWORD`, else `qa-admin` / `qa-assist-local` (see `smoke`).
- Text model: key `CUSTOM_LLM_API_KEY`, falling back to `OPENROUTER_API_KEY`; URL `CUSTOM_LLM_URL` (default
  https://openrouter.ai/api/v1); model `CUSTOM_MODEL` (default `deepseek/deepseek-v4.1-flash`). Treat empty
  values as unset. When neither key is set, `skip()`: never fail for a missing key.
- Downloads: the editor's Export menu calls `POST /api/export-presentation` with `{ id, format, title }` and
  gets `{ path }`; hand that path to `artifact()` (k6 has no download events).
- Generation can take a few minutes; use long timeouts on steps 5–6.
