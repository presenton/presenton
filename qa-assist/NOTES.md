# QA notes for this app

Durable facts the agent learned while writing scripts: stable selectors, pages that load slowly,
modals or tours to dismiss, test accounts' quirks. Not run results (those live in reports/).

## App under test

- The repo's own `production` service in `docker-compose.yml`, on http://localhost:5001 (port 1455 is the
  ChatGPT/Codex OAuth callback). `app.start` builds and starts it; `app.stop` stops it.
- It uses the user's real `./app_data` and reads its model/image settings from the repo `.env`. QA decks and
  templates land next to the user's own: every flow acts only on the deck or template it created itself
  (never "the newest X"), and settings flows overwrite the saved provider settings.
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

## Flow set

15 flows, one whole user journey each (merged in the qa-assist 0.4 review). Run order is `qa-assist flows`
(`after`, ties by id):

1. `deck-elements` · 2. `deck-end-to-end` · 3. `documents-extract` · 4. `documents-generate-images` ·
5. `documents-generate-pdf` · 6. `documents-generate-text` · 7. `generate-chatgpt` · 8. `language` ·
9. `load` · 10. `settings-persistence` · 11. `settings-restart` (`after: [settings-persistence]`,
`restart: before`) · 12. `sign-in-and-pages` · 13. `smart-generation` · 14. `template-fonts` ·
15. `template-plain`

Merged flows and what they replace:
- `sign-in-and-pages` = old `auth` + `smoke`: wrong password → right password → every main page → sign out.
- `deck-end-to-end` = old `generate-deck` + `image-generation` + `export`: model setup → prompt → outline →
  deck → a FLUX.2 klein image into a slide of that deck → PDF and PPTX export → both files checked. It acts
  on the deck it made; the old "newest QA deck" lookup is gone.
- `settings-restart` is part two of `settings-persistence`, chained with `after` and `restart: before`.

The other flows were already self-contained (none looks for something another flow left behind).

## Running

- Flows run in the order above. `qa-assist run --tag free` is the no-cost run; `--tag paid` the paid one;
  `--tag expensive` the three `documents-generate-*` flows (about 11 decks).
- `load` is a load test only with `qa-assist run --load --only load`. Never combine `--load` with paid flows.
- Settings restart check: `qa-assist run --only settings-persistence,settings-restart`; the runner runs
  `app.restart` (`docker compose restart production`, keeps the container and `./app_data`) before
  `settings-restart`. A full run restarts the app mid-run too.
- **The restart from a git worktree:** `app.cwd` is `..`, so `docker compose restart production` runs in the
  worktree, whose compose project (named after the worktree dir) has no container: it restarts nothing and
  the check proves nothing. Before such a run from a worktree, `export COMPOSE_PROJECT_NAME=presenton` (the
  main checkout's project, `presenton-production-1`), or run it from the main checkout. Check the run's
  `app-start.log` shows the container restarting.
- **From a git worktree, always pass `--skip-start`.** `app.cwd` is `..`, so if the health check misses
  (e.g. the app is mid-restart) `qa-assist run` runs `docker compose up -d --build production` in the
  *worktree*: a second compose project (`<worktree-dir>-production-1`) that can't bind :5001, and
  `app.stop` afterwards. `--skip-start` fails fast instead (exit 3).

## Signing in (copy into every flow)

Auth is a cookie session: `POST /api/v1/auth/login` sets the httpOnly `presenton_session` cookie;
`GET /api/v1/auth/status` → `{ configured, authenticated, username, role }` is the cheap truth check
(`api.json` sends the browser's cookies). Every app route outside `/` redirects to
`/?reason=unauthorized` server-side when signed out.

```js
async function signIn(page) {
  await page.goto(env.url("/"));
  // AuthGate shows a ~1 s "Loading Presenton…" splash before the form.
  await expect(page.getByRole("heading", { name: "Sign in to continue" })).toBeVisible({ timeout: 30000 });
  await page.locator("#username").fill(env.require("AUTH_USERNAME"));
  await page.locator("#password").fill(env.require("AUTH_PASSWORD"));
  await page.locator('form button[type="submit"]').click();
  await expect(page.locator("#password")).toBeHidden({ timeout: 30000 });
  expect((await api.json("/api/v1/auth/status")).authenticated, "auth status after sign-in").toBe(true);
}
```

After sign-in the page does `location.replace("/")`; `ConfigurationInitializer` then sends a configured
admin to **/upload** (another splash first: wait for the prompt placeholder
"Describe your topic, audience, and key points, or attach supporting documents."). With **no text
provider configured**, an admin stays on the provider onboarding at `/` ("Choose how you want to create")
and every page except /settings bounces back there; flows that need the app say so explicitly
(`sign-in-and-pages` fails with "no text provider configured"). The settings flows set the provider.

## Selectors and quirks

- k6 locators have no `.or()`: poll two locators' `isVisible()` yourself (e.g. dashboard or /upload after sign-in).
- k6 has no `URL` global (`new URL(page.url())` throws "URL is not defined"): strip the origin with a regex.
- `page.evaluate()` hands objects back as Go maps with a random key order, so `JSON.stringify` and
  `expect(obj).toEqual({...})` fail at random on equal values. Return a string (e.g. `` `${lang} ${dir}` ``)
  and compare with `toBe`.
- Language picker options: `getByRole("option", { name: "English", exact: true })` (and "Deutsch",
  "العربية"), then assert the trigger with `toHaveText(label)`. The `language` flow ends with a `setup:` step
  (inside `finally`) that sets `NEXT_LOCALE=en` and reloads /settings, even when a step failed.
- Settings (`/settings`) sections are sidebar buttons by visible text: "Text Provider", "Image Provider",
  "Web Search Provider", "Preferences", "Usage Analytics", "Admin", "Sign out". No URL per section: after a
  reload the page reopens on Text Provider.
- Sign out: the sidebar "Sign out" button opens a panel whose button is `main button[title="Sign out"]`
  (`LogoutButton`, the only one with a `title`); it POSTs `/api/v1/auth/logout` and goes to `/`.
- UI language: Preferences → `button[role="combobox"][aria-labelledby="locale-heading"]` (a Radix select;
  plain `[aria-labelledby=…]` matches two elements), options by role `option`: "English", "Deutsch",
  "العربية". It only writes the `NEXT_LOCALE` cookie and refreshes; `<html lang dir>` follow. Nothing is
  saved server-side, so a language never leaks into another flow (each flow has a fresh browser context).
- Localised strings: `servers/nextjs/messages/{en,de,ar}.json` (e.g. `settings.signOut` = Sign out /
  Abmelden / تسجيل الخروج). The provider onboarding's "Choose how you want to create" is hard-coded English.
- Wrong-password sign-in: toast "Sign-in failed" / "The username or password is incorrect. Please try
  again."; passwords under 6 characters never reach the server (client-side "Password too short").
- /upload opens a 3-step "User guide" tour over the page on first visit (per browser): "Skip guide" or
  the close button dismisses it.
- /custom-template shows a "Template model warning" banner when the text model isn't vision-capable
  (DeepSeek isn't): "Got it!" dismisses it.
- /templates: the search box (placeholder "Search by title or keyword") is blacked out in screenshots
  because the masker matches inputs whose attributes contain "key" (keyword); that's the masker, not the app.
- Every page logs a 404 for `GET /tailwindcss/theme` (the runtime Tailwind `@import "tailwindcss/theme"` in `lib/tailwind-browser.ts`); reported as a minor finding, ignore it when judging.
- /admin: users table `table[aria-label="User accounts"]`.

## Settings and documents (settings-persistence, settings-restart, documents-extract)

- Settings provider pickers are cmdk popovers: text provider = the button after the label "Select Text
  Provider", image provider = `button[role="combobox"]` after "Select Image Provider"; search box placeholder
  "Search provider...", options by role `option`. Custom (OpenAI-compatible) fields: placeholders "Enter your
  Custom LLM API Key" and "OpenAI-compatible URL"; Pexels key "Enter your Pexels API Key".
- The "Custom model ID" box (`CreatableModelInput`) only renders after "Check models" (`modelsChecked`, reset
  on mount), so after a reload it's gone until you click it again (finding). Model typed in the popover
  search ("Search or enter a model ID...") is picked via the option `Use "<model>"`.
- Advanced: `details > summary` "Advanced text-provider settings", then the checkbox labelled "Use the
  selected model's maximum output limit" (saved as `LLM_GENERATION_PROFILE: "model_max"`).
- `GET /api/user-config` with the admin session returns the saved config (keys included): compare only
  non-secret fields and never `note()` a key. Header pill under "Settings" shows "Custom (<model>) · Pexels ·
  …"; the masker blacks out key inputs in screenshots.
- `soft: true` steps record a failure but don't fail the flow or the gate (lib/qa.js): `documents-extract`
  collects soft failures and fails a last "every check passed" step. Copy that pattern.
- /upload: max 8 attached files (`MAX_SUPPORTED_FILES`, toast "Maximum file limit reached"). With documents
  attached, "Auto (English)" is refused with a "Language required" toast before any upload: open
  `[data-testid="language-select"]`, type "English" in "Search language...", then ArrowDown until
  `[role="option"][data-selected="true"]` has `data-value="English"` and press Enter (a mouse click on the
  option intermittently times out). Generate button: role button "Generate presentation"; file input
  `[data-testid="file-upload-input"]`, listed files `[data-testid="attached-file-item"]`.
- **User rule: every UI document upload, in any flow, picks a language explicitly (never Auto) before
  Generate.** Pitfall: `getByRole("option").filter({ hasText: "English" })` also matches "Auto (English)"
  (the first option), so `.first()` re-selects Auto. Use `[role="option"][data-value="English"]`, and
  assert the trigger with the exact `expect(page.locator('[data-testid="language-select"]')).toHaveText("English")`,
  not `toContainText("English")` (that passes for "Auto (English)" too).
- Extraction via API with the browser session: multipart `files` parts built by hand (k6 object bodies can't
  repeat a field), `/api/v1/ppt/files/decompose`, `/api/read-file`. All small fixtures take < 3 s, OCR included.
- Restarting the app by hand (`docker compose restart production` typed in the agent's shell) is blocked for
  unattended runs by the Hermes approval policy. `settings-restart` doesn't need that: its `restart: before`
  makes `qa-assist run` run `app.restart` itself.
- **settings-restart is skipped when settings-persistence fails** (`after:`), and settings-persistence fails
  as long as the Custom model ID bug is open. To still check the restart: run the pair (it saves the
  settings), then `qa-assist run --only settings-restart --skip-start` on its own (with
  `COMPOSE_PROJECT_NAME=presenton` from a worktree); the restart runs and app-start.log /app.log show it.
- settings-persistence ends with a `setup:` API check that the saved config still works for the paid flows
  (custom text model + key, Pexels + key, image generation on, `OPENAI_COMPAT_IMAGE_MODEL` and its key
  unchanged). Saving the Pexels choice keeps the FLUX image model fields.
- Known findings these flows hit (Dec 2026): Custom model ID box missing after reload/restart (major), and
  `corrupt.pdf` → decompose HTTP 500 with a generic message, no file name (major).

## Deck editor, image picker and exports (deck-end-to-end)

- /outline asks for a template first: cards are buttons named `Open <name> template` (e.g. "Open General
  template"); the outline then streams in and "Continue" is enabled when it's done. Outline items:
  `[aria-label^="Move slide "]`. The editor URL is `/presentation?id=<id>`; it drops `stream=true` when
  generation ends. Thumbnails `[data-slide-thumbnail-index="<i>"]`, slide `#slide-<i>`.
- Slides are drawn on a Konva canvas: find picture slots through `window.Konva.stages` (see the script's
  `imageSlots`) and click them with `page.mouse` at the node's centre.
- **An image inside a group:** a single click selects the group ("Ungroup" toolbar); a double-click
  selects the image itself (`surface/nodes.tsx` onDblClick → onSelect). k6: `page.mouse.dblClick(x, y)`
  (capital C; `dblclick` doesn't exist). Then `button[aria-label="Replace image"]` opens the picker.
- Image picker (`ImagePickerModal.tsx`): title "Change Image", nav buttons "Discover Image" / "Use Your
  Image", prompt `textarea[placeholder="Describe your image"]`, `button[aria-label="Fewer variations"]`
  (default 4 → 1 for one paid image), run button `aria-label="Generate <n> image variations with <provider>"`,
  results `button[aria-label="Use this image"]`, errors in `[role=dialog] .bg-red-50`. The grid also shows
  earlier generations: compare `img` srcs before/after to find the new one.
- Export: header `button[aria-label="Export"]` → "Export as" → buttons "PDF" / "PPTX"; toast "Export
  complete" / "Your PDF file has been downloaded."; the file is `POST /api/export-presentation` → `{ path }`.
- Checking the files: `pdfinfo` / `pdftotext` / `pdfimages -list`; unzip the PPTX and read
  `ppt/slides/slideN.xml` text with a regex that allows attributes (`<a:t xml:space="preserve">`), and
  `_rels/slideN.xml.rels` for its media. The PPTX crops images to their box (Fill): compare with a centred
  crop of the original. Known (Dec 2026): tables and some card blocks are exported as one picture
  (`Presenton_Native_Image_*.png`), not editable text.
- **Building it cheaply:** `QA_REUSE_DECK=<deck id>` (qa-assist 0.5: `--env QA_REUSE_DECK=<id>`) skips
  steps 4–6 and opens that deck in a `setup:` step; steps 7–12 then cost one FLUX image. Never for the
  recorded run. Don't use `--fail-fast` here: step 3 is a soft step that fails on the known Custom model
  ID bug, and `--fail-fast` ends the flow there.

## Shared helper `scripts/presenton.js`
- Not a flow (qa-assist runs only `scripts/<id>.k6.js`); every flow added after deck-end-to-end imports it:
  sign-in + /settings providers, /upload (mode, prompt, slide count, English, attachments), /outline
  (template card, Continue), waiting for the editor's stream to end, per-slide snaps, and custom templates.
- **The frozen-run hash covers each flow script, not this helper.** After editing `presenton.js`, rebuild
  (run) every flow that imports it before the recorded run, or the run is "frozen" on untested helper code.

## Custom templates (template-plain, template-fonts)
- /custom-template steps Upload → Analyze → Preview (`nav[aria-label="Template creation progress"]`,
  `aria-current="step"`). PPTX input `input[type=file][accept=".pptx"][aria-label="PowerPoint file"]`, then
  "Analyze PowerPoint" (POST /api/v1/ppt/fonts/check). The strings are hard-coded English, not i18n.
- With a non-frontier text model (deepseek) a sticky "Template model warning" toast appears
  (`.template-v2-model-warning-toast`); the helper notes, snaps and dismisses it.
- Analyze step: one chip per font; disabled = available, enabled (orange) = missing. When every font is
  available the page moves to Preview by itself after 900 ms, so read the chips immediately.
- The font check counts a font as available when it is embedded in the PPTX or listed in the bundled
  `templates/assets/fonts.json` (95 families, Patrick Hand among them); it does not look at Google Fonts or the
  container's system fonts. template-fonts therefore uses **Chilanka** (OFL, not bundled) instead of the
  original Patrick Hand. An uploaded font is kept (`GET /api/v1/ppt/fonts/uploaded`) and counts as available
  from then on, so the flow deletes earlier Chilanka uploads (`DELETE /api/v1/ppt/fonts/delete/<id>`) first.
- "Generate Template" → modal "Create Template" (name placeholder "e.g. Modern Tech Pitch Deck", prefilled
  with the file name) → "Create" → toast "Template generation started" → /templates?tab=custom. The job is
  `GET /api/v1/async-tasks?type=template.create` (`data.name`, `data.template_v2_id`, status
  pending|completed|error); the template is listed in /template/all only once it has layouts.
  "Template saved" in the spec is unreachable code in this version.
- /upload has no template picker: custom templates are chosen on /outline (h3 "Custom", card
  "Open <name> template"). Which template a deck used: `slides[*].layout_group` from
  GET /api/v1/ppt/presentation/<id> (the response leaves out `layout`).
