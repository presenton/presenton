---
id: smart-generation
title: Smart mode turns a prompt into a finished, well laid-out deck
tags: [paid, generation]
requires: []
---
<!-- Paid: 1 deck (5 slides) in Smart mode. -->

## Steps
1. Sign in and open /settings. Text provider: Custom (OpenAI-compatible) with the URL, key and model (see
   notes). Images: Pexels with `PEXELS_API_KEY` if it is set, otherwise turn image generation off. Save
2. Open /upload, set Presentation Mode to Smart
3. Type "Five slides introducing composting at home for beginners", set 5 slides, English, and generate
4. Wait for the deck to finish in the editor (Smart mode skips the outline page)
5. Look at every slide (one screenshot per slide)

## What good looks like
- Step 3: "Starting Smart presentation..." and then the editor, no error
- Step 4: 5 finished slides about home composting
- Step 5: layouts that fit the content; readable text; images (if on) that load and match the slide

## Watch for
- Text overflowing, overlapping images or running off a slide; titles that swallow the subtitle
- Broken or empty image boxes, icons shown as text names
- Generation hanging with no progress, or an error toast mid-generation

## Notes for the agent
- Text model: key `CUSTOM_LLM_API_KEY`, falling back to `OPENROUTER_API_KEY`; URL `CUSTOM_LLM_URL` (default
  https://openrouter.ai/api/v1); model `CUSTOM_MODEL` (default `deepseek/deepseek-v4.1-flash`). Treat empty
  values as unset; when neither key is set, `skip()`.
- The mode switch is the "Presentation Mode" control (Smart / Standard) on /upload.
- Login: `AUTH_USERNAME` / `AUTH_PASSWORD`, else `qa-admin` / `qa-assist-local` (see `smoke`).
