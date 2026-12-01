# Presentation Duration and Advanced Options Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Step 1 asks for a duration instead of a slide count, hides optional settings in a collapsed "Advanced options", and the slide limit becomes 100.

**Architecture:** A pure function in the frontend turns minutes into `n_slides`; the create API is unchanged. Two new components (`DurationPicker`, `AdvancedOptions`) replace the three setup chips. The limit is a constant change on both sides.

**Tech Stack:** Vue 3, Vitest, vue-i18n (en + it), FastAPI, pytest.

**Spec:** `docs/superpowers/specs/2026-12-01-presentation-duration-design.md`

**Branch:** `feat/presentation-duration`, created from `feat/pptx-first-start` (unmerged; step 1 depends on it). The staged change to `frontend/src/api/outlines.ts` is the user's and goes in Task 2's commit.

## Global Constraints

- Slide limit: 100. Custom duration: 1–95 minutes. Seconds per slide: 57.5.
- Duration choices: Auto (preselected), 5m, 10m, 15m, 30m, 45m, 1h, Custom.
- Auto sends `n_slides: null`.
- No narration changes, no backend duration field, nothing in `servers/nextjs`, no smart-presentation UI.
- Every new string exists in `src/i18n/locales/en` and `it`.
- Follow the existing look (tokens and chip classes of `GenerationOptions.vue`).
- Commit messages end with `Co-Authored-By: Claude Sonnet 5.5 <noreply@anthropic.com>`.

## Review Focus

1. Custom selected and left empty: Next is blocked with a footer message; nothing is sent. (Task 4)
2. Table of contents with a 1–2 minute duration: at least 3 slides, never a backend error. (Task 3)
3. A saved draft from before this change (`options.slides`): opens on Auto and sends `n_slides: null`. (Task 4)
4. Custom input of `0`, `500` or `1h30`: digits only, clamped to 1–95, `0` is empty. (Task 3)
5. Table of contents switched on after picking a duration: estimate and request both follow. (Task 4)

---

### Task 1: Backend limit 100

**Files:**
- Modify: `servers/fastapi/constants/presentation.py` (`MAX_NUMBER_OF_SLIDES = 100`; smart decks follow it)
- Modify: `servers/fastapi/models/generate_presentation_request.py` (`n_images`, `n_videos`: `le=MAX_NUMBER_OF_SLIDES`)
- Modify: `servers/fastapi/templates/fonts_and_slides_preview.py:150` (`MAX_TEMPLATE_PREVIEW_SLIDES = MAX_NUMBER_OF_SLIDES`)
- Test: `servers/fastapi/tests/unit/test_outline_utils.py`, `servers/fastapi/tests/test_pptx_font_utils.py`

- [ ] **Step 1: Write the failing tests**

In `test_outline_utils.py`:
```python
def test_slide_limit_is_100_for_decks_and_media_counts():
    assert MAX_NUMBER_OF_SLIDES == 100
    GeneratePresentationRequest(content="x", n_images=100, n_videos=100)
    with pytest.raises(ValidationError):
        GeneratePresentationRequest(content="x", n_images=101)
```
In `test_pptx_font_utils.py`, move the preview-cap tests from 50 to 100: fake decks of 102 slides; `_resolve_template_preview_slide_cap(None) == 100` and `(200) == 100`; `slide100.xml` kept, `slide101.xml` and `rId101` absent; file name ends `presentation-first-100.pptx`.

- [ ] **Step 2:** Run `cd servers/fastapi && uv run pytest tests/unit/test_outline_utils.py tests/test_pptx_font_utils.py -q`. Expected: the changed tests FAIL.
- [ ] **Step 3:** Make the three source changes. Then `grep -rnE "\b50\b" services templates api utils | grep -i slide` and fix any other deck or preview limit (chat search `max_results` is not one).
- [ ] **Step 4:** Run `uv run pytest -q` before and after (use `git stash` for the baseline). Expected: no new failures.
- [ ] **Step 5:** Commit `feat(api): raise the slide limit to 100`.

### Task 2: Frontend limit 100

**Files:**
- Modify: `frontend/src/components/create/options.ts:4`, `frontend/src/composables/useSlideMutations.ts:13` (`MAX_SLIDES = 100`)
- Modify: `frontend/src/lib/presenterAllocation.ts:19` (drop its constant; import `MAX_OUTLINE_SLIDES` from `@/api/outlines`)
- Include: the staged `frontend/src/api/outlines.ts`
- Test: `frontend/tests/unit/create/options.test.ts`, `frontend/tests/unit/create/NewView.test.ts` ('clamps the slide count to 1-50' covers images here)

**Produces:** `MAX_SLIDES === 100` from `@/components/create/options`.

- [ ] **Step 1: Write the failing test** in `options.test.ts`:
```ts
it('holds 100 slides, and inserts still fit a 60-slide deck', () => {
  expect(MAX_SLIDES).toBe(100)
  expect(clampMediaCount('150')).toBe('100')
  expect(allocatePresenters(2, 60, [{ id: 'a' }, { id: 'b' }]).take).toHaveLength(2)
})
```
- [ ] **Step 2:** `cd frontend && npx vitest run tests/unit/create/options.test.ts`. Expected: FAIL (50).
- [ ] **Step 3:** Make the changes.
- [ ] **Step 4:** `npx vitest run`. Expected: PASS once assertions that expect 50 as the limit are updated to 100.
- [ ] **Step 5:** Commit `feat(frontend): raise the slide limit to 100`.

### Task 3: Duration calculation

**Files:**
- Create: `frontend/src/lib/duration.ts`
- Test: `frontend/tests/unit/create/duration.test.ts`

**Produces:**
- `SECONDS_PER_SLIDE = 57.5`, `MAX_DURATION_MINUTES = 95`
- `DURATION_PRESETS: readonly string[] = ['5','10','15','30','45','60']` (minutes)
- `clampDuration(value: string): string` — digits only, no leading zeros, at most 95, `''` when nothing is left
- `slidesForDuration(minutes: string, toc: boolean): number | null` — `null` for `''`; else `round(minutes*60/57.5)` clamped to `[toc ? 3 : 1, MAX_SLIDES]`

- [ ] **Step 1: Write the failing test**
```ts
it('turns presets into slide counts', () => {
  expect(DURATION_PRESETS.map((m) => slidesForDuration(m, false))).toEqual([5, 10, 16, 31, 47, 63])
  expect(slidesForDuration('95', false)).toBe(99)
  expect(slidesForDuration('', true)).toBeNull()
})
it('keeps room for a table of contents', () => {
  expect(slidesForDuration('1', false)).toBe(1)
  expect(slidesForDuration('1', true)).toBe(3)
  expect(slidesForDuration('2', true)).toBe(3)
})
it('cleans a custom duration', () => {
  expect(['0', '', '007', '500', '1h30', 'abc'].map(clampDuration)).toEqual(['', '', '7', '95', '95', ''])
})
```
- [ ] **Step 2:** `npx vitest run tests/unit/create/duration.test.ts`. Expected: FAIL (module missing).
- [ ] **Step 3:** Implement the module.
- [ ] **Step 4:** Run again. Expected: PASS.
- [ ] **Step 5:** Commit `feat(new): slide count from a presentation duration`.

### Task 4: Step 1 layout

**Files:**
- Create: `frontend/src/components/create/DurationPicker.vue`, `frontend/src/components/create/AdvancedOptions.vue`
- Modify: `components/create/{options.ts,GenerationOptions.vue,NewSetupChips.vue,setupSummary.ts}`, `views/NewView.vue`, `i18n/locales/{en,it}/{create,views}.json` (all under `frontend/src`)
- Test: `frontend/tests/unit/create/{NewView,GenerationOptions,NewPresenterStep}.test.ts`

**Consumes:** Task 3's exports.

**Produces / decisions:**
- `CreateOptions`: remove `slides`; add `duration: string` (minutes, `''`) and `durationCustom: boolean` (Custom selected; needed so a typed `15` stays Custom). Remove `SLIDE_PRESETS`, `clampSlideCount`.
- `OptionSection = 'images' | 'videos' | 'style' | 'extras' | 'instructions'`; the slides fieldset goes away.
- `DurationPicker`: `v-model` `CreateOptions`, prop `disabled`. Radio group (roving keys, as the other chips) with `data-testid="duration-<''|5|…|60|custom>"` (Auto is `duration-auto`); Custom shows input `#opt-duration` (`inputmode="numeric"`, cleaned by `clampDuration`). Picking Auto or a preset sets `durationCustom: false`; picking Custom sets it true and empties `duration`. Estimate line `data-testid="duration-estimate"`.
- `AdvancedOptions`: native `<details data-testid="advanced-options">` (never bound to saved state, so closed on every visit), containing `GenerationOptions` with `sections=['images','style','extras','instructions']`, `bare`. Props `disabled`, `hasPhoto`; `v-model` options.
- `NewSetupChips`: only the Language chip; keeps `openLanguage()`.
- `NewView`: `DurationPicker` under the chips; `AdvancedOptions` after the look section (and after the `pptx-look` note in template mode), inside `!isImport`. `n_slides: slidesForDuration(o.duration, o.includeTableOfContents)`; footer status uses the same value. Custom with empty `duration` (not in import mode) makes `complete` false, with blocker id `duration` that focuses `#opt-duration`.
- Remove `lengthMediaSummary`, `mediaSummary`, `extrasSummary` and locale keys no longer used. Keep `lengthSummary` and `styleSummary` (read-only `DeckSetupChips`).
- Copy (en / it): label "Duration" / "Durata"; hint "Of the video, or the time you have" / "Del video, o il tempo che hai"; "Custom" / "Personalizzata"; "minutes" / "minuti"; "About {count} slide(s)" / "Circa {count} slide"; Auto "The outline decides" / "Decide la scaletta"; "Advanced options" / "Opzioni avanzate"; blocker "Enter the duration in minutes" / "Inserisci la durata in minuti".

- [ ] **Step 1: Write the failing tests** in `NewView.test.ts` (helpers: `pick = (w, k) => w.get(`[data-testid="duration-${k}"]`).trigger('click')`):
```ts
it('asks for a duration and keeps the rest under closed Advanced options', async () => {
  const { wrapper } = await mountView()
  expect(wrapper.get('[data-testid="duration-auto"]').attributes('aria-checked')).toBe('true')
  const advanced = wrapper.get('[data-testid="advanced-options"]')
  expect(advanced.attributes('open')).toBeUndefined()
  for (const id of ['#opt-images', '#opt-title', '#opt-toc', '#opt-web', '#opt-animate', '#opt-instructions']) expect(advanced.find(id).exists()).toBe(true)
  expect(wrapper.find('#opt-slides').exists()).toBe(false)
  for (const k of ['length', 'style', 'extras']) expect(wrapper.find(`[data-testid="chip-${k}"]`).exists()).toBe(false)
})
it('sends the slide count for the duration, following the table of contents', async () => {
  m.createPresentation.mockResolvedValue({ id: 'new-id' })
  const { wrapper } = await mountView()
  await typeTopic(wrapper)
  await pick(wrapper, 'custom')
  await wrapper.get('#opt-duration').setValue('2')
  expect(wrapper.get('[data-testid="duration-estimate"]').text()).toBe('About 2 slides')
  await wrapper.get('#opt-toc').trigger('click')
  expect(wrapper.get('[data-testid="duration-estimate"]').text()).toBe('About 3 slides')
  await submit(wrapper)
  expect(m.createPresentation).toHaveBeenCalledWith(expect.objectContaining({ n_slides: 3 }))
})
it('blocks Next while Custom is empty', async () => {
  const { wrapper } = await mountView()
  await typeTopic(wrapper)
  await pick(wrapper, 'custom')
  expect(submitBtn(wrapper).attributes('disabled')).toBeDefined()
  expect(wrapper.find('[data-testid="fix-duration"]').exists()).toBe(true)
  await wrapper.get('form').trigger('submit')
  expect(m.createPresentation).not.toHaveBeenCalled()
})
it('opens an old draft on Auto', async () => {
  localStorage.setItem('slideshows.newDraft.v1', JSON.stringify({ prompt: 'Kraken', options: { slides: '9' }, savedAt: Date.now() }))
  m.createPresentation.mockResolvedValue({ id: 'new-id' })
  const { wrapper } = await mountView()
  await submit(wrapper)
  expect(m.createPresentation).toHaveBeenCalledWith(expect.objectContaining({ n_slides: null }))
})
```
- [ ] **Step 2:** `npx vitest run tests/unit/create/NewView.test.ts`. Expected: the four new tests FAIL.
- [ ] **Step 3:** Implement the decisions above.
- [ ] **Step 4:** Rewrite the existing tests that used the removed chips: read controls from the page instead of `openChip(…, 'length'|'style'|'extras')`; `n_slides: 8` becomes preset `10` → 10; the draft-restore test uses Custom `7` → restored; focus tests that used `chip-style` use `chip-language`; the `base` objects in `GenerationOptions`/`NewPresenterStep` tests use the new fields.
- [ ] **Step 5:** `npm run check`. Expected: type check, tests and lint pass.
- [ ] **Step 6:** Commit `feat(new): ask for a duration and group optional settings`.
- [ ] **Step 7: Check in the running app** (`docker compose up production`, then `docker compose -f docker-compose.frontend.yml up`; the backend must be rebuilt to pick up Task 1). Screenshot step 1 in dark and light, desktop and 390px wide, topic and template-only modes.
- [ ] **Step 8: One real 1h deck** (63 slides), signed in: outline, slides, then confirm every slide has a speaker note. Report a failure (outline token limit, or the note editorial pass) rather than lowering the limit. This needs a login and spends AI credits, so ask the user first.
