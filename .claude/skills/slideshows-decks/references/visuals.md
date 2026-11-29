# Visuals: what to make, with which tool, and how it reaches the slide

A slide's visual should *be* evidence: the real UI, the real numbers, the real flow.
Decorative stock photos are the last resort.

## Contents
1. Preference order and decision table
2. Masters now, fitting later
3. Charts and diagrams as local files
4. UI screenshots
5. Fitting a master to its slot, then placing it
6. Privacy
7. ImageMagick recipes (optional)

## 1. Preference order

1. **Native layout elements**: the layout's own `chart`, `table` or `infographic` field. They stay
   editable in the app and use the template's palette. Patch the data with `deck.py edit`
   (shapes in `api.md` §3). Choose a layout that has one when the outline needs data.
2. **Generated graphics**: a chart the native element can't draw, an architecture or flow diagram.
   You write them as local HTML/SVG and rasterise them (§3).
3. **Focused UI screenshots** of the product (§4).
4. **Stock photos**: `deck.py images-search "<query>"`, for human or atmosphere slides only.
5. **AI images**: `deck.py image-generate "<prompt>" --yes`, only if listed in the approved visuals plan.

| the slide needs | tool | fallback |
|---|---|---|
| numbers over time or across categories | native `chart` field | `dataviz` skill guidance → local SVG → `shoot.mjs --url file://…` |
| a comparison grid, pricing, specs | native `table` field | layout with a text-list per column |
| a process, timeline, funnel, cycle | native `infographic` field | `artifact-diagramming` skill guidance → local SVG |
| architecture, data flow, integrations | `artifact-diagramming` guidance → local SVG | a simple boxes-and-arrows SVG you draw |
| "this is what it looks like" | `shoot.mjs --path` on the Vue app | `chrome-browser` skill in the user's logged-in Chrome, then crop |
| people, place, mood | `deck.py images-search` | `deck.py image-generate --yes` (approved only) |

Use the `dataviz` and `artifact-diagramming` skills **for their guidance** (form, palette, labels,
legibility). Write the file locally. **Never publish an Artifact for a slide visual.** If a skill
isn't available, use the fallback column.

## 2. Masters now, fitting later

You make visuals *before* generation (step 5), but slot sizes are only known after generation
(the structure LLM picks the layouts). So:
- Make **masters** in `<run>/assets/masters/`: uncropped, at 2× density, generous size
  (charts and diagrams 1600×1000 CSS px or more; screenshots with `--scale 2`).
- After generation, `deck.py slots` gives each image slot's real box, and §5 fits the master to it.
- Image slots exist only on the slides the app gave an image layout, and it gives `n_images` of them
  (SKILL.md step 6). Set `n_images` to the number of image slides in your plan.

## 3. Charts and diagrams as local files

Write one self-contained HTML file per visual: inline SVG, no network, no external fonts.
Use the deck's colours so the visual looks native. They are in `deck.json` →
`theme.colors` (`primary`, `background`, `background_text`, `graph_0` … `graph_9`). Before
generation, read the template's theme with `deck.py templates` / `layouts`, or from
`templates/<id>/template.json` for bundled templates.

```bash
node .claude/skills/slideshows-decks/scripts/shoot.mjs --url file://<run>/assets/src/growth.html \
  --selector svg --scale 2 --out <run>/assets/masters/growth.png
```

Chart rules (from dataviz): one message per chart (say it in the slide headline), label the
data directly instead of using a legend where possible, no 3D, no pie with more than 5 slices,
start bar axes at zero, and every number must come from `sources.md`.

## 4. UI screenshots

The Vue app is at `$SLIDESHOWS_APP_URL` (dev `http://localhost:5173`, prod the nginx front).
`shoot.mjs` refuses the old Next.js UI on `:5001` and exits 1 if the app redirects to `/login`.

```bash
node .claude/skills/slideshows-decks/scripts/shoot.mjs --path /p/<deck_id> --viewport 1440x900 --scale 2 \
  --wait-for "[data-template-v2-html-slide]" --out <run>/assets/masters/editor.png
node .claude/skills/slideshows-decks/scripts/shoot.mjs --path / --selector main --mask "<selector of other deck titles>" \
  --highlight "<selector of the feature>" --scale 2 --out <run>/assets/masters/library.png
```

- Find selectors by reading the Vue view (`frontend/src/views/*.vue`, `frontend/src/components/**`)
  or by a first plain capture. Prefer stable attributes (`data-*`, `aria-label`) over classes.
- One screenshot per point. Crop to the feature (`--selector` / `--clip`), not the whole window.
- Good subjects for this product: the deck library, the create wizard (including the Presenter
  step), the editor with a slide selected, the template gallery, present mode with the avatar,
  and the export dialog. Use a deck you just generated as the on-screen content.
- If `shoot.mjs` exits 1 at `/login`, the key isn't accepted by the SPA. Load the
  `chrome-browser` skill, capture in the user's logged-in Chrome, save the PNG into
  `assets/masters/`, and continue with §5.

## 5. Fit, upload, place

```bash
python3 .claude/skills/slideshows-decks/scripts/deck.py pull <id> --out <run>/deck.json
node .claude/skills/slideshows-decks/scripts/render_deck.mjs --file <run>/deck.json --out <run>/renders/round-0
python3 .claude/skills/slideshows-decks/scripts/deck.py slots <run>/deck.json <run>/renders/round-0/report.json
#   2  body.photo   560x420  /app_data/images/…   ← index, content path, slot box, current url
node .claude/skills/slideshows-decks/scripts/shoot.mjs --image <run>/assets/masters/editor.png --fit 560x420 \
  --scale 2 --frame browser --out <run>/assets/final/s02-editor.png
python3 .claude/skills/slideshows-decks/scripts/deck.py upload <run>/assets/final/s02-editor.png   # prints the URL
```

Then put `{"image_url": "<url>", "image_prompt": "<what it shows>"}` at that content path in this
round's single `patch.json` (`deck.py edit`). Use `--frame browser` for app screenshots,
`--frame rounded` for diagrams on busy backgrounds, and `--frame none` for charts.

## 6. Privacy

The user chose to screenshot their own account as-is, so every capture must be clean before it
leaves the machine:
- Crop to the feature.
- `--mask` other decks' titles and thumbnails, names, emails, avatars of real people,
  API keys and settings values. `--mask` and `--hide` also reach inside shadow roots (the app renders
  slides in one), and `shoot.mjs` exits 1 when one of them matches nothing, so a typo can't leave data
  visible.
- `--hide` toasts and dev banners.
- Open every master with the Read tool and check it before using it. The reviewer also checks.

## 7. ImageMagick recipes (optional; `magick` is installed)

```bash
magick in.png -crop 1200x700+80+120 +repage out.png                          # crop (w x h + x + y)
magick in.png -resize 1120x840^ -gravity center -extent 1120x840 out.png     # cover-fit to a slot at 2x
magick in.png -resize 1120x840 -background none -gravity center -extent 1120x840 out.png   # contain-fit
```
