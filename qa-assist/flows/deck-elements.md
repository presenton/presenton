---
id: deck-elements
title: A generated deck shows its stock photos, icons, a chart and a table correctly
tags: [paid, generation]
requires: [PEXELS_API_KEY]
---
<!-- Paid: 1 deck (6 slides). Stock photos come from Pexels (free). -->

## Steps
1. Sign in and open /settings. Text provider: Custom (OpenAI-compatible) with the URL, key and model (see
   notes). Image provider: Pexels with `PEXELS_API_KEY`. Save
2. Open /upload, type: "Six slides on the growth of urban cycling in European cities: include photos of
   cyclists, icons for health, cost and climate, a bar chart of bike-lane kilometres per city, and a table
   comparing three cities", set 6 slides, English, and continue
3. On the outline page, generate the presentation
4. Wait for the presentation to finish in the editor
5. Look at every slide (one screenshot per slide)

## What good looks like
- Step 4: 6 finished slides about urban cycling
- Step 5: every photo loads and fits its box; icons render as icons; the chart has labelled bars with numbers;
  the table has a header row and filled cells; no empty boxes

## Watch for
- Broken images, gray placeholders, or empty image boxes
- Icons shown as text names (e.g. "heart-pulse") instead of icons
- Text overlapping an image or running off the slide (slide 6 overlapped in the last retest)
- A chart or table with no data, NaN or placeholder values

## Notes for the agent
- Text model: key `CUSTOM_LLM_API_KEY`, falling back to `OPENROUTER_API_KEY`; URL `CUSTOM_LLM_URL` (default
  https://openrouter.ai/api/v1); model `CUSTOM_MODEL` (default `deepseek/deepseek-v4.1-flash`). Treat empty
  values as unset; when neither key is set, `skip()`.
- The model decides the layouts, so a missing chart or table is a finding to judge, not a script failure:
  assert only that 6 slides finished; judge the elements from the screenshots.
- Login: `AUTH_USERNAME` / `AUTH_PASSWORD`, else `qa-admin` / `qa-assist-local` (see `smoke`).
