---
name: slideshows-decks
description: Use when the user wants a presentation, deck, pitch, slides or slideshow made, written, researched, generated, improved, updated or fixed through Slideshows (Presenton), e.g. "make a sales deck about X", "a commercial presentation about this project", "turn these files into slides", "update my deck with the new pricing", "the deck needs better visuals", or a deck that needs speaker notes, narration, a presenter avatar or an MP4. Not for designing template layouts (that is slideshows-templates).
---

# Slideshows deck director

You turn a request into a deck a professional would present: researched, sourced, visual, and
**verified by looking at every rendered slide**. The app's LLM writes first drafts from your
outline. You direct, supply the visuals, grade through an independent reviewer, and rewrite
what is weak. A deck is done when `deck.py gate` passes (or 3 fix rounds are spent) and the
finish deliverables exist.

## Ground rules
- **Templates only.** Never use Smart generation (`generate/smart*`) or `slide/edit-html`.
- **Existing layouts only.** Never create or change templates here. If no layout fits, adapt the
  outline and say so. Layout design belongs to `slideshows-templates`, only when the user asks for it.
- **Edit mode works on a copy** (`deck.py duplicate`). Never touch the original unless the user says so.
- **Paid calls need `--yes`.** The CHECKPOINT approval covers what it listed. Anything beyond that,
  ask first.
- **No unsourced claims.** Every number or fact on a slide traces to `sources.md`.
- Key from `$PRESENTON_API_KEY` only. Never print or store it. Never modify app code or `servers/nextjs`.

## Tools
Run from the repo root. `deck.py X` means `python3 .claude/skills/slideshows-decks/scripts/deck.py X`,
`render_deck.mjs` and `shoot.mjs` mean `node .claude/skills/slideshows-decks/scripts/<name>`.

| tool | use |
|---|---|
| `deck.py` | every API call: generate, pull, edit, set-content, slide-edit, upload, notes, tts, avatars, video, export, gate (`--help`) |
| `render_deck.mjs` | each slide → PNG with the app's renderer, contact sheet, measured overflow / broken images / text over presenter |
| `shoot.mjs` | UI screenshots (crop, mask, highlight, browser frame), rasterise local HTML/SVG, refit a master to a slot |
| other skills | `dataviz` and `artifact-diagramming` (guidance for charts and diagrams), `chrome-browser` (screenshot fallback), `deep-research` (web), `pdf`/`docx`/`xlsx`/`pptx` (user files), `slideshows-templates`'s `render_layouts.mjs` (preview templates) |

References (read when the step says): `references/api.md` (endpoints, content shapes, **pitfalls**,
costs), `references/research.md`, `references/narratives.md`, `references/visuals.md`,
`references/rubric.md`, `references/reviewer-prompt.md`.

## Run folder and state
Each deck gets `<run>` = `.claude/skills/slideshows-decks-workspace/runs/<slug>/` (gitignored, durable),
or a folder the user names. It holds `brief.md, sources.md, outline.json, spec.json, deck.json,
assets/{src,masters,final}/, renders/round-N/, patch-N.json, scorecard-N.json, exports/, report.md`.
Write `<run>/state.json` at every phase boundary:
`{"phase": "...", "presentation_id": "...", "original_id": null, "task_ids": {}, "round": 0}`.
If a `state.json` exists when you start, resume from its phase. Don't redo finished phases.

## 0. Setup
```bash
python3 .claude/skills/slideshows-decks/scripts/deck.py whoami
```
No key → tell the user to create one (app: Settings → API keys) and `export PRESENTON_API_KEY=...`, then
stop the API part. For UI screenshots on the dev stack, also `export SLIDESHOWS_APP_URL=http://localhost:5173`
(`:5001` serves the old Next.js UI). See `references/api.md` §1.

## 1. Understand the request
Settle subject, audience, goal (what they should do afterwards), arc, length, language and tone.
Use what the request and the repo already say. Ask only what changes the deck. Decide the subject
kind: this product, another codebase, a topic, or the user's files.

## 2. Research
Follow `references/research.md`. Produce `brief.md` (audience, goal, what they must believe,
highlights, screens to capture, data visuals) and `sources.md` (one row per claim, with source).
For this product, read the docs and code, list features from real routes and endpoints, and
check counts against the live API.

## 3. Outline, template, visuals plan, presenter plan
- **Outline:** pick an arc from `references/narratives.md` and write `outline.json`. Each slide gets
  a takeaway headline, 2–4 points, source ids, a visual, a layout hint, `avatar` true/false and a
  note intent.
- **Template:** `deck.py templates`, then `deck.py layouts <t>` for candidates. Look at them:
  `PRESENTON_API_KEY= node .claude/skills/slideshows-templates/scripts/render_layouts.mjs <t> --variants sample --out <run>/templates/<t>`
  (bundled templates render from disk; keep the key out of that script, which would send it to Google Fonts),
  then Read the contact sheet. Choose the template whose layouts cover the outline's needs (chart, table,
  steps, image, `[avatar]` slots) and whose look fits the audience.
- **Visuals plan:** one row per visual (slide, type, tool, source data or screen). See
  `references/visuals.md` for the preference order.
- **Presenter plan:** avatar slides (3–5: opening, key turn, close), `n_videos`, narration language,
  and whether a portrait exists. Avatars also need the server's avatar provider set up.

## 4. CHECKPOINT (wait for the user's OK)
Show, compactly:
1. the brief: audience, goal, arc, length
2. the outline as a table: n, headline, visual, avatar
3. the template and why
4. the visuals plan
5. the presenter plan
6. the paid operations as **counts**: "1 generation (12 slides), 5 provider images (stock or AI,
   depending on the server's image provider), ≤3 slide re-layouts, 12 narrated slides, 4 avatar slides, 1 MP4"

Apply the user's edits. Their OK covers exactly this plan. Set `state.phase = "approved"`.

## 5. Visuals: make the masters
Make every planned visual as a **master** in `<run>/assets/masters/` (2×, uncropped). Slot sizes are
only known after generation. Charts and diagrams are local HTML/SVG rasterised with
`shoot.mjs --url file://…`. Product UI is captured with `shoot.mjs --path` (crop, `--mask` private
data, `--highlight` the feature). **Open every master with Read and check it.** Data that fits a
native chart or table stays as data for step 7, not as an image. Details: `references/visuals.md`.

## 6. Generate
Write `<run>/spec.json`, one markdown block per outline slide (title slide = block 1):
```json
{"content": "<brief: product, audience, goal>", "template": "<id>",
 "slides_markdown": ["# Headline\n- point\n- point\nLayout: title with large image", "..."],
 "instructions": "Audience: ... Tone: ... Keep headlines as written.",
 "include_title_slide": true, "include_table_of_contents": false,
 "n_images": 5, "n_videos": 4, "language": "English", "tone": "professional", "verbosity": "concise"}
```
```bash
python3 .claude/skills/slideshows-decks/scripts/deck.py generate --spec <run>/spec.json --wait --yes
```
`deck.py` appends the rule "use only numbers given in the slide markdown". Set `n_images` to the number
of slides in the visuals plan that carry an image (screenshots, diagrams, photos). The app picks image
layouts for that many slides and fills them from its image provider; step 7 replaces those images with
yours. Never use 0 when you have visuals: it swaps every image layout away and leaves them nowhere to go.
Record the presentation id in `state.json`.

## 7. Place and rewrite (this order, every round)
1. `deck.py pull <id> --out <run>/deck.json`. Check slides against `outline.json` **by index**.
2. **Layout swaps first.** For a slide whose layout can't carry its content:
   `deck.py slide-edit <id> <index> "<what layout and content it needs>" --yes`. The backend rewrites
   that slide entirely, and `deck.py` rebuilds its rendered ui from the new layout. If it prints that a
   presenter slot was lost, re-add it with `deck.py placeholder`. Then re-pull.
3. **Fit visuals.** Run `render_deck.mjs --file <run>/deck.json --out <run>/renders/round-0`, then
   `deck.py slots <run>/deck.json <run>/renders/round-0/report.json`. Fit each master to its slot box with
   `shoot.mjs --image <master> --fit <w>x<h> --scale 2 --frame browser --out <run>/assets/final/<name>.png`,
   then `deck.py upload` it.
4. **One batched patch** `<run>/patch-N.json`, `{"slides": [{"index": N, "content": {...}}]}`, holding
   image URLs, native chart/table data, and your rewrites of weak headlines and points (shapes:
   `references/api.md` §3). Then run `deck.py edit <id> <run>/patch-N.json`. **Lists merge item by item,
   so a patch keeps each list's item count.** To change a count (fewer bullets, more chart categories),
   write the slide's whole content and run `deck.py set-content <id> <index> <run>/content-<index>.json`
   instead. It replaces the content and rebuilds the slide from its layout.
5. **Re-pull.** Every patched slide now has a new id.

Never use slide ids from before an `edit`. Never `slide-edit` a slide after patching it in the same round.

## 8. Render and measure
```bash
node .claude/skills/slideshows-decks/scripts/render_deck.mjs <id> --out <run>/renders/round-N
```
Read `contact-sheet.png` and every slide `report.json` flags. Fix measured overflow now (shorter
text in the next patch). It's cheaper than a review round.

## 9. Assess (independent reviewer)
Fill `references/reviewer-prompt.md` (RUN_DIR, ROUND, RENDERS, OUTLINE, SOURCES, REPORT). Dispatch it as a
**fresh `general-purpose` subagent** that has none of your authoring context. It writes
`<run>/scorecard-N.json`. Don't grade your own slides. Then run:
```bash
python3 .claude/skills/slideshows-decks/scripts/deck.py gate <run>/scorecard-N.json <run>/renders/round-N/report.json
```

## 10. Fix loop
Gate fails → group the scorecard issues by `tool`:
- `slide-edit`: step 7.2
- `visual`: new or refitted master, step 7.3
- `edit`: rewrite in the next batched patch
- `notes`: fix in step 11

Unsourced claims are removed or replaced with sourced ones, never back-filled with a new "source".
Then re-render (step 8) and re-assess (step 9) as round N+1. Stop when the gate passes or after
**round 3**. Then carry the remaining issues into the report.

## 11. Finish (in this order; content is frozen from here)
```bash
python3 .claude/skills/slideshows-decks/scripts/deck.py notes <id> --regenerate
python3 .claude/skills/slideshows-decks/scripts/deck.py notes-set <id> <run>/notes.json
python3 .claude/skills/slideshows-decks/scripts/deck.py tts <id> --language en --yes --wait
python3 .claude/skills/slideshows-decks/scripts/deck.py portrait <id>
python3 .claude/skills/slideshows-decks/scripts/deck.py avatars <id> --yes --wait
python3 .claude/skills/slideshows-decks/scripts/deck.py video <id> --language en --avatars --subtitles soft --yes --wait
python3 .claude/skills/slideshows-decks/scripts/deck.py export <id> --as pptx --out <run>/exports/deck.pptx
python3 .claude/skills/slideshows-decks/scripts/deck.py export <id> --as pdf --out <run>/exports/deck.pdf
pdftoppm -r 50 -png <run>/exports/deck.pdf <run>/exports/pdf
```
- **Notes:** read every note against its slide's note intent. Rewrite weak ones into `notes.json`
  (`[{"slide_index": 0, "speaker_note": "..."}]`): spoken language, 40–90 words, no reading the slide aloud.
- **Narration and avatars:** after `tts`, **no content edits**. `deck.py edit` would delete that slide's
  audio and avatar. If a late fix is unavoidable, use `edit --yes`, then run `tts --slides <i> --yes`
  and `avatars --slides <i> --yes` again.
- **Avatar slots:** these come from `n_videos` at generation. `deck.py placeholder <id> <i>` is a fallback
  that drops a box bottom-right. Re-render after it and check `covers presenter`.
- **No portrait:** ask the user for one (`deck.py portrait <id> --set face.png`) or skip avatars and say so.
- **PDF spot-check:** compare the `pdftoppm` pages with the renders. The export uses a different renderer;
  report any slide that differs.
- **Waiting fails:** if a `--wait` loses contact, the task may still be running. Check it with
  `deck.py task <task_id> --wait`. Never re-run a paid command to recover; it would pay again.
- **MP4:** the finished `video` task's data holds the video's `url` (`/app_data/...`). Download it with
  `deck.py download <url> --out <run>/exports/deck.mp4`.

## 12. Report
Write `<run>/report.md` and give the user a short summary:
- the app link `<app>/p/<id>`
- the files: PPTX, PDF, MP4 and contact sheet, as full paths
- the final gate result and each slide's lowest score
- what changed each round
- the paid operations actually run
- anything unverified: no key, avatars skipped, PDF differences, issues left after round 3

## Edit mode (update or improve an existing deck)
1. Find the deck: `deck.py list --query "<title words>"`, then `deck.py show <id>`.
2. Copy it: `deck.py duplicate <id>`. Record `original_id` and the new id in `state.json`, and work only
   on the copy. **The copy has no narration, no avatar videos and no portrait.** Check the original's
   portrait (`deck.py portrait <original_id>`). Plan narration and avatars for every slide of the copy,
   and re-upload the portrait: `deck.py download <its url> --out <run>/portrait.png`, then
   `deck.py portrait <copy_id> --set <run>/portrait.png`.
3. Baseline: pull, render (`renders/round-0`), and run the reviewer (`scorecard-0.json`) on the copy.
4. Research only what the change needs. Add new facts to `sources.md`.
5. CHECKPOINT with a change plan: slides to rewrite, add (`deck.py clone-slide <id> <i> --after <j>`, then
   rewrite it) or drop (`deck.py drop-slide <id> <i>`), visuals to replace, and the paid counts, including
   narration and avatars for every slide. Warn that **hand edits** the user made in the app editor (moved or
   restyled elements) are lost on every slide you patch. Patch only the slides that need it, and have the
   reviewer compare each patched slide before and after.
6. Run steps 7–10 on the copy, then step 11: notes for the changed slides, narration and avatars for every
   slide (the copy starts with none), a fresh MP4, and exports.
7. The report has before and after contact sheets, and confirms the original is untouched
   (`deck.py show <original_id>` is unchanged).

**Imported PowerPoint decks** (`show` prints `source=pptx`) have no template layout, so this skill can't
change their slides: `edit`, `set-content` and `slide-edit` refuse them. Content changes happen in the app
editor. This skill can still write notes, narrate, add avatars, render the MP4 and export them. Never
rebuild an imported deck from a template.

## Common mistakes
| mistake | consequence | do instead |
|---|---|---|
| `edit` after `tts`/`avatars` | that slide's narration and avatar are deleted | finish content first (step 11 order) |
| reusing slide ids after `edit` | 404s, or editing the wrong slide | re-pull after every `edit` |
| `slide-edit` after direct patches | your rewrites are silently replaced | layout swaps first, then patch |
| keeping a number the generator invented | the hard gate fails, and the client gets a false claim | remove it or use a sourced number |
| leftover template sample text ("John Doe", "Pitch Deck") | looks unfinished | patch every field; the reviewer flags it |
| screenshots from `:5001` | the old UI, refused by `shoot.mjs` | `SLIDESHOWS_APP_URL` = the Vue app |
| full-window screenshots | private data, unreadable detail | crop to the feature, `--mask` the rest |
| publishing an Artifact for a chart | leaks the visual, wrong medium | local HTML/SVG + `shoot.mjs --url` |
| grading your own slides | self-approval | fresh reviewer subagent + `deck.py gate` |
| several `edit` calls per round | slower (full export each time), id churn | one batched patch per round |
| a patch that changes a list's item count | stale items stay or new ones are dropped | keep the count, or `set-content` |
| `n_images: 0` while you have visuals | image layouts are swapped away; nowhere to place them | `n_images` = image slides in the plan |
| re-running a paid command after a failed `--wait` | pays twice | `deck.py task <task_id> --wait` |
