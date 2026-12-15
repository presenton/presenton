---
id: settings-persistence
title: Saved provider settings (text model, Pexels images, a toggle) survive a page reload
tags: [free, settings]
requires: [PEXELS_API_KEY]
---
<!-- Free: saving settings calls no model. Saving checks the Pexels key with Pexels (free). -->

## Steps
1. Sign in and open /settings
2. Text provider: choose Custom (OpenAI-compatible) and fill in the URL, API key and model (see notes)
3. In the text provider's advanced settings, tick "Use the selected model's maximum output limit"
4. Image provider: choose Pexels and fill in `PEXELS_API_KEY`
5. Click "Save Configuration"
6. Reload /settings and look at the text provider, the advanced settings and the image provider again

## What good looks like
- Step 5: a "Settings saved" confirmation ("Your configuration was saved successfully."), no warning
- Step 6: Custom is still the text provider; the URL and model are the ones entered; the "Custom model ID"
  box is still there and filled in; the max-output toggle is still ticked; Pexels is still the image
  provider; both keys are still set but shown masked, never in plain text

## Watch for
- The "Custom model ID" box going missing after the reload (seen before)
- An API key shown in plain text anywhere on the page
- A value that silently resets to a default (provider, URL, model, toggle)
- "Cannot save settings" or "Image provider unavailable" warnings with valid values

## Notes for the agent
- Login: `AUTH_USERNAME` / `AUTH_PASSWORD`, else `qa-admin` / `qa-assist-local` (see `smoke`).
- Text model: key `CUSTOM_LLM_API_KEY`, falling back to `OPENROUTER_API_KEY`; URL `CUSTOM_LLM_URL` (default
  https://openrouter.ai/api/v1); model `CUSTOM_MODEL` (default `deepseek/deepseek-v4.1-flash`). Treat empty
  values as unset; when neither key is set, `skip()`.
- `note()` the URL, model and toggle state you saved: `settings-restart` checks the same values after an app
  restart (it runs right after this flow, by id order).
- Use real keys, not placeholders: Save checks the Pexels key, and later flows reuse these settings.
