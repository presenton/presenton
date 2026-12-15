---
id: generate-chatgpt
title: A user signed in to ChatGPT can pick a ChatGPT model and generate a deck with it
tags: [paid, generation]
requires: []
---
<!-- Paid: 1 deck, 3 slides, on the user's ChatGPT plan. Needs a one-time manual ChatGPT sign-in. -->

## Steps
1. Sign in and open /settings
2. Text provider: choose ChatGPT; it shows the account as connected. Pick a model from the ChatGPT model list.
   Click "Save Configuration"
3. Open /upload, type "Three slides on the history of the bicycle", set 3 slides, English, and continue
4. On the outline page, generate the presentation
5. Wait for the presentation to finish in the editor

## What good looks like
- Step 2: connected to ChatGPT (no "Sign in with ChatGPT" button), a model is selected, "Settings saved"
- Step 4: an outline with 3 items about the history of the bicycle
- Step 5: 3 finished slides on topic, no placeholders, no text running off a slide

## Watch for
- Sign-in-expired or "Session refresh failed" errors, or the app silently falling back to another provider
- Generation hanging with no progress, or an error toast mid-generation

## Notes for the agent
- One-time setup by the user, by hand: with the QA stack up, /settings → Text Provider → ChatGPT →
  "Sign in with ChatGPT"; the OAuth callback comes back on port 1455. Never automate that sign-in.
- Before step 2, check `GET /api/v1/ppt/codex/auth/status` (`api.json`): if its status isn't
  authenticated (`not_authenticated`, `expired`), `skip()` with "QA app not signed in to ChatGPT" and
  tell the user in the report. Don't fail.
- Login: `AUTH_USERNAME` / `AUTH_PASSWORD`, else `qa-admin` / `qa-assist-local` (see `smoke`).
- This flow leaves ChatGPT as the text provider; flows that need the Custom provider set it themselves.
