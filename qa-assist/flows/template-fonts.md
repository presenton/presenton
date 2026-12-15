---
id: template-fonts
title: A custom template keeps a custom font (Chilanka) from upload to the exported PPTX
tags: [paid, templates]
requires: [AUTH_USERNAME, AUTH_PASSWORD]
---
<!-- Paid: template creation uses the text model to build layouts, plus 1 deck (3 slides). -->

## Steps
1. Sign in and open /settings. Text provider: Custom (OpenAI-compatible) with the URL, key and model (see
   notes). Save
2. Open /custom-template and upload `fixtures/template-custom-font.pptx`
3. When the app lists the fonts the PowerPoint uses, upload `fixtures/Chilanka-Regular.otf` for Chilanka
4. Go on to the slide previews and check them
5. Name the template "QA font template <run time>" and create it; find it on /templates
6. Open /upload, choose the new template, type "Three slides on a quarterly team review", set 3 slides,
   English, and generate the presentation
7. Wait for the presentation to finish in the editor
8. Export it as PPTX

## What good looks like
- Step 3: Chilanka is flagged as a font to supply, and the upload is accepted
- Step 4: the previews show the handwritten Chilanka font, not Arial
- Step 7: the slides show Chilanka in the template's layouts
- Step 8: the PPTX downloads and its text runs still name "Chilanka"

## Watch for
- A silent fallback to Arial (or another sans-serif) in the previews, the editor or the export
- The font upload accepted but not used
- Missing layouts, or the deck falling back to a built-in template

## Notes for the agent
- Text model: key `CUSTOM_LLM_API_KEY`, falling back to `OPENROUTER_API_KEY`; URL `CUSTOM_LLM_URL` (default
  https://openrouter.ai/api/v1); model `CUSTOM_MODEL` (default `deepseek/deepseek-v4.1-flash`). Treat empty
  values as unset; when neither key is set, `skip()`.
- Declare both fixtures at the top level: `fixture("../fixtures/template-custom-font.pptx")` and
  `fixture("../fixtures/Chilanka-Regular.otf")`.
- Export via `POST /api/export-presentation` `{ id, format: "pptx", title }` → `{ path }` → `artifact()`.
  k6 can't open the PPTX: after the run, check the artifact yourself (unzip it, grep the slide XML for
  `Chilanka`) and put the result in the judgment.
- Judge the font from the screenshots: Chilanka is an obvious handwritten face.
- Chilanka is not in the app's bundled fonts (`templates/assets/fonts.json`), so the font check flags it.
  Uploaded fonts are kept on the server and count as available afterwards: before the upload step,
  delete any earlier Chilanka upload (`GET /api/v1/ppt/fonts/uploaded`, `DELETE /api/v1/ppt/fonts/delete/<id>`).
