---
id: generate-deck
title: A user can set up an OpenAI-compatible model, go from a prompt to a finished deck, and export it
tags: [generation, paid]
requires: [QA_USER, QA_PASSWORD, QA_LLM_BASE_URL, QA_LLM_API_KEY, QA_LLM_MODEL]
---
<!-- Paid: one cheap LLM generation per run (3 slides). -->

## Steps
1. Sign in and open /settings
2. Choose the Custom (OpenAI-compatible) text provider; fill in QA_LLM_BASE_URL, QA_LLM_API_KEY and QA_LLM_MODEL. Set images to Pexels with QA_PEXELS_API_KEY if it is set, otherwise turn image generation off. Save
3. Reload /settings
4. Open /upload, type "Three slides on how to brew pour-over coffee", set 3 slides, English, and continue
5. On the outline page, check the outline and generate the presentation
6. Wait for the presentation to finish in the editor
7. Export it as PDF

## What good looks like
- Step 2: a "saved" confirmation, no error
- Step 3: the provider, URL and model are still filled in (the key stays masked)
- Step 5: an outline with 3 items about pour-over coffee, each with a short title
- Step 6: 3 slides in the editor, all about pour-over coffee; titles are short headings, no "Your Name" / "[Date]" placeholders, no Markdown code fences, no text running off a slide
- Step 7: a PDF is produced and downloads

## Watch for
- Text overflowing or overlapping on slides, empty image boxes or broken images
- Titles that swallow the subtitle or the next heading (fixed in #1063; it has broken before)
- Generation hanging with no progress, or an error toast mid-generation

## Notes for the agent
- Generation can take a few minutes; use long timeouts on steps 5–6.
