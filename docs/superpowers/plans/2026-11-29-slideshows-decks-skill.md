# slideshows-decks Skill Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A project skill, `.claude/skills/slideshows-decks`, that lets Claude research a subject, write an outline, make visuals, generate a template-based deck through the Slideshows API, render, grade and fix it in a loop, finish it (notes, narration, avatars, MP4, PPTX/PDF), and edit existing decks on a duplicate.

**Architecture:** A playbook (`SKILL.md` + `references/`) drives the loop. Stdlib Python does every API call (`scripts/deck.py` CLI over `scripts/decklib.py` pure helpers). Two Playwright scripts do the visual work: `render_deck.mjs` renders each stored slide `ui` with the app's own renderer and measures problems, and `shoot.mjs` captures, masks, frames and fits UI screenshots and local HTML/SVG. An independent reviewer subagent grades renders into a scorecard, and `deck.py gate` turns it into a deterministic pass/fail.

**Tech Stack:** Python 3.11 stdlib (`urllib`, `unittest`, `http.server`); Node 20+ ESM with `node:test`; Playwright and Vite from `frontend/node_modules`; the renderer `frontend/src/render/legacy/lib/template-v2-json-to-html.ts`.

**Spec:** `docs/superpowers/specs/2026-11-29-slideshows-decks-skill-design.md`

## Global Constraints

- Templates only. Never call or document `generation_mode: "smart"`, `/generate/smart*` or `/slide/edit-html`.
- Never modify `servers/nextjs`, app code (`servers/fastapi`, `frontend/src`) or any template (`templates/*`, user templates) from this work.
- API key comes only from `$PRESENTON_API_KEY`. Base URL comes from `$PRESENTON_BASE_URL`, default `http://localhost:5001`. Never print, store or commit the key.
- Existing layouts only. The skill never creates or changes layouts.
- Edit mode always runs `POST /api/v1/ppt/presentation/{id}/duplicate` first and works on the copy.
- Paid operations need an explicit `--yes`. These are generate, slide-edit, image-generate, tts, avatars and video.
- Slide limit is `MAX_NUMBER_OF_SLIDES = 50` (`servers/fastapi/constants/presentation.py`).
- The two skills stay independent. Copy code from `slideshows-templates/scripts/*`; never import across skills.
- Run folders are durable: `.claude/skills/slideshows-decks-workspace/runs/<slug>/`, gitignored.
- Hosted only. No Electron or desktop paths.
- Commit at the end of a task only if the user OK'd commits for this execution. Otherwise leave changes staged and say so.

## Facts the tasks rely on (verified in code, 2026-11-29)

- **`POST /api/v1/ppt/presentation/edit`** takes `{presentation_id, slides: [{index, content}], export_as}`.
  - It deep-merges `content` and re-hydrates `ui` (`_hydrate_template_slide_ui`).
  - It deletes and re-inserts each patched slide with a **new id**, which cascades away that slide's narration audio and avatar video.
  - It runs a full export on every call.
- **`PATCH /api/v1/ppt/presentation/update`** takes `{id, title?, theme?, slides?}`.
  - It updates slides in place, keeping their audio and videos, and deletes any slide id that's missing from the list.
  - **It sets `theme` to null unless `theme` is sent.**
- **`PATCH /presentation/slide_update`** stores `ui` verbatim. Never use it for content.
- **`POST /api/v1/ppt/slide/edit`** takes `{id, prompt}`. The backend LLM re-picks the layout and rewrites the content (paid, and may fetch images).
  - Imported decks (`source == "pptx"`) are rejected by `ensure_not_imported`.
- **Content value shapes:**
  - image `{image_url, image_prompt}`, written to element `data`
  - chart `{chart_type, title, categories, series:[{name, values}]}`
  - icons use `icon_url` / `__icon_url__`
- **`POST /api/v1/ppt/presentation/generate/async`** takes `GeneratePresentationRequest` (`servers/fastapi/models/generate_presentation_request.py`). With `slides_markdown`, the outline LLM is skipped and `n_slides = len(slides_markdown)`.
  - Poll `GET /api/v1/async-tasks/status/{id}`. Task status is `pending|processing|completed|error`; confirm the exact strings in `servers/fastapi/enums`.
- **Other endpoints:**
  - speaker notes: `POST /{id}/speaker-notes {slide_indexes?, regenerate, verbosity}` and `PUT /{id}/speaker-notes {notes:[{slide_index, speaker_note}]}`
  - narration: `POST /{id}/speaker-notes/tts/async {language, slide_indexes?, regenerate, voice?}`
  - avatars: `POST /{id}/videos/generate {slide_indices?, language?, force}`
  - placeholder: `POST /{id}/videos/{i}/placeholder`
  - portrait: `GET/PUT /{id}/videos/portrait` (multipart `file`)
  - MP4: `POST /{id}/video-export/async {language, avatars, subtitles?, …}`
  - export: `POST /{id}/export {export_as}` returns `{path, edit_path}`
  - upload: `POST /api/v1/ppt/images/upload` (multipart `file`)
  - listing: `GET /{id}/speaker-notes/tts` returns `audios[].slide_index`, and `GET /{id}/videos` returns `videos[]`
- **API-key requests get an internal JWT** (`api/middlewares.py`), so exports work with only the Bearer key.
- **The app renders a slide** as `templateV2UiToHtml(slide.ui, {fonts: presentation.fonts})` with CSS vars from `presentation.theme` (`frontend/src/render/TemplateSlideHost.vue`).
- **SPA auth** is checked through `GET /api/v1/auth/status` (`frontend/src/api/auth.ts`). The principal resolver accepts a Bearer key.

## Review Focus

1. **No key, or stack down.** Every API subcommand exits 1 with one readable line ("PRESENTON_API_KEY is not set…" / "cannot reach … is the stack up?"), never a traceback. Test: Task 1 `test_missing_key_message`, `test_unreachable_base_message`.
2. **A patch that silently does nothing.** A wrong index, or a content key that isn't in the slide (a typo), is refused before any call. Test: Task 2 `test_check_patch_*`.
3. **Edits that would wipe paid media.** `edit` on slides that already have narration or avatar videos refuses without `--yes` and names the slides. Test: Task 2 `test_edit_refuses_when_media_exists`.
4. **Theme wiped by slide-list updates.** `clone-slide` and `drop-slide` always send the pulled `theme` and `title`. Test: Task 2 `test_update_body_keeps_theme`.
5. **Accidental spend.** Paid subcommands without `--yes` exit 2 and make no HTTP request. Test: Task 3 `test_paid_commands_need_yes`.

---

### Task 1: Skill scaffold + `deck.py` core (read-only commands, tasks)

**Files:**
- Create: `.claude/skills/slideshows-decks/scripts/deck.py`
- Create: `.claude/skills/slideshows-decks/scripts/decklib.py`
- Create: `.claude/skills/slideshows-decks/tests/stub_server.py`
- Create: `.claude/skills/slideshows-decks/tests/test_deck_core.py`
- Modify: `.gitignore` (add `.claude/skills/slideshows-decks-workspace/`)

**Interfaces:**
- Produces in `deck.py`:
  - `main(argv: list[str]) -> int`, which reads env at call time, not import time
  - `class ApiError(SystemExit)`
  - `request(method, path, body=None, *, files=None, timeout=600) -> Any`
  - `wait_task(task_id: str, timeout: float = 3600, interval: float = 3) -> dict`, which returns the final task dict and raises `ApiError` on `error` or timeout
  - subcommands: `whoami`, `templates`, `layouts <template_id>`, `list [--query Q]`, `show <id>`, `pull <id> --out F`, `task <task_id> [--wait] [--timeout S]`
- Produces in `tests/stub_server.py`: `StubServer(routes: dict[tuple[str, str], tuple[int, Any]])`, a context manager.
  - `.url`
  - `.requests: list[dict(method, path, headers, json, raw)]`
  - The path match ignores the query string. A value may be a callable `(request) -> (status, body)`.

- [ ] **Step 1: Write failing tests** in `test_deck_core.py`. Run `deck.main([...])` against `StubServer` with `PRESENTON_BASE_URL=stub.url` and `PRESENTON_API_KEY=sk-presenton-test.x`, and capture stdout and stderr.
  - `test_missing_key_message`: with no key, `main(["list"])` returns 1, and stderr contains `PRESENTON_API_KEY is not set`.
  - `test_unreachable_base_message`: with base `http://127.0.0.1:9`, stderr contains `cannot reach` and `docker compose up production`.
  - `test_bearer_header_sent`: `whoami`. The stub sees `Authorization: Bearer sk-presenton-test.x`, and the key never appears in stdout.
  - `test_layouts_lists_ids_and_descriptions`: the stub `GET /api/v1/ppt/template/modern` returns 2 layouts. stdout has both ids, their descriptions, and a marker when a layout holds a `video_placeholder` image.
  - `test_show_summarises_slides`: the stub deck has 3 slides. stdout has one line per slide (index, layout id, first text value ≤ 60 chars), plus `source=` and a `theme: set|none` line.
  - `test_pull_writes_json`: `pull <id> --out f.json` writes the exact JSON returned.
  - `test_task_wait_completed` and `test_task_wait_error`: the stub returns `processing` and then `completed` (exit 0, final JSON printed), or `error` with `error.detail` (exit 1, detail on stderr).

- [ ] **Step 2: Run them and confirm they fail**
  Run: `python3 -m unittest discover -s .claude/skills/slideshows-decks/tests -p 'test_*.py' -v`
  Expected: errors importing `deck`.

- [ ] **Step 3: Implement `deck.py` (argparse subcommands) and `decklib.py`**, with `summarise_deck(deck: dict) -> list[str]` and `layout_rows(template: dict) -> list[tuple[str, str, bool]]`.
  Copy the `request()` error handling from `.claude/skills/slideshows-templates/scripts/api.py:47-70`, but raise `ApiError` instead of calling `sys.exit` at import. Handle `layouts` being either a list or `{layouts: [...]}`.

- [ ] **Step 4: Run the tests and confirm they pass.** Same command. Expected: all OK.

- [ ] **Step 5: Smoke test against the stack** (skip if `PRESENTON_API_KEY` is unset, and note it).
  Run `python3 .claude/skills/slideshows-decks/scripts/deck.py whoami && … templates && … layouts modern | head`. Expected: the key is OK, and the 14 bundled templates are listed.

- [ ] **Step 6: Commit** (if OK'd): `feat(skills): slideshows-decks API client core`

### Task 2: `deck.py` generation, editing, slots and slide-list changes

**Files:**
- Modify: `.claude/skills/slideshows-decks/scripts/deck.py`, `.claude/skills/slideshows-decks/scripts/decklib.py`
- Create: `.claude/skills/slideshows-decks/tests/test_deck_edit.py`

**Interfaces:**
- Consumes: Task 1 `request`, `wait_task`, `StubServer`.
- Produces in `decklib.py`:
  - `NO_INVENTED_NUMBERS = "Use only the numbers, metrics, prices, dates and names given in the slide markdown; never invent statistics or facts."`
  - `build_generate_body(spec: dict) -> dict` raises `ValueError`:
    - Required: `content: str`, `template: str`, `slides_markdown: list[str]` (1–50), and explicit `include_title_slide: bool` and `include_table_of_contents: bool`.
    - Allowed: `instructions`, `tone`, `verbosity`, `language`, `n_images`, `n_videos`, `web_search`, `files`, `export_as` (default `"pptx"`).
    - Any other key, including `generation_mode`, raises.
    - Appends `NO_INVENTED_NUMBERS` to `instructions` unless it's already present.
  - `check_patch(deck: dict, patch: dict, allow_new_keys: bool = False) -> list[str]`:
    - The patch shape is `{"slides": [{"index": int, "content": dict}]}`.
    - Returns one error string per unknown index, duplicate index, or content key path missing from that slide's current content (dicts are checked recursively; lists are replaced wholesale and not walked), and for an image-shaped value without `image_url`.
  - `media_slide_indexes(audios: dict, videos: dict) -> set[int]`
  - `image_slots(deck: dict, render_report: dict | None) -> list[dict]`:
    - Each item is `{index, path: list[str | int], url, prompt, box: {w, h} | None}`.
    - It covers every dict holding `image_url` in each slide's content and skips icons (`icon_url` / `__icon_url__` / `is_icon`).
    - `box` is joined from `render_report.slides[i].images[]` by URL path suffix.
  - `slides_drop(deck: dict, indexes: list[int]) -> list[dict]` and `slides_clone(deck: dict, index: int, after: int) -> list[dict]`:
    - Both reindex `0..n-1`.
    - The clone gets a new `uuid4` id and copies `layout`, `layout_group`, `ui`, `content` and `properties`, with `speaker_note` set to `""`.
  - `update_body(deck: dict, slides: list[dict]) -> dict` returns `{id, title, theme, slides}`, with `theme` always present.
- Produces in `deck.py`:
  - `generate --spec F [--wait] --yes`
  - `duplicate <id>`, which prints the new id
  - `edit <id> <patch.json> [--allow-new-keys] [--yes]`
  - `slide-edit <id> <index> "<prompt>" --yes`, which resolves the slide id from a fresh GET and refuses when `source == "pptx"`
  - `clone-slide <id> <index> --after N` and `drop-slide <id> <index…>`
  - `upload <file>`, which prints the asset URL
  - `images-search "<q>" [--limit N]`
  - `slots <deck.json> [<render-report.json>]`

- [ ] **Step 1: Write failing tests** in `test_deck_edit.py`:
  - `test_build_generate_body_appends_no_invented_numbers` (with and without existing `instructions`; the sentence isn't duplicated).
  - `test_build_generate_body_rejects_smart_and_unknown_keys` (`generation_mode` and `foo` both raise `ValueError`).
  - `test_build_generate_body_requires_explicit_title_and_toc`.
  - `test_build_generate_body_limits` (0 or 51 markdown blocks raise).
  - `test_check_patch_unknown_index`, `test_check_patch_unknown_key` (`{"title_text": …}` versus the existing `title`, with the path in the message), `test_check_patch_allows_new_keys_flag`, `test_check_patch_image_needs_url`.
  - `test_edit_refuses_when_media_exists`: the stub returns audio for slide 2. `edit` with a patch touching index 2 returns 2, makes no `POST /presentation/edit`, and stderr names slide 2 and says narration or avatars would be deleted. With `--yes` it posts.
  - `test_edit_posts_one_batched_request_and_prints_new_ids`: a 3-slide patch makes exactly one `POST /api/v1/ppt/presentation/edit`. The command then re-GETs the deck and prints `index → slide_id`.
  - `test_update_body_keeps_theme`: `drop-slide` sends `theme` equal to the pulled theme, and `slides` reindexed.
  - `test_slides_clone_new_id_and_reindex`.
  - `test_slide_edit_refuses_imported_deck`: `source: "pptx"` exits 1, no POST.
  - `test_image_slots_skips_icons_and_joins_boxes`.

- [ ] **Step 2: Run them and confirm they fail.** Same discover command. Expected: the new tests fail.

- [ ] **Step 3: Implement the helpers and subcommands.** `upload` uses a multipart body built with stdlib (the `uuid` boundary pattern from `slideshows-templates/scripts/api.py`). `edit` first GETs `/{id}/speaker-notes/tts` and `/{id}/videos`. A 404 or 422 from either one means no media. Check the GET params in `presentation.py:2150-2330`.

- [ ] **Step 4: Run the tests and confirm they pass.**

- [ ] **Step 5: Commit** (if OK'd): `feat(skills): slideshows-decks generate/edit/slots`

### Task 3: `deck.py` finishing commands, paid-operation guard, `gate`

**Files:**
- Modify: `.claude/skills/slideshows-decks/scripts/deck.py`, `.claude/skills/slideshows-decks/scripts/decklib.py`
- Create: `.claude/skills/slideshows-decks/tests/test_deck_finish.py`

**Interfaces:**
- Consumes: Task 1 `wait_task`, Task 2 `media_slide_indexes`.
- Produces in `decklib.py`:
  - `SCORE_DIMS = ("message", "accuracy", "density", "visual", "layout_fit", "consistency")`
  - `DECK_DIMS = ("narrative", "audience_fit", "cta", "pacing", "redundancy")`
  - `gate(scorecard: dict, render_report: dict, min_score: int = 4) -> tuple[bool, list[str]]`. The scorecard schema is in Task 5's `rubric.md`:
    ```json
    {"round": 1,
     "slides": [{"index": 0, "scores": {"message": 4, "accuracy": 5, "density": 4, "visual": 4, "layout_fit": 4, "consistency": 5},
                 "unsourced_claims": [], "issues": [{"problem": "…", "fix": "…", "tool": "edit|slide-edit|visual|notes"}]}],
     "deck": {"scores": {"narrative": 4, "audience_fit": 4, "cta": 4, "pacing": 4, "redundancy": 4}, "issues": []}}
    ```
  - `PAID = {"generate", "slide-edit", "image-generate", "tts", "avatars", "video"}`
- Produces in `deck.py`:
  - `notes <id> [--slides 1,2] [--regenerate] [--verbosity high]`
  - `notes-set <id> <notes.json>`, where `notes.json` is `[{slide_index, speaker_note}]`
  - `tts <id> --language L [--voice V] [--slides …] [--regenerate] --yes [--wait]`
  - `portrait <id> [--set FILE]`
  - `placeholder <id> <index>` (not paid; SKILL.md marks it fallback-only)
  - `avatars <id> [--slides …] [--force] --yes [--wait]`
  - `video <id> --language L [--avatars] [--subtitles soft|burned] [--animate] --yes [--wait]`
  - `export <id> --as pptx|pdf [--out F]`, which downloads the returned `path`
  - `download <path> --out F`
  - `image-generate "<prompt>" --yes`
  - `gate <scorecard.json> <render-report.json> [--min 4]`, which exits 0 on pass and 1 on fail, with the reasons printed

- [ ] **Step 1: Write failing tests:**
  - `test_paid_commands_need_yes` loops over every `PAID` command with minimal args. Each exits 2, the stub records 0 requests, and stderr says `paid operation` and what it would spend.
  - `test_gate_passes_clean`.
  - `test_gate_fails_unsourced_claim_even_with_top_scores`.
  - `test_gate_fails_low_or_missing_dimension`.
  - `test_gate_fails_render_issues` (`issues_total: 2`).
  - `test_gate_fails_deck_score`.
  - `test_export_downloads_file`: the stub `/export` returns `{path: "/app_data/exports/x.pptx"}`, the stub serves bytes at that path, and `--out` holds those bytes.
  - `test_notes_set_body_shape`.
  - `test_tts_wait_polls_until_completed`.

- [ ] **Step 2: Run them and confirm they fail.**

- [ ] **Step 3: Implement.** Paid commands print one line, `PAID: <operation> on <n> slide(s)`, before calling.

- [ ] **Step 4: Run all `deck` tests and confirm they pass.**

- [ ] **Step 5: Commit** (if OK'd): `feat(skills): slideshows-decks finishing commands and gate`

### Task 4: `render_deck.mjs` and `shoot.mjs`

**Files:**
- Create: `.claude/skills/slideshows-decks/scripts/render_deck.mjs`
- Create: `.claude/skills/slideshows-decks/scripts/shoot.mjs`
- Create: `.claude/skills/slideshows-decks/tests/fixtures/make_fixture_deck.mjs`
- Create: `.claude/skills/slideshows-decks/tests/fixtures/shoot_page.html`, a static page with `#feature`, `#private` and `#hide-me`
- Create: `.claude/skills/slideshows-decks/tests/render_deck.test.mjs`, `.claude/skills/slideshows-decks/tests/shoot.test.mjs`

**Interfaces:**
- **`render_deck.mjs`:**
  - Usage: `render_deck.mjs <presentation_id> | --file deck.json [--out DIR] [--base URL] [--slides 0,3]`.
  - Writes `DIR/slide-NN.png` (1280×720), `DIR/contact-sheet.png` and `DIR/report.json`:
    ```json
    {"presentation_id": "…", "issues_total": 0,
     "slides": [{"index": 0, "layout": "…", "png": "…", "issues": ["overflow: …"],
                 "images": [{"src": "…", "box": {"x": 0, "y": 0, "w": 0, "h": 0}, "ok": true}]}]}
    ```
  - Exit codes: 1 when `issues_total > 0`, 2 on a usage or fetch error.
  - The issue strings match `render_layouts.mjs` exactly: `overflow:`, `overflow-x:`, `off-stage:`, `covers presenter:`, `broken image:`, `asset:`.
  - A slide whose `ui` is not a dict (Smart HTML) is recorded with the issue `skipped: no template ui` and doesn't count in `issues_total`.
- **`shoot.mjs`:**
  - Usage: `shoot.mjs (--path /route | --url URL | --image FILE) --out F.png [--base URL] [--viewport 1440x900] [--scale 2] [--wait-for SEL] [--selector SEL | --clip x,y,w,h] [--hide SEL,…] [--mask SEL,…] [--highlight SEL,…] [--frame none|rounded|browser] [--fit WxH] [--pad N]`.
  - `--path` is resolved against the base URL, with the Bearer header on that origin only.
  - Masking is a CSS `filter: blur(12px)`, and highlights are a 4px accent outline plus a glow. Both are injected before the capture.
  - `--image` skips capture and only frames and fits an existing PNG, to refit masters to slot boxes.
  - `--fit WxH` gives output pixels `W*scale × H*scale`, contained with `--pad`.
  - Exit codes: 1 for a missing selector, a redirect to `/login`, or a page error; 2 for usage.

- [ ] **Step 1: Write failing tests** (`node --test`):
  - `make_fixture_deck.mjs` builds a deck JSON from `templates/modern/template.json`, using its first 3 layouts as `ui`, `theme` as the template theme and `fonts` as the template fonts. A second variant stuffs 600 characters into the first `decorative:false` text element.
  - `render_deck.test.mjs` → `renders clean fixture`: exit 0, 3 PNGs, `issues_total` 0.
  - `render_deck.test.mjs` → `flags overflow`: exit 1, and the first slide's issues start with `overflow`.
  - `render_deck.test.mjs` → `skips non-template slide`.
  - `shoot.test.mjs` → `fit size`: `--url file://…/shoot_page.html --selector #feature --fit 800x450 --scale 2` gives a PNG of 1600×900. Read the size from the PNG IHDR bytes.
  - `shoot.test.mjs` → `mask changes pixels`: a masked and an unmasked shot of `#private` differ.
  - `shoot.test.mjs` → `missing selector exits 1`.
  - `shoot.test.mjs` → `image mode frames existing png`.

- [ ] **Step 2: Run them and confirm they fail**
  Run: `node --test .claude/skills/slideshows-decks/tests/`
  Expected: the scripts aren't found.

- [ ] **Step 3: Implement `render_deck.mjs`** by copying from `.claude/skills/slideshows-templates/scripts/render_layouts.mjs`:
  - the Vite SSR loader and `buildHtml` (lines 237-256), using `presentation.theme` and `presentation.fonts` in place of the template's
  - `LOCAL_ROOTS` / `localFile` and the Bearer fallthrough route (258-330)
  - the measurement block and issue strings (360-415)
  - the contact sheet (420+)

  Fetch the deck with `GET /api/v1/ppt/presentation/{id}` using the Bearer key.

- [ ] **Step 4: Implement `shoot.mjs`.** Frame and fit by loading a generated HTML page that holds the capture as a data URI (browser bar or rounded corners, shadow, padding), then screenshot it at `--fit` × `--scale`. No ImageMagick dependency.

- [ ] **Step 5: Run `node --test` and confirm it passes.**

- [ ] **Step 6: Live checks** (need the key; record the results in the task report):
  - (a) Run `render_deck.mjs <id>` on an existing deck from `deck.py list` and compare it with `/p/<id>` in the app. This is spec check 4.
  - (b) Run `shoot.mjs --path / --out lib.png` and `--path /p/<id>`, then open the PNGs. It must not be the login page. This is spec check 3. If it fails, document the `chrome-browser` fallback in `visuals.md` (Task 5).

- [ ] **Step 7: Commit** (if OK'd): `feat(skills): slideshows-decks deck renderer and screenshot tool`

### Task 5: References, reviewer prompt, docs-drift test

**Files:**
- Create: `.claude/skills/slideshows-decks/references/api.md`, `rubric.md`, `visuals.md`, `narratives.md`, `research.md`, `reviewer-prompt.md`
- Create: `.claude/skills/slideshows-decks/tests/test_docs.py`

**Interfaces:**
- Consumes: the subcommand names from Tasks 1–3, `SCORE_DIMS` and `DECK_DIMS` from Task 3, and the script flags from Task 4.
- Produces:
  - `rubric.md` holds the scorecard schema above, verbatim. It defines each dimension with what a 2, a 4 and a 5 look like. It sets the hard gate (any `unsourced_claims` fails the slide) and the stop rule (gate passes, or 3 rounds).
  - `reviewer-prompt.md` is a prompt template with `{{RUN_DIR}}`, `{{ROUND}}`, `{{RENDERS}}`, `{{OUTLINE}}`, `{{SOURCES}}`, `{{REPORT}}`. It tells the reviewer to Read every slide PNG and write only `scorecard-{{ROUND}}.json`.

- [ ] **Step 1: Write the failing `test_docs.py`:**
  - `test_every_deck_command_mentioned_exists` collects ``deck.py <word>`` mentions across `SKILL.md` (if present) and `references/*.md`, and checks each against `deck.main(["--help"])` choices.
  - `test_rubric_schema_matches_gate_dims`: `json.loads` the first ```json block in `rubric.md` and assert its slide score keys equal `SCORE_DIMS` and its deck keys equal `DECK_DIMS`.
  - `test_no_smart_endpoints_documented`: no `generate/smart`, `edit-html` or `generation_mode` except inside a "never" sentence. The check is that the line also contains `never` or `Never`.
  - `test_reviewer_prompt_placeholders`: all six placeholders are present.

- [ ] **Step 2: Run it and confirm it fails.** `python3 -m unittest … test_docs -v` fails because the files are missing.

- [ ] **Step 3: Write the references**:
  - **`api.md`:**
    - every endpoint in "Facts the tasks rely on", with its `deck.py` command
    - the pitfalls: new ids after `/edit`, media cascade, theme wipe, `slide_update`
    - a costs table (which calls are paid and what they spend)
    - the imported-deck rules
  - **`visuals.md`:**
    - the preference order and decision table: visual need → tool → fallback
      - native chart/table/infographic content
      - dataviz guidance, then a local HTML/SVG, then `shoot.mjs --url file://`
      - artifact-diagramming guidance, then a local SVG
      - `shoot.mjs --path`, with `chrome-browser` as the fallback
      - `deck.py images-search`
      - `deck.py image-generate`
    - Never publish an Artifact for a slide visual.
    - Masters (2×, uncropped) are fitted later with `deck.py slots` + `shoot.mjs --image --fit`.
    - Privacy: crop to the feature and `--mask` other deck titles, names and emails.
    - Optional ImageMagick recipes.
  - **`narratives.md`:** arcs with slide counts for commercial/sales, investor pitch, product tour, report/update and training. Each has the job of each slide and the closing CTA.
  - **`research.md`:**
    - subject recognition (this repo / another codebase / a topic / user files)
    - the repo recon recipe: README, VISION.md, CLAUDE.md, docs/, router/views, endpoints, templates; feature inventory; UI screens to capture; 3–5 highlights
    - web research: WebSearch, `deep-research`, the web-fetch agent
    - file extraction: the `pdf`/`docx`/`xlsx`/`pptx` skills
    - the `sources.md` format: `S1 | claim | source (file:line or URL) | date read`
  - **`reviewer-prompt.md`:** the reviewer gets no authoring context. It reads every PNG, checks each number and claim against `sources.md`, and writes the JSON schema only.

- [ ] **Step 4: Run `test_docs` and confirm it passes.**

- [ ] **Step 5: Commit** (if OK'd): `docs(skills): slideshows-decks references and rubric`

### Task 6: `SKILL.md` + cross-links (other skill, CLAUDE.md, memory)

**Files:**
- Create: `.claude/skills/slideshows-decks/SKILL.md`
- Modify: `.claude/skills/slideshows-templates/SKILL.md:3` (description)
- Modify: `CLAUDE.md` (one line under Frontend)
- Create: `/home/matteo/.claude/projects/-var-www-presenton/memory/slideshows-decks-skill.md`; Modify: `…/memory/MEMORY.md`
- Modify: `.claude/skills/slideshows-decks/tests/test_docs.py` (add frontmatter test)

**Interfaces:**
- Consumes: every command, flag and reference file from Tasks 1–5.
- Produces:
  - The frontmatter `name: slideshows-decks`.
  - A `description` under 1024 characters that triggers on: making, generating, writing, updating, improving or fixing a presentation, deck, pitch, slides or slideshow from a subject, repo, files or a prompt; "make a sales deck about X"; and "update my deck with Y".
  - It excludes template and layout design (that's `slideshows-templates`) and Smart presentations.

- [ ] **Step 1: Extend `test_docs.py`.**
  - `test_skill_frontmatter`: `name == "slideshows-decks"`, the description is 1–1024 characters, and it mentions `slideshows-templates`.
  - `test_skill_mentions_every_phase`: headings for Setup, Understand, Research, Outline, CHECKPOINT, Visuals, Generate, Place, Render, Assess, Fix, Finish, Report and Edit mode.

- [ ] **Step 2: Run them and confirm they fail.**

- [ ] **Step 3: Write `SKILL.md`** (target ≤ 250 lines; details live in the references).
  - It covers the loop in spec §"The loop", steps 0–12, plus edit mode, with the exact `deck.py`, `render_deck.mjs` and `shoot.mjs` commands.
  - Each command takes `<run>` = `.claude/skills/slideshows-decks-workspace/runs/<slug>/`, and Claude updates `<run>/state.json` (`{phase, presentation_id, original_id?, task_ids, round}`) at every phase boundary.
  - The CHECKPOINT content and the cost counts are listed.
  - The step-7 order is spelled out: slide-edit, then re-pull, then fit visuals, then one batched `edit`, then re-pull.
  - **Hard rule: no content edits after `tts`/`avatars`** unless you then regenerate the media for the affected slides.
  - The reviewer is dispatched as a fresh `general-purpose` subagent with `references/reviewer-prompt.md`.
  - Then run `deck.py gate`.
  - Finish order: notes → tts → avatars → video → export pptx/pdf → `pdftoppm -r 50` spot-check.
  - Report contract per spec §12.

- [ ] **Step 4: Change the `slideshows-templates` description.** Replace "Not for generating a presentation's content from an existing template (that's the normal app flow)" with "Not for generating or editing a presentation's content (use slideshows-decks)".

- [ ] **Step 5: Add a line to `CLAUDE.md`.** "Project skills: `slideshows-templates` (template/layout design) and `slideshows-decks` (research → generate → verify → fix decks through the API, and edit existing decks on a copy)."

- [ ] **Step 6: Write the memory file** (`type: project`, linking `[[slideshows-templates-skill]]` and `[[avatar-is-flagship]]`) and its `MEMORY.md` pointer.

- [ ] **Step 7: Run all Python tests and `node --test`. Everything should pass.**

- [ ] **Step 8: Commit** (if OK'd): `feat(skills): slideshows-decks playbook`

### Task 7: Evals + live acceptance

**Files:**
- Create: `.claude/skills/slideshows-decks/evals/commercial-slideshows/{case.yaml,prompt.md,graders/*.md}`
- Create: `.claude/skills/slideshows-decks/evals/market-overview-web/…`
- Create: `.claude/skills/slideshows-decks/evals/update-existing-deck/…`

**Interfaces:**
- Consumes: the whole skill.
- Format: copy `.claude/skills/slideshows-templates/evals/kpi-chart-layout-civic/` exactly (`schema_version: "1.1"`, `expected_outcome`, prompt frontmatter with tags, `max_turns`, `timeout_seconds`, `allowed_tools`, and `graders/NN-*.md` with `type: llm`, `focus: trace`, `weight: 1`).

- [ ] **Step 1: Write the 3 cases.** Each prompt says "skip avatars and MP4" (`n_videos: 0`) and pre-approves the checkpoint, so the eval runs unattended.
  - **commercial-slideshows graders:**
    - The run folder has `brief.md`, `sources.md`, `outline.json` and `scorecard-*.json`.
    - At least 1 UI screenshot and at least 1 chart or diagram were placed in the deck.
    - The final `deck.py gate` passed, or the report lists what failed after 3 rounds.
    - Every number on the slides is in `sources.md`.
    - No smart endpoint was called.
    - No template file changed (`git status templates/` is clean).
  - **market-overview-web graders:**
    - Web sources have URLs in `sources.md`.
    - A native chart is used for the numeric data.
  - **update-existing-deck graders:**
    - `duplicate` ran before any `edit`.
    - The original deck's slides are unchanged (compare its `pull` before and after).
    - Before and after contact sheets exist.

- [ ] **Step 2: Validate that the case files parse.** Run `python3 -c "import yaml,glob;[yaml.safe_load(open(f)) for f in glob.glob('.claude/skills/slideshows-decks/evals/*/case.yaml')]"`. Use the backend venv python if `yaml` is missing.

- [ ] **Step 3: Live build-time checks.** These need the key and the user's OK, because they cost credits. Run them on one small 4-slide deck generated with `deck.py generate --yes`:
  1. Upload a PNG and `edit` it in as `image_url`. Render it and check the image shows.
  2. `edit` chart `categories` and `series`. Render it and check the chart changed.
  3. *(covered in Task 4 Step 6)*
  4. *(covered in Task 4 Step 6)*
  5. Import any `.pptx` (UI "From PowerPoint"), then run `edit` on it and `slide-edit` on it. `edit` should work and `slide-edit` should be refused locally.
  6. `slides_markdown` with 4 blocks: record the actual slide count, whether `include_title_slide` adds a slide or uses block 1, and whether `n_images` is honoured. State the rule in `SKILL.md` step 6.
  7. After `tts` on slide 1, `edit` of slide 1 without `--yes` is refused. With `--yes`, the narration audio for that slide is gone (GET tts).

  Record the results in `slideshows-decks-workspace/build-checks.md`, and fix the docs where reality differs.

- [ ] **Step 4: Acceptance run** (with the user's OK). Run "commercial presentation about Slideshows" end to end through the skill, including avatars and MP4 if the user agrees. Check that the deliverables in spec §Verification exist, then open the contact sheet and the PPTX/PDF.

- [ ] **Step 5: Commit** (if OK'd): `test(skills): slideshows-decks evals`
