---
id: settings-restart
title: The provider settings saved by settings-persistence survive an app restart
tags: [free, settings]
requires: [AUTH_USERNAME, AUTH_PASSWORD, PEXELS_API_KEY]
after: [settings-persistence]
restart: before
---
<!-- Part two of the settings journey: it runs right after `settings-persistence` (skipped when that didn't
     pass), and the runner restarts the app before it (`app.restart` in qa.config.json). It saves nothing
     itself: it checks the settings `settings-persistence` saved. -->

## Steps
1. Sign in and open /settings
2. Look at the text provider, its advanced settings and the image provider

## What good looks like
- Step 2: exactly what `settings-persistence` saved before the restart: Custom text provider with the same URL
  and model and the "Custom model ID" box filled in; "Use the selected model's maximum output limit" ticked;
  Pexels as the image provider; both keys set and masked

## Watch for
- Anything that survived a reload but not a restart (a value kept only in the browser or in memory)
- The "Custom model ID" box going missing (seen before after a reload)
- A key shown in plain text

## Notes for the agent
- The restart is the runner's, not the script's: `restart: before` runs `app.restart` from `qa.config.json`
  and waits for `app.healthPath` before this flow starts. Run both parts together:
  `qa-assist run --only settings-persistence,settings-restart` (`--only` runs just the named flows). With
  `--only settings-restart` alone the app still restarts, but the flow checks whatever settings are saved
  then: say so in the report.
- The run lists the restart ("restarted app before settings-restart"); confirm it happened when judging,
  and judge both flows together.
- Expected values: `CUSTOM_LLM_URL` / `CUSTOM_MODEL` or their defaults (https://openrouter.ai/api/v1,
  `deepseek/deepseek-v4.1-flash`). Skip like `settings-persistence` when no text key is set.
