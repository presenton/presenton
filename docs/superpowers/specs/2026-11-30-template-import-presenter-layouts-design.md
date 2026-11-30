# Presenter layouts on PowerPoint template import — design

Date: 2026-11-30
Status: draft, awaiting approval

## Intent

When a user turns a `.pptx` into a template (Templates → Import, `useTemplateImport`, backend task
`template.create`), the result today has **no avatar layouts**. A narrated deck built on it then gets
the presenter bolted into a free corner (`presenter_slot_fits` / `ensure_video_placeholder`), which looks
pasted on. The presenter avatar is the product's flagship (see memory *avatar-is-flagship*), so every
imported template should ship with real, designed presenter layouts that look like the user's own deck.

The import gets an option, **on by default**, "Add presenter slides". When on, in-app AI agents add a
set of extra layouts with a 9:16 avatar slot, built in the imported template's own colours, fonts,
backgrounds and shapes. The agents follow the same loop as the `slideshows-decks` skill: plan → draft →
check → render → independent review → fix (bounded) → keep or drop.

## Goals

- An imported template gets `K = clamp(round(0.2 × N), 3, 10)` presenter layouts, where `N` is the
  number of imported slides (`len(slide_image_urls)`). 8 slides → 3, 30 → 6, 60+ → 10.
- The layouts look native to the template (same palette, fonts, background treatment, shapes) and are
  varied (different archetypes and slot positions), so a deck doesn't repeat one presenter slide.
- Every kept layout meets the avatar-slot contract (`.claude/skills/slideshows-templates/references/avatar-placeholder.md`)
  and passed a visual review.
- Deck generation picks them up with no further change (`has_video` is derived from
  `find_video_placeholder` at generation time).

## Non-goals

- Adding presenter layouts to templates that already exist (a later "Add presenter layouts" action
  on the template page could reuse the same pipeline; not now).
- Bundled templates (they already have `_pvNN` layouts).
- The "From PowerPoint" *presentation* import (`/presentation/import`): it doesn't produce a template.
- Smart / HTML presentations (out of scope project-wide).
- Claude Code subagents: the "agents" here are server-side LLM calls with the app's configured
  provider, so every user gets them.

## Anti-goals (fail even if it "works")

- **The presenter phase breaks or blocks the import.** Any failure in it (LLM, render, timeout,
  invalid output) must still leave the imported template saved and usable.
- Presenter layouts that look generic or off-brand (a default-looking layout dropped into a corporate
  template). Better to keep fewer layouts than ugly ones.
- Text or editable content over the presenter's face, or an empty slot that looks like a hole.
- Changing or regenerating the layouts imported from the user's slides.

## Constraints found in the code

- `template.create` builds `layouts` index-aligned with `raw_layouts.layouts` and
  `assets.slide_image_urls`; `assets.layout_indexes` maps layouts → raw indexes and
  `_merge_template_layout_items` (single-layout regenerate/patch) relies on it. Presenter layouts have
  no source slide, so they need indexes `≥ N` recorded in `layout_indexes`, and the per-slide
  regenerate path must never try to regenerate them from a raw layout.
- Rendering: `EXPORT_TASK_SERVICE.render_jsons_to_images` (batch) and `PreviewSlideTool`
  (`templates/v2/tools.py`, an LLM tool that renders a candidate `SlideLayout` to a 1280×720 image)
  already exist and use the Node export engine (Puppeteer). The export engine is serialized by a lock
  (`_run_task_locked`), so renders are a shared bottleneck.
- Prompted layout generation exists: `generate_prompted_slide_layout` (`templates/v2/generation.py`),
  with template context (`_prompted_layout_context`), fonts and merged components.
- A deterministic "derive an avatar layout from an image layout" implementation exists in
  `scripts/template_video_layouts/derive.py` + `style.py` (used to build the bundled `_pvNN`
  layouts). It lives outside `servers/fastapi`, so it is not importable in the API container.
- The avatar contract checks live in the skill's `validate_layout.py` (not shipped in the API image).
- The template import progress UI (`ImportProgressStep.vue`) shows one tile per slide from
  `task.data.slide_layout_statuses`.

## Approaches considered

| | Approach | Trade-off |
|---|---|---|
| A | Port `derive.py`: swap each picked image layout's content picture for the slot, small LLM pick | Fast, cheap, most faithful; fails on templates with few/no photo layouts, low variety |
| B | Agents (planner, designer, fixer) + deterministic contract check, no visual review | Works on any template; ugly-but-valid layouts slip through |
| **C (chosen)** | **B + render + independent vision reviewer + bounded fix loop, with A as the first draft where possible** | Best quality and closest to the `slideshows-decks` harness; slowest (~1–3 extra minutes) and costliest |

The user picked C with A as the seed ("what you recommended", 2026-11-30).

## User-facing behaviour

### Review step (`ImportReviewStep.vue`)

Below the description field, a switch, on by default:

```
[●] Add presenter slides
    We'll design 3 extra layouts with a slot for your
    presenter avatar, in this template's style.
```

The count in the helper text is `K` computed from the slide count shown on the page. The choice is
sent with the create request.

### Progress step (`ImportProgressStep.vue`)

After the per-slide tiles finish, a second phase appears:

- Stage line: "Designing presenter slides (2 of 3)".
- `K` extra tiles after the slide tiles, each showing a presenter silhouette placeholder with a
  shimmer, replaced by the rendered preview once that layout is kept; a dropped layout's tile fades
  out.
- The bar covers both phases (slides weigh more; the presenter phase is the tail).

### Done

The template opens as today. If fewer than `K` presenter layouts were kept, or the phase failed
entirely, a non-blocking notice on the template page (or a toast) says e.g. "2 of 3 presenter
slides were added" / "Presenter slides couldn't be added this time". No error state, no retry prompt.

## Backend design

### Request and task

- `CreateTemplateRequest.presenter_layouts: bool = True`. Stored in the task payload, so a retried
  import repeats the user's choice. Default `True` for API/MCP callers too.
- Order inside `_create_template_with_task_progress`: per-slide layouts → merged components + theme
  → build the `TemplateV2` in memory → **presenter phase** → persist the template **once**, with the
  kept presenter layouts appended. The phase is wrapped in its own `asyncio.wait_for(budget)` +
  catch-all: any failure or timeout keeps what already passed (possibly nothing) and the template is
  saved. The task stays `PENDING` through the phase and ends `COMPLETED` in every phase outcome.
- Why persist once and not before the phase: the template doesn't appear in the Templates list
  until it's complete, so no one can edit, delete or generate from it while the phase writes. A
  restart mid-phase then behaves exactly like a restart mid-import today:
  `fail_interrupted_async_tasks` marks the task `ERROR`, no template exists, and
  `retry_create_template` re-runs the whole import (no 409). Startup recovery and retry need no change.
- `task.data.presenter` progress: `{status: "pending"|"running"|"done"|"skipped"|"failed", total: K,
  done, kept, layouts: [{status: "pending"|"kept"|"dropped", preview_url?}]}`.

### Pipeline (new package `servers/fastapi/services/template_presenter/`)

1. **Style digest** (deterministic). Port `style.py` into the package: palette, fonts, background
   treatment, accent shapes, text colours from the generated layouts + theme.
2. **Planner agent** (one structured vision call). Input: compact summaries of the generated layouts
   (id, description, component kinds, bounding boxes), up to 6 original slide images, the style
   digest, `K`. Output: `K` briefs, each `{archetype, style_source_layout_id, slot_side
   (left|right|center), content_outline, derive_from_layout_id | null}`. Archetypes drawn from:
   title, content + points, section break, closing / thank-you, quote, steps/process, cards band.
   Rules: cover title, content, section, closing first; vary slot sides; set `derive_from_layout_id`
   only for a layout with a replaceable content photo big enough for a 9:16 slot.
3. **Draft**, per brief, in parallel (bounded by `MAX_PARALLEL_SLIDE_LAYOUTS`):
   - with `derive_from_layout_id`: the ported `derive.py` produces the draft (no LLM);
   - otherwise the **designer agent**: a prompted-layout call (built on
     `generate_prompted_slide_layout`'s context) whose prompt carries the brief, the avatar contract,
     the source layout's JSON as the style reference, the style digest, and `PreviewSlideTool`
     (≤ 2 previews).
4. **Contract check** (deterministic, ported from the skill's `validate_layout.py` avatar checks):
   `SlideLayout` validates; exactly one `video_placeholder` image in its own component with id
   `video_placeholder`; element shape per the contract; 9:16 and ≥ 200 px; description contains
   "presenter avatar video"; a backdrop component sits before the slot; no content component overlaps
   the slot by > 15%; everything within the 1280×720 stage; fonts are template fonts. Failures go
   straight to the fixer, without a render.
5. **Render** the candidate twice in one `render_jsons_to_images` call: empty slot and with the
   presenter silhouette (copy `frontend/public/presenter-silhouette.png` into backend static).
6. **Reviewer agent** (a fresh vision call, not the designer's conversation). Input: both renders,
   2–3 original slide images (the style source first), the brief. Output: `{pass: bool, issues:
   [{kind, detail}]}` against a fixed rubric: style match, the empty state looks designed, no text on
   the presenter's face (top ~60% of the slot), no overflow/clipping, legibility/contrast, matches
   the brief's archetype.
7. **Fix loop**: on a check or review failure, the designer agent gets the issues and the current
   layout and returns a revision. At most 2 fix rounds (3 attempts in total) per layout, then the
   layout is dropped.
8. **Keep**: unique ids `<archetype>_presenter_NN`; append to `layouts`; extend
   `assets.layout_indexes` with `N…N+kept−1`; record `assets.presenter_layout_ids` (the ids) and
   `assets.presenter_previews` (the silhouette renders, used by the progress tiles).

### Budgets and failure handling

- Whole-phase time budget (default 6 min, env-configurable). On timeout, keep what already passed.
- Any exception in the phase is logged and recorded in `task.data.presenter` (`failed`), never
  raised out of the task.
- `presenter_layouts: false` → phase `skipped`, no LLM calls.

### Template editing afterwards

- Presenter layouts appear in the template editor like any other layout and can be edited or deleted.
- The per-slide "regenerate from the source slide" path skips layouts whose index ≥ the raw layout
  count, and doesn't offer that action for them.

## Testing

- Unit (backend): `K` formula; contract checker (every rule, pass and fail cases); the `derive` port
  against the bundled `_pvNN` fixtures; the pipeline with mocked LLM + render: all pass, one dropped
  after 3 attempts, render failure, planner failure, timeout. In every case the template is saved and
  the task is `COMPLETED`; `layout_indexes` stays consistent and a later single-layout patch still works.
- Unit (frontend): switch default on, count text, payload flag; progress tiles for the second phase;
  the partial/failed notice.
- e2e (mocked): import with the switch on and off.
- Manual: import 2–3 real decks (photo-heavy, text-only corporate, dark theme), and check the
  layouts with the `slideshows-templates` renderer (`render_layouts.mjs --variants sample,avatar`).

## My calls (check these)

- Minimum of 3 presenter layouts even for tiny decks; `round` (not `ceil`) for 20%.
- API default `presenter_layouts = true` for API/MCP callers too.
- The template is saved once, after the presenter phase. The phase's own timeout + catch-all is what
  keeps the import's success independent of it. A restart mid-phase costs a full retry, the same as
  a restart mid-import today.
- A layout that fails 3 attempts is dropped silently (with a notice), not kept with warnings.
- No re-run of `merge_similar_components` after adding presenter layouts.
- Up to 6 original slide images go to the planner, and 2–3 to each review.

## Left to the builder

- Prompt wording for planner, designer, fixer, reviewer (they must embed the avatar contract and the
  rubric above).
- Exactly where the shared helpers (style digest, derive, contract check) live inside
  `services/template_presenter/`, and whether the skill's `validate_layout.py` later imports them.
- Progress bar weighting between the two phases.
- i18n strings (en + it).
