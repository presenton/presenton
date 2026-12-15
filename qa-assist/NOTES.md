# QA notes for this app

Durable facts the agent learned while writing scripts: stable selectors, pages that load slowly,
modals or tours to dismiss, test accounts' quirks. Not run results (those live in reports/).

## QA stack

- Compose project and container `presenton-qa-assist`, app on http://localhost:5057, data in
  `qa-assist/.data/` (gitignored). Another QA stack (`presenton-qa`, port 5055) may be running on this
  machine: never start, stop or reuse it.
- `app.start` runs `docker compose ... up -d` without `--build`, using the local image
  `presenton-qa:local`. If that image is missing, compose builds it from the `build:` section (about
  5.4 GB; check free disk first). Rebuild explicitly after app code changes, from the repo root:

  ```sh
  docker compose -f qa-assist/docker-compose.qa.yml --env-file qa-assist/.env.qa build app
  ```

- `app.start` / `app.stop` / `app.logs` pass `--env-file qa-assist/.env.qa`; docker compose fails if that
  file doesn't exist, so create it (it may be empty) before the first run.
- Login: `AUTH_USERNAME` / `AUTH_PASSWORD` from `.env.qa`, else `qa-admin` / `qa-assist-local`. The admin is
  seeded only on the first start of an empty `.data/`; changing the env later doesn't change it.
- Port 1455 is the ChatGPT (Codex) OAuth callback. Signing in to ChatGPT is done once by the user, by hand,
  in /settings → Text Provider → ChatGPT → "Sign in with ChatGPT".

## Env names

Flows use Presenton's own variable names (see `scripts/user-config-env.cjs`), never `QA_*`:
- text: `CUSTOM_LLM_API_KEY`, else `OPENROUTER_API_KEY`; `CUSTOM_LLM_URL` (default
  https://openrouter.ai/api/v1), `CUSTOM_MODEL` (default `deepseek/deepseek-v4.1-flash`);
- images: `OPENAI_COMPAT_IMAGE_API_KEY`, else `OPENROUTER_API_KEY`; `OPENAI_COMPAT_IMAGE_BASE_URL`
  (default OpenRouter), `OPENAI_COMPAT_IMAGE_MODEL` (default `black-forest-labs/flux.2-klein-4b`);
- stock photos: `PEXELS_API_KEY`.

`requires` can't express "A or B": flows with an either-or key have `requires: []` and their script must
`skip()` (not fail) when neither key is set.

## Running

- The runner has no tag exclusion and runs flows in id order. `qa-assist run --tag free` is the no-cost
  run; `qa-assist run --tag paid` the paid one. `documents-generate` alone makes about 13 decks.
- `load` is a load test only with `qa-assist run --load --only load`. Never combine `--load` with paid
  flows.
- Settings restart check: `settings-persistence`, then `app.stop`, then `settings-restart` (see its flow).
