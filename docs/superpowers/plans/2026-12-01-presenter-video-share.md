# Presenter Video Share Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** "How many slides with a presenter video?" offers Auto · None · 30% · 50% · 80% · All · exactly n, and a share becomes a count from the deck's real slides.

**Architecture:** The browser remembers a share per deck and turns it into a count when slides are first generated; `/prepare` accepts that count and stores it in `presentation.n_videos`, so everything downstream is unchanged. An import knows its slide count, so it resolves the share before importing. No migration.

**Tech Stack:** FastAPI, Vue 3, vue-i18n, Vitest, pytest.

**Spec:** `docs/superpowers/specs/2026-12-01-presenter-video-share-design.md`

## Global Constraints

- **Changed during implementation:** no Auto, no None; choices 10/30/50/80/All/exact, default 50%. See the spec's note.

- `options.videos` is `''` (Auto), `'0'` (None), `'30%'`, `'50%'`, `'80%'`, `'100%'` (All) or digits (exact). The 1, 3, 5 presets are removed.
- count = share × base, halves up, at least 1, at most base. 30% of 16 = 5.
- The share is used only while the deck has no slides. Regenerate stays as it is today. Nothing clears the share.
- No database migration. Do not touch `servers/nextjs`, the images count, the one-shot generate API or MCP behaviour.
- Without a photo the field stays locked on None.
- Italian and English strings for everything new.

## Review Focus

- The first `/prepare` fails: the retry still sends the count (Task 3).
- localStorage unavailable or holding junk: generation still works, as Auto (Tasks 2, 3).
- A share kept in the draft with an exact-number input beside it: the input stays empty, never "30" (Task 2).
- Import with All: no original slide is left out because it sits next to an inserted presenter slide (Task 4).
- Picking voice only after a share: nothing is remembered and `n_videos` is 0 (Task 3).

---

### Task 1: `/prepare` accepts `n_videos`

**Files:**
- Modify: `servers/fastapi/api/v1/ppt/endpoints/presentation.py` (`prepare_presentation`, ~line 3216)
- Regenerate: `servers/fastapi/openai_spec.json`, `frontend/src/api/schema.d.ts`
- Modify: `frontend/src/api/outlines.ts` (`preparePresentation`)
- Test: `servers/fastapi/tests/integration/test_presentation_generation_flow.py`

**Interfaces:**
- Produces: `POST /api/v1/ppt/presentation/prepare` body gains `n_videos?: number | null`; `preparePresentation` body type gains the same.

- [ ] **Step 1: Write failing tests**, next to `test_prepare_presentation_clears_stale_language_for_reviewed_outlines`, reusing its setup:
  - `test_prepare_presentation_stores_video_count`: stored `n_videos=None`, call with `n_videos=2` → `presentation.n_videos == 2`, and the mocked `generate_presentation_structure` was awaited with `n_videos=2`.
  - `test_prepare_presentation_keeps_video_count_when_omitted`: stored `n_videos=3`, no argument → still 3.
  - `test_prepare_presentation_rejects_bad_video_count`: `-1` and `MAX_NUMBER_OF_SLIDES + 1` → `HTTPException` with `status_code == 400`.
- [ ] **Step 2:** `cd servers/fastapi && .venv/bin/python -m pytest tests/integration/test_presentation_generation_flow.py -k video_count -v` → FAIL (unexpected argument).
- [ ] **Step 3: Implement.** Add `n_videos: Annotated[Optional[int], Body()] = None` **after** `sql_session` (an existing test passes `sql_session` positionally). Validate 0..`MAX_NUMBER_OF_SLIDES` with the message used by create. When not None, assign `presentation.n_videos` before the layouts are chosen. Add `n_videos?: number | null` to `preparePresentation`'s body type.
- [ ] **Step 4:** Rerun step 2 → PASS; also run `tests/unit/test_pptx_import_guards.py` → PASS.
- [ ] **Step 5:** `cd servers/fastapi && .venv/bin/python scripts/generate_openapi_spec.py && cd ../../frontend && npm run gen:api`; `git diff --stat` shows only the prepare body changing in both files.
- [ ] **Step 6: Commit** (include the spec and this plan): `feat(api): let prepare set the presenter video count`

### Task 2: Share choices, helpers and notes

**Files:**
- Modify: `frontend/src/components/create/options.ts`, `GenerationOptions.vue`, `setupSummary.ts`
- Modify: `frontend/src/i18n/locales/{en,it}/create.json`
- Test: `frontend/tests/unit/create/options.test.ts`, `GenerationOptions.test.ts`, `NewPresenterStep.test.ts`

**Interfaces (in `options.ts`):**
- `isVideoShare(value: string): boolean` — true only for `'30%' | '50%' | '80%' | '100%'`
- `shareCount(share: string, base: number): number` — `base <= 0 ? 0 : min(base, max(1, round-half-up(base * pct / 100)))`
- `rememberVideoShare(deckId: string, share: string): void` and `rememberedVideoShare(deckId: string): string | null` — localStorage key `slideshows.videoShare.<deckId>`, errors swallowed, non-share values read as null
- `VIDEO_PRESETS`: `''`, `'0'`, `'30%'`, `'50%'`, `'80%'`, `{ value: '100%', label: t('create.options.all') }`

- [ ] **Step 1: Write failing tests.**
  - `shareCount`: `('30%',16)=5`, `('50%',5)=3`, `('80%',10)=8`, `('30%',1)=1`, `('100%',12)=12`, `('50%',0)=0`.
  - `rememberedVideoShare`: round-trips `'50%'`; returns null for a stored `'abc'`, a missing key, and when `localStorage.getItem` throws; `rememberVideoShare` does not throw when `setItem` throws.
  - `GenerationOptions`: radios are `['Auto','None','30%','50%','80%','All']`, also with `maxVideos: 4`; clicking `30%` emits `videos: '30%'`; with `videos: '30%'` the `#opt-videos` value is `''`. Update the old assertions on `'1'`/`'3'`.
  - `presenterNote(true,'30%')` is `About 30% of the slides get a presenter video, counted when the slides are generated`; `presenterNote(true,'100%')` is `Every slide except the table of contents gets a presenter video`.
  - `importPresenterNote(true,'30%',16)` starts with `5 presenter videos`; `importPresenterNote(true,'100%',16)` is `Every one of your slides gets a presenter, plus new presenter slides in your style. Designing takes a few minutes.`
- [ ] **Step 2:** `cd frontend && npx vitest run tests/unit/create` → the new tests FAIL.
- [ ] **Step 3: Implement.** In `GenerationOptions.vue`, share presets are never filtered by `maxVideos`, and the exact input shows `''` (no accent border) when a share is picked. New keys: `create.options.all` (`All` / `Tutte`), `create.summary.presenterShare`, `presenterShareAll`, `importPresenterAll`, with Italian equivalents.
- [ ] **Step 4:** Rerun step 2 → PASS apart from `NewView.test.ts` cases that click the old presets (Task 3).
- [ ] **Step 5: Commit** `feat(new): offer presenter videos as a share of the deck`

### Task 3: Create remembers the share, Generate counts it

**Files:**
- Modify: `frontend/src/views/NewView.vue` (`submit`, the create call ~line 395)
- Modify: `frontend/src/components/create/steps/OutlineStep.vue` (`generate`)
- Test: `frontend/tests/unit/create/NewView.test.ts`, `OutlineStep.test.ts`

**Interfaces:**
- Consumes: `isVideoShare`, `shareCount`, `rememberVideoShare`, `rememberedVideoShare`; `preparePresentation({ ..., n_videos })`.

- [ ] **Step 1: Write failing tests.**
  - NewView: chip `30%` with a photo → `createPresentation` gets `n_videos: null` and `rememberedVideoShare(id) === '30%'`; update the chip/typed table (typed `3` → 3); voice only after picking `30%` → `n_videos: 0`, nothing remembered.
  - OutlineStep: remembered `'50%'`, items A, B, C → `preparePresentation` gets `n_videos: 2`; regenerating a deck that has slides sends no `n_videos` even with a remembered share; after a rejected first prepare the retry sends 2 again; nothing remembered, junk stored, or `getItem` throwing → the call has no `n_videos`.
- [ ] **Step 2:** `npx vitest run tests/unit/create/NewView.test.ts tests/unit/create/OutlineStep.test.ts` → FAIL.
- [ ] **Step 3: Implement.** Create path: if the effective videos value is a share, send `n_videos: null` and remember it once `created.id` exists; otherwise as today. Outline step: base is the number of outline items. Send `n_videos` only when `props.presentation.slides` is empty.
- [ ] **Step 4:** Rerun step 2 → PASS.
- [ ] **Step 5: Commit** `feat(create): count a presenter share when slides are generated`

### Task 4: Imported PowerPoint

**Files:**
- Modify: `frontend/src/views/NewView.vue` (`submitImport`), `frontend/src/lib/presenterAllocation.ts`
- Test: `frontend/tests/unit/create/NewView.test.ts` and the existing `allocatePresenters` tests

**Interfaces:**
- `allocatePresenters(n, slideCount, kept, everySlide = false)`: with `everySlide`, `take` is as for `n = slideCount` and `corners = slideCount`.

- [ ] **Step 1: Write failing tests.**
  - `allocatePresenters(10, 10, [a, b], true)` → `take` has 2, `corners === 10`.
  - NewView import, 12-slide deck: `30%` → exact-count behaviour with 4 videos (inserts count towards it); `100%` → `n_videos: 12`, `presenter_avoid: []`, designed slides still inserted; `30%` is never read as 30.
  - Import of a full deck (`MAX_OUTLINE_SLIDES` slides) with `50%` → no design, `n_videos: 50`.
- [ ] **Step 2:** `npx vitest run tests/unit` → FAIL on the new cases.
- [ ] **Step 3: Implement.** Resolve a share with `shareCount(value, pptx.slideCount.value)` before `clampMediaCount`; for `'100%'` pass `everySlide` and send an empty `presenter_avoid`.
- [ ] **Step 4:** `npm run check` and `npm run e2e` → PASS.
- [ ] **Step 5: Commit** `feat(new): apply the presenter share to imported decks`

### Task 5: Live check

- [ ] With the dev stack up, create a deck with a photo and 50%, generate, and confirm the number of slides with a presenter slot equals `shareCount('50%', outline slides)` (or the closest the template allows; check the backend log). Do not render the presenter videos: they cost credits.
- [ ] Look at the Presenter step in Italian and English, desktop and phone width.
