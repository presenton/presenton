# Slideshows API for deck work

Everything here goes through `scripts/deck.py` (stdlib, Bearer key). Read this before
your first edit of a deck: three endpoints have side effects that silently destroy work
if you call them in the wrong order.

## Contents
1. Environment and auth
2. Endpoint map
3. Content shapes for patches
4. Pitfalls (read this)
5. Costs
6. Imported PowerPoint decks

## 1. Environment and auth

| variable | meaning | default |
|---|---|---|
| `PRESENTON_API_KEY` | personal key `sk-presenton-<id>.<secret>` (app: Settings → API keys) | none, so every call fails with one line |
| `PRESENTON_BASE_URL` | the API (nginx in front of FastAPI) | `http://localhost:5001` |
| `SLIDESHOWS_APP_URL` | the Vue app, for UI screenshots | falls back to `PRESENTON_BASE_URL` |

- On the **dev stack**, `:5001` serves the API and the *old* Next.js UI. The Vue app is Vite on `:5173`
  (`docker compose -f docker-compose.frontend.yml up`), so set `SLIDESHOWS_APP_URL=http://localhost:5173`.
  In **prod** (`docker-compose.prod.yml`) one nginx front serves both.
- API-key requests get an internal session for exports, so PPTX/PDF/MP4 export works with only the key.
- Never print, store or commit the key. Without it, say so and stop the API part of the run.

## 2. Endpoint map (prefix `/api/v1/ppt`, except async tasks)

| purpose | call | `deck.py` |
|---|---|---|
| templates / layouts | `GET /template/all`, `GET /template/{id}` | `templates`, `layouts <t>` |
| list / read a deck | `GET /presentation/all`, `GET /presentation/{id}` | `list`, `show`, `pull` |
| generate (template mode) | `POST /presentation/generate/async` → `GET /api/v1/async-tasks/status/{id}` | `generate --spec --wait --yes` |
| copy a deck | `POST /presentation/{id}/duplicate` | `duplicate` |
| patch slide content | `POST /presentation/edit` `{presentation_id, slides:[{index, content}], export_as}` | `edit` |
| replace one slide's whole content | `PATCH /presentation/update` (that slide `ui: null`, new `content`), then `POST /presentation/edit` with `{index, content: {}}` | `set-content` |
| AI re-layout of one slide | `POST /slide/edit` `{id, prompt}`, then the same ui rebuild | `slide-edit --yes` |
| add / remove / reorder slides | `PATCH /presentation/update` `{id, title, theme, slides}` | `clone-slide`, `drop-slide` |
| upload an image | `POST /images/upload` (multipart `file`) → `file_url` | `upload` |
| stock / AI images | `GET /images/search?query=&limit=`, `GET /images/generate?prompt=` | `images-search`, `image-generate --yes` |
| speaker notes | `POST /presentation/{id}/speaker-notes`, `PUT …/speaker-notes {notes:[{slide_index, speaker_note}]}` | `notes`, `notes-set` |
| narration | `POST /presentation/{id}/speaker-notes/tts/async {language, slide_indexes?, voice?}` | `tts --yes` |
| avatar portrait / slot | `GET/PUT /presentation/{id}/videos/portrait`, `POST /presentation/{id}/videos/{i}/placeholder` | `portrait`, `placeholder` |
| avatar videos | `POST /presentation/{id}/videos/generate {slide_indices?, force}` | `avatars --yes` |
| narrated MP4 | `POST /presentation/{id}/video-export/async {language, avatars, subtitles?}` | `video --yes` |
| export | `POST /presentation/{id}/export {export_as}` → `{path}` then `GET {path}` | `export --as pptx\|pdf` |

Template generation only. Never call Smart generation (`generate/smart*`) or `slide/edit-html`.

## 3. Content shapes for patches

`deck.py pull` shows each slide's `content`. Patch **only keys that already exist** there
(`deck.py edit` refuses unknown keys), keeping the same nesting. `/presentation/edit` merges with
`deep_update` (`servers/fastapi/utils/dict_utils.py`):
- **Lists merge item by item.** Keep each list's item count. A shorter list leaves the old trailing
  items in place, a longer one is cut, and an empty list is ignored. `deck.py edit` refuses all three.
- New keys keep only plain values; objects and lists under a new key are dropped.
- To change a list's length (fewer bullets, more chart categories, extra table rows), write the slide's
  whole content and run `deck.py set-content <id> <index> content.json`. It must have the same keys as
  now, but lists may be any length. It replaces the content and rebuilds the slide's ui from its layout.

| element | value shape |
|---|---|
| text | `"string"`. Markdown `**bold**` and `*italic*` work. Respect the layout's `max_length` (see the layout in `deck.py layouts`, or overflow shows up in the render) |
| text-list | `["item", "item"]`, at most the layout's `max_items` |
| image | `{"image_url": "/app_data/images/…png", "image_prompt": "what it shows"}`: url from `deck.py upload` |
| icon | `{"icon_url": "…", "icon_query": "…"}` (rarely worth changing) |
| chart | `{"chart_type": "bar", "title": "…", "categories": ["Q1","Q2"], "series": [{"name": "Revenue", "values": [12, 18]}]}`. Types: bar, horizontal_bar, stacked_bar, horizontal_stacked_bar, line, area, pie, donut, scatter, radar, polar_area. Pie/donut use only the first series |
| table | `{"columns": ["Plan", "Price"], "rows": [["Team", "$12"], ["Pro", "$29"]]}` |
| infographic | `{"data": {…same keys as the current value…}}` |

## 4. Pitfalls

1. **`POST /presentation/edit` recreates every patched slide.** Each one gets a **new slide id**,
   and its narration audio and avatar video are **deleted** (database cascade). It also runs a full
   export on every call. So:
   - Batch all of a round's content changes into **one** `edit` call.
   - **Re-pull** before using any slide id (for `slide-edit`).
   - Finish every content change **before** `tts` / `avatars`. `deck.py edit` refuses (exit 2) to patch
     slides that have media unless you pass `--yes`, and then you must regenerate their media.
2. **`POST /slide/edit` overwrites the whole slide but not its rendered `ui`.** The backend LLM picks a
   new layout and rewrites the content, and may fetch new images (paid). It doesn't rebuild the `ui` the
   app renders, so `deck.py slide-edit` rebuilds it (update with `ui: null`, then an empty `edit`). A
   presenter slot added at generation (not part of the layout) is lost: re-add it with `placeholder`.
   Any direct edit you made to that slide is gone. Order: layout swaps first, re-pull, then direct
   `edit` patches. A slide with narration can't be re-laid-out (the request fails).
3. **`PATCH /presentation/update` nulls the deck theme unless it is sent.** `clone-slide` and
   `drop-slide` always send it. Never call this endpoint by hand. It also deletes any slide whose id is
   missing from the list.
4. **`PATCH /presentation/slide_update` stores `ui` verbatim**, without re-applying content. Never use it
   for content.
5. **`slides_markdown` skips the outline LLM.** One markdown block becomes one slide's outline. The
   structure LLM still picks the layout for each slide from the template, steered by the block's wording.
   Check the mapping by index after generation.
6. **A duplicate starts without media.** `duplicate` copies slides, not narration audio, avatar videos or
   the portrait. Plan narration and avatars for the whole copy.
7. **`edit` and `set-content` re-apply content over the slide's `ui`.** Layout tweaks made by hand in the
   app editor live only in `ui`, so on patched slides they are lost.
8. **A paid task outlives a failed wait.** If `--wait` loses contact, check with `deck.py task <task_id> --wait`.
   Never re-run the paid command.

## 5. Costs (what needs `--yes`)

| command | spends |
|---|---|
| `generate` | backend LLM for every slide, plus one provider image per image slot (`n_images`): stock or AI, depending on the server's image provider |
| `slide-edit` | backend LLM for one slide, plus possibly new images |
| `image-generate` | one AI image from the configured provider |
| `tts` | text-to-speech for each narrated slide |
| `avatars` | OpenRouter/HeyGen credits for each avatar slide |
| `video` | MP4 render (CPU), plus narration for slides that lack audio |

Free: everything else, including `edit`, `upload`, `images-search`, `export`, `notes-set`, `placeholder`.
`notes` (backend writes speaker notes) uses the backend LLM but is cheap; it isn't gated.
At the CHECKPOINT, state these as **counts** (e.g. "1 generation of 12 slides, 0 AI images,
12 narrated slides, 4 avatar slides, 1 MP4"). Don't give money estimates; you don't know the provider's prices.

## 6. Imported PowerPoint decks (`source = "pptx"`)

- Imported decks have no template layout (`layout = null`) and empty `content`, so content patches can't
  change what a slide shows. `deck.py edit`, `set-content` and `slide-edit` refuse them.
- Content changes happen in the app editor.
- Never rebuild an imported deck from a template; it keeps its own design.
- Notes, narration, avatars, MP4 and export work as usual.
