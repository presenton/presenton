# Design: `slideshows-decks` skill — end-to-end deck generation, assessment and editing

## Context

Today Claude can design template layouts (`.claude/skills/slideshows-templates`), but nothing teaches it to
*produce a real presentation* through the Slideshows API: understand the subject, research it, build a
story, make focused visuals (UI screenshots, charts, diagrams), generate the deck from a template, then
look at every slide, grade it, and fix it in a loop — and do the same to edit an existing deck.
`slideshows-templates` explicitly excludes this ("Not for generating a presentation's content").

Goal: a project skill that turns a request like *"a commercial presentation about Slideshows"* into a
professional, verified deck plus exports, speaker notes and avatar narration/MP4 — using every installed
skill that helps (dataviz, artifact-diagramming, chrome-browser, deep-research, pdf/docx/xlsx/pptx,
slideshows-templates' renderer).

## Decisions (from the Q&A, 2026-11-29)

| Topic | Decision |
|---|---|
| Purpose | Real decks to use. The finished deck is what matters; Claude fixes by any allowed API path. |
| Authorship | Hybrid: Claude writes a detailed per-slide outline → app LLM generates → Claude grades and rewrites only weak slides directly. |
| Checkpoint | One gate: brief + outline + template + visuals plan + presenter plan + cost estimate. After OK: autonomous, max 3 fix rounds. |
| Deliverables | Deck in app, verification report (scorecard), PPTX + PDF, speaker notes, avatar narration + MP4. |
| Screenshots | User's own account as-is → crop tight to the feature; mask/blur anything private (other deck titles, names, emails). |
| Research | Web (WebSearch / deep-research) + user files/URLs + repo. Every number/claim traced to a source in `sources.md`. |
| Layouts | Existing layouts only. Never create or modify templates from this skill. |
| Editing | Duplicate first (`POST /presentation/{id}/duplicate`), work on the copy; original untouched. |
| Build approach | Playbook + toolkit (SKILL.md loop, references, scripts, resumable run folder). |
| Grader | Independent reviewer subagent (fresh context) scores rendered slides vs rubric + sources. |
| Name (my call) | `slideshows-decks` (sibling of `slideshows-templates`). |

Project constraints that apply: templates only, never Smart (`generation_mode: smart`, `/generate/smart*`,
`slide/edit-html`); no `servers/nextjs` changes; no app-code changes from the skill; hosted only (no
Electron); API key only from `$PRESENTON_API_KEY`, never written to files.

## Skill layout (new files)

```
.claude/skills/slideshows-decks/
  SKILL.md                 trigger description + the phased loop + gates + report contract
  references/
    api.md                 endpoint map, request shapes, pitfalls, costs per call
    rubric.md              per-slide + deck-level scoring, pass thresholds
    visuals.md             visual-type → skill/tool decision table, ImageMagick recipes, slot sizing
    narratives.md          story arcs: commercial/sales, investor pitch, product tour, report/update, training
    research.md            subject recognition; repo recon recipe; web/file research; sources.md format
    reviewer-prompt.md     prompt for the independent grader subagent (inputs, output JSON schema)
  scripts/
    deck.py                stdlib REST client (mirrors slideshows-templates/scripts/api.py style)
    render_deck.mjs        render each slide's stored `ui` with the app renderer → PNG + measured issues
    shoot.mjs              Playwright UI screenshot: crop, mask, highlight, frame, scale
  evals/
    commercial-slideshows/   (case.yaml, prompt.md, graders/*.md — same format as slideshows-templates/evals)
    market-overview-web/
    update-existing-deck/
```

Per-run state lives in a **durable** run folder (default `.claude/skills/slideshows-decks-workspace/runs/<slug>/`,
gitignored, following the `slideshows-templates-workspace/` precedent; or a folder the user names):
`brief.md, sources.md, outline.json, spec.json, assets/{masters,final}/, renders/round-N/, scorecard-N.json,
exports/ (pptx, pdf, mp4), report.md, state.json` so a run can resume in a later session (`state.json` holds
presentation id, phase, task ids, current slide ids). Only throwaway intermediates go in the scratchpad.

## The loop (SKILL.md)

**0. Setup** — `deck.py whoami` (key + stack on :5001). No key → say how to create one
(Settings → API keys, `export PRESENTON_API_KEY=…`) and stop. Create run folder.

**1. Understand the request** — subject, audience, goal/CTA, deck type (narratives.md), language, length,
tone. Decide subject kind: *this repo/product*, *a codebase elsewhere*, *a topic* (web), *user documents*.

**2. Research** (research.md)
- Repo/product: README, VISION.md, CLAUDE.md, docs/, memory-free code recon (routes, views, endpoints,
  feature flags, templates) → feature inventory; detect UI (router/views) → list screens worth capturing;
  pick 3–5 highlights and differentiators.
- Topic/market: WebSearch (standard first), `deep-research` skill for broad multi-source topics; URLs via
  web-fetch agent.
- User files: `pdf`/`docx`/`xlsx`/`pptx` skills to extract text, tables, numbers.
- Output `sources.md`: every fact/number with source (file:line or URL) — the grader checks against it.

**3. Story, outline, template, visuals, presenter**
- Pick narrative arc; write `outline.json`: per slide — headline that states the takeaway, 2–4 supporting
  points, evidence/source ids, intended visual (type + source), layout need (e.g. "chart + KPIs"),
  speaker-note intent.
- Template choice: `deck.py templates` + `deck.py layouts <t>` (ids + descriptions); render candidate
  templates' contact sheets with `slideshows-templates/scripts/render_layouts.mjs --variants sample` and
  look at them; choose the template whose existing layouts cover the outline's needs. Adapt the outline to
  existing layouts (no new layouts).
- Visuals plan (visuals.md): one row per visual — type, tool, target slide, slot size/aspect, cost.
- Presenter plan: `n_videos` (so avatar layouts with a designed slot get picked), which slides, portrait
  availability, voice/language.

**4. CHECKPOINT** — show brief, outline (slide table), template + why, visuals plan, presenter plan, and a
cost estimate as **counts of paid operations** (generations, AI images, TTS slides, avatar slides, MP4
renders) — no dollar figures. Wait for OK / edits.

**5. Produce visual masters** (before generation; final layouts aren't known yet)
- Preference order: native layout elements (`chart`, `table`, `infographic` content fields — editable)
  → generated graphics (follow the `dataviz` / `artifact-diagramming` *guidance*; write local HTML/SVG and
  rasterise with Playwright — never publish an Artifact for a slide visual) → focused UI screenshots
  (`shoot.mjs`; `chrome-browser` skill as fallback) → stock (`/images/search`) → AI images
  (`/images/generate`, only if approved). Fallbacks when a skill is missing: native chart instead of
  dataviz, Playwright instead of chrome-browser.
- Produce **high-res masters** only (uncropped screenshots at 2×, charts/SVGs at generous size) into
  `assets/masters/`. Cropping/fitting happens in step 7, once the real slot boxes are known.

**6. Generate** — `deck.py generate --spec spec.json --wait`: `POST /api/v1/ppt/presentation/generate/async`
with `content` (brief), `slides_markdown` (one markdown block per outline slide, carrying headline +
points + numbers + layout hint), `instructions` (audience, tone, style rules, and **"use only numbers given
in the slide markdown; never invent metrics"**), `template`, `n_images`, `n_videos`, `tone`, `verbosity`,
`language`, explicit `include_title_slide` / `include_table_of_contents` (outline slide 1 = title slide),
`export_as: pptx`; poll `/api/v1/async-tasks/status/{id}`.

**7. Place & rewrite** — `deck.py pull <id>` → check slides against the outline **by index** before patching.
Order matters:
1. **Layout swaps first**: wrong layout → `deck.py slide-edit <slide_id> "<prompt>"` (`POST /slide/edit`;
   the backend LLM rewrites the slide's content and may fetch new images — costs credits, and overwrites
   any earlier direct edits on that slide). Re-pull.
2. **Fit visuals**: read each slide's actual image-slot box from its `ui`, crop/fit/frame the master to
   it (ImageMagick: rounded corners, shadow, browser frame, callout rings, blur masks) → `assets/final/`
   → `deck.py upload` → URL usable as `image_url`.
3. **Direct rewrites + images + chart data in ONE batched call** per round: `deck.py edit <id> patch.json`
   → `POST /presentation/edit` (deep-merges `content` per index, re-hydrates template `ui`). It deletes and
   re-inserts each patched slide (**new slide ids**) and runs a full export on every call — so batch, then
   **re-pull** before using any slide id again.
Never use `PATCH /slide_update` for content (it stores `ui` verbatim, no re-hydration).

**8. Render & measure** — `render_deck.mjs <presentation_id> --out renders/round-N`: per-slide PNG,
contact sheet, `report.json` with measured overflow / off-stage text / broken images / text over presenter.
Claude reads the contact sheet and suspicious slides.

**9. Assess** — dispatch the independent reviewer subagent with `reviewer-prompt.md`, the renders,
`outline.json`, `sources.md`, `rubric.md`, the measured report → `scorecard-N.json` (per slide 1–5 on:
message/headline, accuracy vs sources, density & legibility, visual relevance & quality, layout fit,
consistency; deck-level: narrative arc, audience fit, CTA, pacing, redundancy; concrete fix per issue).
**Hard gate:** any number or factual claim on a slide (text, chart data, table) that isn't in `sources.md`
fails that slide regardless of its other scores.

**10. Fix loop** — apply fixes in the step-7 order (layout swaps → re-pull → one batched `/edit` → re-pull),
re-render, re-assess. Stop when no slide fails the hard gate, every slide ≥ 4 on all dimensions,
deck-level ≥ 4, and 0 measured issues — or after 3 rounds (report what's still weak).

**11. Finish**
- Speaker notes: `POST /presentation/{id}/speaker-notes`, Claude reviews against outline intent and
  rewrites weak ones (`PUT /presentation/{id}/speaker-notes`).
- Narration: `POST /presentation/{id}/speaker-notes/tts/async` → poll.
- Avatar: rely on the slots chosen via `n_videos` at generation. `POST /{id}/videos/{i}/placeholder` is a
  fallback only (it drops a bottom-right box that can cover content) — after using it, re-render and
  re-check "text over presenter". Portrait check (`GET/PUT /{id}/videos/portrait`), then
  `POST /{id}/videos/generate` → poll (OpenRouter credits).
- MP4: `POST /{id}/video-export/async` → poll.
- Exports: `POST /presentation/{id}/export` pptx and pdf; `pdftoppm` the PDF and spot-check against
  the renders (catches export-renderer differences).

**12. Report** (`report.md` + chat summary): app link (`/p/<id>`), file paths (PPTX, PDF, MP4, contact
sheet), final scorecard summary, fixes made per round, sources, costs incurred, anything unverified.

### Edit / update mode
Find the deck (`deck.py list` / by title or id) → `deck.py duplicate <id>` → pull + render + assess the
baseline → research only what the change needs → change plan at the CHECKPOINT (slides to rewrite / add /
drop, visuals to replace) → apply (step 7) → steps 8–10 → regenerate notes/TTS/avatars only for changed
slides (the backend skips up-to-date avatars) → report with before/after contact sheets.
Imported PowerPoint decks (`source = "pptx"`): `/slide/edit` and `/prepare` are rejected
(`ensure_not_imported`); use content edits only, never rebuild from a template.

## Scripts

**`deck.py`** (stdlib; `$PRESENTON_API_KEY`, `$PRESENTON_BASE_URL` default `http://localhost:5001`; copy the
`request()` helper pattern from `.claude/skills/slideshows-templates/scripts/api.py`). Subcommands:
`whoami, templates, layouts <t>, list, show <id>, pull <id> [--out], generate --spec F [--wait],
task <id> [--wait], duplicate <id>, edit <id> <patch.json>, slide-edit <slide_id> "<prompt>",
upload <file>, images-search, image-generate, notes <id> [--regenerate], notes-set <id> <F>,
tts <id> [--wait], placeholder <id> <i>, portrait <id> [--set F], avatars <id> [--wait],
video <id> [--wait], export <id> --as pptx|pdf, download <path> --out F`.
Costly calls print what they spend before running.

**`render_deck.mjs`** — reuse the proven pipeline from
`.claude/skills/slideshows-templates/scripts/render_layouts.mjs`: Vite SSR of
`frontend/src/render/legacy/lib/template-v2-json-to-html.ts`, Playwright Chromium from
`frontend/node_modules`, local asset serving with Bearer fallthrough, and its text-ink measurement
block. Input: presentation id (fetched via API) or a pulled JSON; renders each slide's hydrated `ui` with
the presentation's theme/fonts. Keep the two skills independent (copy, don't import across skills).

**`shoot.mjs`** — Playwright Chromium; `setExtraHTTPHeaders({Authorization: Bearer …})` on the app origin;
`--path /p/<id>` (or any route), `--viewport`, `--selector`/`--clip`, `--mask sel,…` (blur),
`--highlight sel` (callout ring), `--hide sel,…`, `--frame browser|rounded|none`, `--scale 2`,
`--fit WxH` (target slot aspect). Fallback when headless auth fails: `chrome-browser` skill in the user's
logged-in Chrome.

## Other edits
- `.claude/skills/slideshows-templates/SKILL.md` description: replace "that's the normal app flow" with a
  pointer to `slideshows-decks`.
- `CLAUDE.md`: one line under Frontend/tools naming the two skills.
- Memory: add `slideshows-decks-skill.md` + MEMORY.md pointer.
- Spec copy of this design at `docs/superpowers/specs/2026-11-29-slideshows-decks-skill-design.md`.

## Build process
1. After approval, invoke `superpowers:writing-plans` to turn this design into the task-by-task plan.
2. Implement with `superpowers:writing-skills` (and `skill-creator` for evals/description tuning). Scripts
   first, each proven against the running stack; then SKILL.md + references; then evals.
3. Add `.claude/skills/slideshows-decks-workspace/` to `.gitignore`. Commit only when asked.

## Build-time checks (must confirm before relying on them)
1. An `/images/upload` URL written as `image_url` through `/presentation/edit` renders in the slide.
2. Native `chart` content fields (categories/series) are writable via `/presentation/edit`.
3. The Vue SPA works headless with only the Bearer header (route guard `/auth/me`); else document the
   `chrome-browser` fallback.
4. `render_deck.mjs` output matches the in-app view and the PDF export (`pdftoppm`) closely enough.
5. `/presentation/edit` behaviour on imported (`pptx`) decks.
6. `slides_markdown` keeps one slide per block and honours `n_images`/`n_videos` and the template.
7. What happens to speaker notes, TTS audio, avatar videos and animation plans of a slide that
   `/presentation/edit` recreates with a new id (edit mode's "regenerate only changed slides" depends on it).

## Verification
- Script smoke tests: `deck.py whoami/templates/layouts/list/show` against :5001; `render_deck.mjs` on an
  existing deck (compare with `/p/<id>` in the app and its PDF export); `shoot.mjs` on `/` and `/p/<id>`
  with a crop + mask + frame, open the PNGs.
- Acceptance run (costs credits; with the user's key): *"commercial presentation about Slideshows"* end to
  end — checkpoint shown, deck generated, ≥1 UI screenshot + ≥1 chart/diagram placed, renders with 0
  measured issues, reviewer scorecard ≥ 4, PPTX/PDF/notes/TTS/avatar/MP4 produced, report written.
- Edit run: duplicate that deck, "update the pricing/features slide", verify original untouched and the
  copy re-verified.
- Evals (opt-in — each case is a real generation, and skill-creator comparisons double it): run with
  `n_videos: 0` and no MP4 unless the user asks; record results in `slideshows-decks-workspace/`.
