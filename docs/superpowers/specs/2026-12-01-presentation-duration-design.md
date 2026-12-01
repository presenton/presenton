# Presentation duration and Advanced options (step 1)

Status: approved 2026-12-01.

## Intent
People with limited time think in minutes, not slides. Step 1 asks for a duration (of the exported video, or
the time available to present) and the app picks the slide count. It is a heuristic, not a guarantee.
Everything optional moves out of the way so step 1 stays simple.

## Goals / non-goals
- Visible, required **Duration** replaces "number of slides"; closed-by-default **Advanced options**.
- Slide limit raised from 50 to 100.
- Non-goals: exact video length, storing the duration in the backend, measuring and correcting after
  generation, any change to `servers/nextjs`.

## Approaches
- A: slide count only, at today's narration pace. Smallest.
- B (picked): A, plus longer narration per slide when the count would exceed the limit.
- C: backend stores the duration and sets per-slide word targets. Needs a migration.

**Decided 2026-12-01:** with the limit at 100 every preset fits at today's pace (1h = 63 slides), so B's longer
narration would only apply above about 95 minutes. Custom durations are capped at **95 minutes** and narration is
not changed.

## Design

### Step 1 layout (topic, content-only and template-only modes)
1. Topic composer.
2. Visible row: Language chip (unchanged), and a **Duration** radio row:
   Auto (preselected) · 5m · 10m · 15m · 30m · 45m · 1h · Custom (minutes, 1–95).
   Under it, the estimate: "About 16 slides" (Auto: "The outline decides").
3. Template picker (template-only mode: the existing note).
4. **Advanced options**, a collapsed section, closed on every visit: images count, tone, text per slide,
   title slide, table of contents, web search, animate, extra instructions. These replace the
   Length & media, Style and Extras chips.

"Required" means a value is always selected. Custom left empty blocks Next, with a footer blocker like the
other missing fields. Import mode (keeps the PowerPoint's slides) has no Duration and no Advanced section,
as today. The presenter video count stays on the Presenter step.

### Calculation (frontend, pure function)
`slides = clamp(round(minutes * 60 / 57.5), min, 100)`
- 57.5 s is the middle of the default narration length (45–70 s per slide).
- `min` is 3 with a table of contents (backend rule), otherwise 1.
- Presets: 5m 5, 10m 10, 15m 16, 30m 31, 45m 47, 1h 63.
- Auto sends `n_slides: null`, as today.
- "Other information": only the table of contents floor and the limit affect the result. Sparse slides
  (concise text, title, contents) get shorter narration, so decks tend to run under the target; text per slide
  is not factored in. The 57.5 s could later be calibrated from stored TTS `duration_seconds`.

The footer status and the outline step keep speaking in slides. A created deck's read-only chip keeps showing
the slide count, since the duration isn't stored.

### Draft
`options.duration` (`''` = Auto) replaces `options.slides`. A restored old draft falls back to Auto.

### Limit 50 → 100
- Backend: `MAX_NUMBER_OF_SLIDES` (smart decks share it via `MAX_SMART_SLIDE_COUNT`); `le=50` on
  `n_images` / `n_videos`.
- Frontend: `MAX_SLIDES` in `options.ts` and `useSlideMutations.ts`, the constant in `presenterAllocation.ts`;
  `MAX_OUTLINE_SLIDES` is already 100.
- PowerPoint reading: `MAX_TEMPLATE_PREVIEW_SLIDES` (and its tests), so imported decks get the same limit.
  This also lets a template import process twice as many slides, at higher cost.

## Checks
- Unit tests for the calculation, step 1 and draft restore; update `NewView.test.ts`, `options.test.ts`
  and the backend tests that assume 50. Italian and English strings.
- One real generation of 63+ slides: a single outline request that large is untested and could hit the
  model's output limit. Run it through note writing too: the editorial pass returns every note in one
  response, about double today's maximum at 100 slides.

## Left to the builder
Component split, exact wording, and how the collapsed section is built (existing UI primitives).
