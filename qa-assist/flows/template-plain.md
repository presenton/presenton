---
id: template-plain
title: A user can turn a plain PowerPoint into a custom template and generate a deck with it
tags: [paid, templates]
requires: []
---
<!-- Paid: template creation uses the text model to build layouts, plus 1 deck (3 slides). -->

## Steps
1. Sign in and open /settings. Text provider: Custom (OpenAI-compatible) with the URL, key and model (see
   notes). Save
2. Open /custom-template and upload `fixtures/template-plain.pptx`
3. Go through the Upload → Analyze → Preview steps and check the slide previews
4. Name the template "QA plain template <run time>" and create it
5. Open /templates and find the new template
6. Open /upload, choose the new template, type "Three slides on a quarterly team review", set 3 slides,
   English, and generate the presentation (outline, then generate)
7. Wait for the presentation to finish in the editor

## What good looks like
- Step 3: 3 previews matching the PPTX: "Quarterly Review", "Key Metrics", "Next Steps" in Arial, same
  layout as the slides, no "Preview unavailable"
- Step 4: "Template saved" (or "Template generation started", then ready on /templates)
- Step 5: the template is listed with its own preview thumbnails
- Step 7: 3 slides that use the template's layouts and colors, with new text about a team review

## Watch for
- Missing layouts in the preview or in the template
- The deck silently falling back to a built-in template
- "Failed to create template" or a template stuck in processing on /templates

## Notes for the agent
- Text model: key `CUSTOM_LLM_API_KEY`, falling back to `OPENROUTER_API_KEY`; URL `CUSTOM_LLM_URL` (default
  https://openrouter.ai/api/v1); model `CUSTOM_MODEL` (default `deepseek/deepseek-v4.1-flash`). Treat empty
  values as unset; when neither key is set, `skip()`.
- Declare the fixture at the top level: `fixture("../fixtures/template-plain.pptx")`.
- Template creation runs in the background and can take several minutes; poll /templates with a long timeout.
- Each run adds a template; put the run time in the name so runs don't collide.
- Login: `AUTH_USERNAME` / `AUTH_PASSWORD`, else `qa-admin` / `qa-assist-local` (see `smoke`).
