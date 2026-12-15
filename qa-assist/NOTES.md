# QA notes for this app

Durable facts the agent learned while writing scripts: stable selectors, pages that load slowly,
modals or tours to dismiss, test accounts' quirks. Not run results (those live in reports/).

## App under test

- The repo's own `production` service in `docker-compose.yml`, on http://localhost:5001 (port 1455 is the
  ChatGPT/Codex OAuth callback). `app.start` builds and starts it; `app.stop` stops it.
- It uses the user's real `./app_data` and reads its model/image settings from the repo `.env`. QA decks and
  templates land next to the user's own: flows that reuse a deck pick only QA-made ones (by prompt topic),
  and settings flows overwrite the saved provider settings.
- Login: `AUTH_USERNAME` / `AUTH_PASSWORD` from `.env.qa`: the account the app already has.
- ChatGPT sign-in is done once by the user, by hand: /settings → Text Provider → ChatGPT →
  "Sign in with ChatGPT".

## Env names

Flows use Presenton's own variable names (see `.env.qa.example`):
- text: `CUSTOM_LLM_API_KEY`, else `OPENROUTER_API_KEY`; `CUSTOM_LLM_URL` (default
  https://openrouter.ai/api/v1), `CUSTOM_MODEL` (default `deepseek/deepseek-v4.1-flash`);
- images: `OPENAI_COMPAT_IMAGE_API_KEY`, else `OPENROUTER_API_KEY`; `OPENAI_COMPAT_IMAGE_BASE_URL`
  (default OpenRouter), `OPENAI_COMPAT_IMAGE_MODEL` (default `black-forest-labs/flux.2-klein-4b`);
- stock photos: `PEXELS_API_KEY`.

`requires` can't express "A or B": flows with an either-or key leave it out of `requires`, and their script
must `skip()` (not fail) when neither key is set.

## Running

- Flows run in id order. `qa-assist run --tag free` is the no-cost run; `--tag paid` the paid one;
  `--tag expensive` the three `documents-generate-*` flows (about 11 decks).
- `load` is a load test only with `qa-assist run --load --only load`. Never combine `--load` with paid flows.
- Settings restart check: `settings-persistence`, then `app.stop`, then `settings-restart` (see its flow).
