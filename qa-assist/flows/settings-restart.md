---
id: settings-restart
title: Saved provider settings survive an app restart
tags: [free, settings]
requires: [PEXELS_API_KEY]
---
<!-- Part two of settings-persistence. The agent restarts the app between the two runs. -->

## Steps
1. (Agent, before this flow) Run `settings-persistence`, then restart the app (see notes)
2. Sign in and open /settings
3. Look at the text provider, its advanced settings and the image provider

## What good looks like
- Step 3: exactly what `settings-persistence` saved: Custom text provider with the same URL and model and the
  "Custom model ID" box filled in; "Use the selected model's maximum output limit" ticked; Pexels as the image
  provider; both keys set and masked

## Watch for
- Anything that survived a reload but not a restart (a value kept only in the browser or in memory)
- The "Custom model ID" box going missing (seen before after a reload)
- A key shown in plain text

## Notes for the agent
- A browser flow can't restart the container, so the restart is yours, through `qa.config.json` only:
  `qa-assist run --only settings-persistence --keep-app`, then run the `app.stop` command from the repo
  root, then `qa-assist run --only settings-restart` (its `app.start` brings the app back on the same
  `.data/`). Judge both runs together and say in the report that the restart happened.
- In a full run (no restart in between) this flow is only a second reload check; say so in the report.
- Login: `AUTH_USERNAME` / `AUTH_PASSWORD`, else `qa-admin` / `qa-assist-local` (see `smoke`).
- Expected values: `CUSTOM_LLM_URL` / `CUSTOM_MODEL` or their defaults (https://openrouter.ai/api/v1,
  `deepseek/deepseek-v4.1-flash`). Skip like `settings-persistence` when no text key is set.
