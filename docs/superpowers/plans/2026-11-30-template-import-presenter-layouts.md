# Presenter Layouts on Template Import — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** When a `.pptx` is imported as a template, in-app AI agents add `clamp(round(0.2·N), 3, 10)` presenter-avatar layouts in the template's own style, each one checked against the rules, rendered, reviewed and fixed before it's kept.

**Architecture:** A new backend package `services/template_presenter/` holds the pure helpers (count, style digest, derive, contract check) and the agents (planner, designer/fixer, reviewer). Its `run_presenter_phase()` orchestrates them under a time budget. The `template.create` task calls it after it builds the template in memory and **before it persists anything**, appends what passed, and saves once. The Vue import flow gets a switch on the Review step, a second phase on the progress step, and a result toast.

**Tech Stack:** FastAPI + SQLModel, `llmai` client (`get_client`/`get_model`, `JSONSchemaResponse`, `ImageContentPart`), Node export engine via `EXPORT_TASK_SERVICE.render_jsons_to_images`, pytest; Vue 3 + vue-i18n + vitest, shadcn-vue `Switch`.

**Spec:** `docs/superpowers/specs/2026-11-30-template-import-presenter-layouts-design.md`

## Global Constraints

- Count: `K = min(10, max(3, floor(0.2 * N + 0.5)))` (round half-up; not Python's banker's `round`), `N = len(slide_image_urls)`. The frontend uses the same formula.
- Avatar contract (from `.claude/skills/slideshows-templates/references/avatar-placeholder.md`): exactly one `video_placeholder` image, alone in a component with id `video_placeholder` and description "Avatar video placeholder"; element `{type:image, data:"/static/images/video-placeholder.png", fit:"cover", decorative:true, name:"avatar_video", is_icon:false, video_placeholder:true}`; 9:16 within 2% (288×512, 312×555, 324×576, 360×640); ≥ 200 px both sides; layout description contains "presenter avatar video"; at least one component before it that paints under the slot (backdrop); no content component overlapping the slot by > 15% of that component; everything within 1280×720.
- Fix loop: at most 2 fix rounds per layout (3 attempts total), then drop.
- Phase budget: env `TEMPLATE_PRESENTER_PHASE_TIMEOUT_SECONDS`, default `360`.
- The presenter phase never raises out of the task; the task ends `COMPLETED` whenever the template was saved.
- The template is persisted **once**, after the phase.
- Kept layout ids: `<archetype>_presenter_NN` (NN = 01…), unique against existing ids.
- `CreateTemplateRequest.presenter_layouts: bool = True` (API default true).
- Do not touch `servers/nextjs`. No smart-presentation code paths.
- i18n: every new string in both `en` and `it`.

## Review Focus

1. **The LLM provider can't do vision or tool calls** (e.g. a local model): the planner/designer raise, so the phase reports `failed`, the template is saved with its imported layouts, and the user sees the "couldn't be added" toast. Test in Task 7 (`test_phase_planner_failure_saves_nothing_extra`) and Task 8 (`test_create_task_completes_when_phase_fails`).
2. **The export engine is down / render raises**: the affected layouts are dropped (no unreviewed layout is kept), and the phase still returns. Test in Task 7 (`test_render_failure_drops_layout`).
3. **Retrying after a restart mid-phase**: no template row exists before the phase ends, so retry re-runs the import instead of a 409. Test in Task 8 (`test_template_not_persisted_before_phase_finishes`).
4. **Patching a single imported layout after the import**: `layout_indexes` covers the appended presenter layouts (`N…N+k-1`), so `_merge_template_layout_items` keeps them and `layouts/create` with an index ≥ N returns 400. Test in Task 8 (`test_patch_after_import_keeps_presenter_layouts`).
5. **Templates with no photo layouts** (text-only corporate decks): every brief goes to the designer, and the result still has K layouts when the agents pass. Test in Task 7 (`test_phase_without_derivable_layouts_uses_designer`).

---

## File Structure

Backend (`servers/fastapi/`):
- `services/template_presenter/__init__.py` — exports `run_presenter_phase`, `presenter_layout_count`, models.
- `services/template_presenter/models.py` — `PresenterBrief`, `ReviewVerdict`, `ContractIssue`, `PresenterLayoutState`, `PresenterPhaseResult`.
- `services/template_presenter/count.py` — `presenter_layout_count`.
- `services/template_presenter/style.py`, `derive.py`, `archetypes.py` — **moved** from `scripts/template_video_layouts/` (the script modules become re-export shims).
- `services/template_presenter/contract.py` — `check_presenter_layout`.
- `services/template_presenter/render.py` — `render_presenter_candidate`.
- `services/template_presenter/planner.py`, `designer.py`, `reviewer.py` — the three agents and their prompts.
- `services/template_presenter/pipeline.py` — `run_presenter_phase`.
- `static/images/presenter-silhouette.png` — copied from `frontend/public/presenter-silhouette.png`.
- `api/v1/ppt/endpoints/template.py` — request flag, progress data, phase call, append + persist.
- Tests: `tests/unit/test_template_presenter_*.py`; update `test_template_video_layout_{derive,style,archetypes}.py` imports; extend `test_template_api.py`.

Frontend (`frontend/`):
- `src/lib/presenterLayouts.ts` — `presenterLayoutCount(n)` (mirror of the backend formula).
- `src/api/templateImport.ts` — `startImport(..., { presenterLayouts })`, `ImportProgress.presenter`.
- `src/api/schema.d.ts` — regenerated.
- `src/composables/useTemplateImport.ts` — `addPresenter` ref, `onDone(templateId, presenter)`.
- `src/components/templates/import/ImportReviewStep.vue`, `ImportProgressStep.vue`, `ImportTemplateFlow.vue`.
- `src/i18n/locales/{en,it}/templates.json`.
- Tests: `tests/unit/api/templateImport.test.ts`, `tests/unit/composables/useTemplateImport.test.ts`, `tests/unit/templates/ImportTemplateDialog.test.ts`, `tests/e2e/mocked.spec.ts`.

---

### Task 1: Move style/derive/archetypes into the backend; add the count

**Files:**
- Create: `servers/fastapi/services/template_presenter/{__init__,count,style,derive,archetypes}.py`
- Modify: `scripts/template_video_layouts/{style,derive,archetypes}.py` → shims
- Test: `servers/fastapi/tests/unit/test_template_presenter_count.py`; update imports in `test_template_video_layout_{derive,style,archetypes}.py`

**Interfaces:**
- Produces: `presenter_layout_count(slide_count: int) -> int`; `extract_style(template: dict) -> TemplateStyle`; `derive_layouts(template: dict, count: int, start: int) -> list[dict]` (unchanged signatures, now importable as `services.template_presenter.derive` etc.).

- [ ] **Step 1: Write the failing test** `test_presenter_layout_count`:
```python
@pytest.mark.parametrize("n,k", [(0,3),(1,3),(8,3),(17,3),(18,4),(30,6),(50,10),(60,10),(200,10)])
def test_presenter_layout_count(n, k):
    assert presenter_layout_count(n) == k
```
- [ ] **Step 2: Run it**: `cd servers/fastapi && .venv/bin/python -m pytest tests/unit/test_template_presenter_count.py -q` → FAIL (module missing).
- [ ] **Step 3: Implement.** `git mv` the three modules into `services/template_presenter/` (fix their relative imports). Replace each `scripts/template_video_layouts/<m>.py` with a shim that inserts `<repo>/servers/fastapi` into `sys.path` and does `from services.template_presenter.<m> import *` (plus the private names `__main__.py` uses: `_component`, `_rect`, `placeholder_component`). `count.py`: `min(10, max(3, math.floor(0.2 * slide_count + 0.5)))`. Switch the three existing test files to import from `services.template_presenter.*` (drop their `sys.path` hacks).
- [ ] **Step 4: Run** `.venv/bin/python -m pytest tests/unit/test_template_presenter_count.py tests/unit/test_template_video_layout_derive.py tests/unit/test_template_video_layout_style.py tests/unit/test_template_video_layout_archetypes.py tests/unit/test_template_video_layout_apply.py tests/unit/test_bundled_template_video_layouts.py -q` → PASS; and from the repo root `python -m scripts.template_video_layouts --check` → exit 0.
- [ ] **Step 5: Commit** `refactor(templates): move avatar layout helpers into services.template_presenter`.

### Task 2: Contract checker

**Files:**
- Create: `servers/fastapi/services/template_presenter/models.py` (only `ContractIssue` here; the other models go in Task 3), `contract.py`
- Test: `servers/fastapi/tests/unit/test_template_presenter_contract.py`

**Interfaces:**
- Produces: `ContractIssue(BaseModel): rule: str; detail: str`; `check_presenter_layout(layout: dict[str, Any], fonts: set[str]) -> list[ContractIssue]` (empty list = passes). Rule slugs: `placeholder_count`, `placeholder_component`, `placeholder_element`, `aspect`, `min_size`, `description_phrase`, `backdrop`, `content_overlap`, `off_stage`, `font`, `schema`.

- [ ] **Step 1: Write the failing tests.** Fixture `good_layout()`: a 1280×720 layout with a background rect component, a backdrop rect at (84,92) 312×536, the `video_placeholder` component at (96,104) 288×512 with the exact contract element, a text component at x=520, and the description "Title with presenter avatar video on the left". Tests:
  - `test_good_layout_passes` → `== []`
  - one test per rule, each mutating `good_layout()` and asserting `{i.rule for i in issues} == {"<rule>"}`: two placeholders; placeholder sharing its component with a text; `decorative: False`; 288×288 (`aspect`); 144×256 (`min_size`); description without the phrase; no component before the slot (`backdrop`); text box at (100,110) 250×200 (`content_overlap`); text at x=1200 w=200 (`off_stage`); text `font_family: "Comic Sans"` with fonts `{"Inter"}` (`font`); `{"id": "x"}` without components (`schema`).
- [ ] **Step 2: Run** `pytest tests/unit/test_template_presenter_contract.py -q` → FAIL.
- [ ] **Step 3: Implement** in `contract.py`. Validate with `SlideLayout.model_validate` first (failure → only `schema`). Locate the slot with `services.slide_video_service.find_video_placeholder_box`; compute content boxes with `derive._content_boxes` (text/chart/table/infographic etc., non-decorative). A "backdrop" = any component whose index is before `video_placeholder`'s and whose bounds intersect the slot.
- [ ] **Step 4: Run** → PASS.
- [ ] **Step 5: Commit** `feat(templates): avatar layout contract checker`.

### Task 3: Phase models and the candidate renderer

**Files:**
- Modify: `services/template_presenter/models.py`
- Create: `services/template_presenter/render.py`, `servers/fastapi/static/images/presenter-silhouette.png` (copy of `frontend/public/presenter-silhouette.png`)
- Test: `tests/unit/test_template_presenter_render.py`

**Interfaces:**
- Produces:
  - `Archetype = Literal["title","content","section","closing","quote","steps","cards"]`
  - `PresenterBrief(BaseModel): archetype: Archetype; style_source_layout_id: str; slot_side: Literal["left","right","center"]; content_outline: str; derive_from_layout_id: str | None = None`
  - `ReviewIssue(BaseModel): kind: Literal["style","empty_state","face_covered","overflow","legibility","brief"]; detail: str`
  - `ReviewVerdict(BaseModel): passed: bool; issues: list[ReviewIssue] = []`
  - `PresenterLayoutState(BaseModel): status: Literal["pending","kept","dropped"]; preview_url: str | None = None`
  - `PresenterPhaseResult(BaseModel): status: Literal["skipped","done","failed"]; total: int; kept_layouts: list[SlideLayout] = []; layouts: list[PresenterLayoutState] = []` with property `kept -> int`
  - `async def render_presenter_candidate(layout: SlideLayout, fonts: dict[str,str]) -> tuple[str, str]` → (empty-slot PNG path, silhouette PNG path).

- [ ] **Step 1: Write the failing test** `test_render_candidate_renders_empty_and_silhouette`: monkeypatch `EXPORT_TASK_SERVICE.render_jsons_to_images` with a fake recording its `data`; assert one call with 2 slides, 1280×720; in slide 2 the placeholder element's `data` is `/static/images/presenter-silhouette.png` and in slide 1 it is unchanged; returns the two fake paths.
- [ ] **Step 2: Run** → FAIL.
- [ ] **Step 3: Implement** both modules. Render input per slide = the list of component dumps (same shape as `PreviewSlideTool.render`).
- [ ] **Step 4: Run** → PASS.
- [ ] **Step 5: Commit** `feat(templates): presenter phase models and candidate renderer`.

### Task 4: Planner agent

**Files:**
- Create: `services/template_presenter/planner.py`
- Test: `tests/unit/test_template_presenter_planner.py`

**Interfaces:**
- Consumes: `PresenterBrief`, `TemplateStyle`, `derive._biggest_image`.
- Produces: `def plan_presenter_layouts(layouts: SlideLayouts, slide_image_paths: list[str], style: TemplateStyle, count: int, *, client: Any = None, model: str | None = None) -> list[PresenterBrief]` (sync; raises on LLM failure).

- [ ] **Step 1: Write the failing tests** with a fake client whose `generate(**kw)` returns canned JSON:
  - `test_planner_returns_exactly_count_briefs`: the LLM returns 5 briefs, `count=3` → 3 returned (truncated); returns 2 → raises `ValueError`.
  - `test_planner_drops_unknown_source_ids`: a brief whose `style_source_layout_id` isn't a layout id gets the first layout's id; a `derive_from_layout_id` that `_biggest_image` rejects becomes `None`.
  - `test_planner_sends_at_most_six_images`: the user message has ≤ 6 `ImageContentPart`s for 20 slide paths (evenly sampled, the first and last always included).
  - `test_planner_prompt_requires_core_archetypes`: the system prompt contains "title", "content", "section", "closing" and "vary".
- [ ] **Step 2: Run** → FAIL.
- [ ] **Step 3: Implement.** One structured call (`JSONSchemaResponse` of `{"briefs": list[PresenterBrief]}`; use `anthropic_compatible_json_schema` when `is_anthropic_model`), validation retries = `DEFAULT_VALIDATION_RETRIES` via `_generate_with_validation_retries` from `templates/v2/generation.py`. The layout summaries are `{id, description, component kinds, bounds, has_large_photo}`. The prompt lists the archetypes, asks for title/content/section/closing first when `count ≥ 4` (the first three when `count == 3`), varied slot sides, and `derive_from_layout_id` only for layouts flagged `has_large_photo`.
- [ ] **Step 4: Run** → PASS.
- [ ] **Step 5: Commit** `feat(templates): presenter layout planner agent`.

### Task 5: Designer/fixer agent

**Files:**
- Create: `services/template_presenter/designer.py`
- Test: `tests/unit/test_template_presenter_designer.py`

**Interfaces:**
- Consumes: `PresenterBrief`, `ContractIssue`, `ReviewIssue`, `PreviewSlideTool`, `_generate_preview_candidate`, `_prompted_layout_context` (`templates/v2/generation.py`).
- Produces: `def design_presenter_layout(brief: PresenterBrief, layouts: SlideLayouts, merged_components: MergedComponents | None, style: TemplateStyle, fonts: dict[str,str], *, previous: SlideLayout | None = None, issues: list[ContractIssue | ReviewIssue] | None = None, client: Any = None, model: str | None = None) -> SlideLayout` (sync).

- [ ] **Step 1: Write the failing tests** with a fake client:
  - `test_designer_prompt_embeds_contract_and_source`: the system prompt contains "video_placeholder", "presenter avatar video", "9:16" and "backdrop"; the user message contains the JSON of `brief.style_source_layout_id`'s layout.
  - `test_fix_round_includes_previous_and_issues`: with `previous` + two issues, the user message contains the previous layout JSON and both `detail` strings, and says to keep everything not named in an issue.
  - `test_designer_offers_preview_tool`: the first `generate` call has `tools` containing `previewSlide`.
- [ ] **Step 2: Run** → FAIL.
- [ ] **Step 3: Implement** on top of `_generate_preview_candidate` (≤ 2 previews, `MAX_PREVIEW_SLIDE_CALLS`), passing the contract JSON element verbatim from Global Constraints.
- [ ] **Step 4: Run** → PASS.
- [ ] **Step 5: Commit** `feat(templates): presenter layout designer agent`.

### Task 6: Reviewer agent

**Files:**
- Create: `services/template_presenter/reviewer.py`
- Test: `tests/unit/test_template_presenter_reviewer.py`

**Interfaces:**
- Produces: `def review_presenter_layout(brief: PresenterBrief, empty_png: str, silhouette_png: str, reference_pngs: list[str], *, client: Any = None, model: str | None = None) -> ReviewVerdict` (sync; a fresh conversation, no tools).

- [ ] **Step 1: Write the failing tests:**
  - `test_reviewer_sends_both_renders_and_references`: the user message has 2 + `len(reference_pngs[:3])` images, the renders first.
  - `test_reviewer_rubric_in_prompt`: the system prompt names all six `ReviewIssue.kind`s and "top 60%".
  - `test_reviewer_fail_without_issues_is_normalized`: an LLM reply `{"passed": false, "issues": []}` → `passed is False` and one `brief` issue saying "unspecified".
- [ ] **Step 2: Run** → FAIL.
- [ ] **Step 3: Implement** with `_generate_with_validation_retries`, `output_model=ReviewVerdict`.
- [ ] **Step 4: Run** → PASS.
- [ ] **Step 5: Commit** `feat(templates): presenter layout reviewer agent`.

### Task 7: The pipeline

**Files:**
- Create: `services/template_presenter/pipeline.py`
- Test: `tests/unit/test_template_presenter_pipeline.py`

**Interfaces:**
- Consumes: everything above.
- Produces: `async def run_presenter_phase(*, layouts: SlideLayouts, merged_components: MergedComponents | None, theme: dict | None, fonts: dict[str,str], slide_image_urls: list[str], enabled: bool, on_progress: Callable[[PresenterPhaseResult], Awaitable[None]], timeout_seconds: float | None = None) -> PresenterPhaseResult`. Never raises (except `asyncio.CancelledError`).

Flow per layout (bounded by `MAX_PARALLEL_SLIDE_LAYOUTS` via a semaphore; sync agents via `asyncio.to_thread` with `copy_context`): draft (`derive_layouts` on a one-layout template when `derive_from_layout_id`, else `design_presenter_layout`) → `check_presenter_layout` → on issues, redesign (counts as an attempt) → `render_presenter_candidate` → `review_presenter_layout` → on fail, redesign with the review issues → … ≤ 3 attempts → keep (rename the id to `<archetype>_presenter_NN`, set `preview_url` to the silhouette render served under `/app_data/…`) or drop. `on_progress` is awaited after planning and after every keep/drop. On timeout it cancels the remaining work and returns `done` with what was kept.

- [ ] **Step 1: Write the failing tests** (monkeypatch the agent functions, `render_presenter_candidate` and `check_presenter_layout`):
  - `test_phase_disabled_is_skipped`: `enabled=False` → `status == "skipped"`, no agent called.
  - `test_phase_keeps_all_passing_layouts`: N=10 → K=3, all pass → `done`, 3 kept, ids `title_presenter_01`, … unique against the existing ids.
  - `test_layout_dropped_after_three_attempts`: the reviewer always fails one brief → it's designed 3 times, then dropped; `kept == 2`.
  - `test_contract_failure_skips_render`: the first draft fails the contract → `render_presenter_candidate` isn't called for it until a draft passes.
  - `test_render_failure_drops_layout` (Review Focus 2).
  - `test_phase_planner_failure_saves_nothing_extra` (Review Focus 1): the planner raises → `status == "failed"`, `kept == 0`, no exception.
  - `test_phase_without_derivable_layouts_uses_designer` (Review Focus 5): all briefs have `derive_from_layout_id=None` → the designer is called K times, `derive_layouts` never.
  - `test_phase_timeout_keeps_finished`: one layout passes instantly, the others sleep past `timeout_seconds=0.2` → `done`, `kept == 1`.
  - `test_progress_reported`: `on_progress` sees `pending×3` first and `kept`/`dropped` states after.
- [ ] **Step 2: Run** → FAIL.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run** → PASS.
- [ ] **Step 5: Commit** `feat(templates): presenter layout pipeline`.

### Task 8: Wire it into `template.create`

**Files:**
- Modify: `servers/fastapi/api/v1/ppt/endpoints/template.py` (`CreateTemplateRequest` l.147, `_template_task_progress_data` l.390, `_commit_template_task_progress` l.627, `_create_template_with_task_progress` l.1359, `_run_create_template_task` l.1437, `_build_created_template` l.1278)
- Modify: `servers/fastapi/openai_spec.json` (via `scripts/generate_openapi_spec.py`)
- Test: `servers/fastapi/tests/unit/test_template_api.py`

**Interfaces:**
- Consumes: `run_presenter_phase`, `PresenterPhaseResult`.
- Produces (task.data): `presenter: {status: "pending"|"running"|"skipped"|"done"|"failed", total: int, kept: int, layouts: [{status, preview_url?}]}`; template `assets.layout_indexes = [0…N-1, N…N+kept-1]`, `assets.presenter_layout_ids: list[str]`.

- [ ] **Step 1: Write the failing tests** (follow the pattern near l.738/821: monkeypatch generation, run `_run_create_template_task`):
  - `test_create_task_appends_presenter_layouts`: the phase returns 2 kept → the template has N+2 layouts, `layout_indexes == list(range(N+2))`, `presenter_layout_ids` = the 2 ids, task `COMPLETED`, `data.presenter.kept == 2`, `data.remaining_layouts == 0`.
  - `test_create_task_completes_when_phase_fails` (Review Focus 1): the phase returns `failed` → template saved with N layouts, task `COMPLETED`, `data.presenter.status == "failed"`.
  - `test_presenter_flag_false_skips_phase`: the payload has `presenter_layouts: false` → `run_presenter_phase` called with `enabled=False`.
  - `test_template_not_persisted_before_phase_finishes` (Review Focus 3): inside the fake phase, query `TemplateV2` by id → `None`.
  - `test_patch_after_import_keeps_presenter_layouts` (Review Focus 4): after an import with 2 kept, PATCH layout index 0 → still N+2 layouts with the presenter ones intact; POST `layouts/create` with index N → 400.
  - `test_progress_updates_preserve_presenter`: `_commit_template_task_progress` called mid-phase keeps `data.presenter`.
- [ ] **Step 2: Run** `pytest tests/unit/test_template_api.py -q -k "presenter or phase"` → FAIL.
- [ ] **Step 3: Implement.** Add `presenter_layouts: bool = True` to `CreateTemplateRequest`. `_template_task_progress_data(..., presenter: dict | None = None)` adds the key when given; `_commit_template_task_progress` and the final COMPLETED write both carry the latest presenter dict. Compute `remaining_layouts` from the raw slide count (not `len(layouts)`). In `_create_template_with_task_progress`: after `_build_created_template`, set the task message to "Designing presenter slides", run the phase with the generated layouts/theme/fonts and `on_progress` committing `data.presenter`, then append `kept_layouts` to `template.layouts`, set `layout_indexes` / `presenter_layout_ids`, then `sql_session.add(template)` + commit (the only persist).
- [ ] **Step 4: Run** the whole file: `pytest tests/unit/test_template_api.py tests/unit/test_mcp_openapi_templates.py -q` → PASS. Regenerate the spec: `.venv/bin/python scripts/generate_openapi_spec.py` and check `git diff openai_spec.json` shows only `presenter_layouts`.
- [ ] **Step 5: Commit** `feat(templates): add presenter layouts during pptx template import`.

### Task 9: Frontend API + composable

**Files:**
- Create: `frontend/src/lib/presenterLayouts.ts`
- Modify: `frontend/src/api/schema.d.ts` (`npm run gen:api`), `frontend/src/api/templateImport.ts`, `frontend/src/composables/useTemplateImport.ts`
- Test: `frontend/tests/unit/api/templateImport.test.ts`, `frontend/tests/unit/composables/useTemplateImport.test.ts`, `frontend/tests/unit/lib/presenterLayouts.test.ts`

**Interfaces:**
- Produces:
  - `presenterLayoutCount(slideCount: number): number` (same table as Task 1)
  - `startImport(preview, meta: { name: string; description?: string; presenterLayouts: boolean })`
  - `type PresenterPhase = { status: 'pending'|'running'|'skipped'|'done'|'failed'; total: number; kept: number; layouts: { status: 'pending'|'kept'|'dropped'; previewUrl: string | null }[] } | null`, added as `ImportProgress.presenter`
  - `useTemplateImport` returns `addPresenter: Ref<boolean>` (default `true`, reset by `reset()`); `opts.onDone(templateId: string, presenter: PresenterPhase)`

- [ ] **Step 1: Write the failing tests:**
  - the count table (same cases as Task 1);
  - `startImport` sends `presenter_layouts: true|false`;
  - `readImportProgress` parses `data.presenter` (camelCase `previewUrl`), returns `null` when it's missing or malformed;
  - `create()` passes `addPresenter.value`; `onDone` receives the presenter phase from the finished task.
- [ ] **Step 2: Run** `cd frontend && npx vitest run tests/unit/api/templateImport.test.ts tests/unit/composables/useTemplateImport.test.ts tests/unit/lib/presenterLayouts.test.ts` → FAIL.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run** → PASS.
- [ ] **Step 5: Commit** `feat(frontend): presenter layouts option in template import API`.

### Task 10: Review switch, progress phase, result toast

**Files:**
- Modify: `ImportReviewStep.vue`, `ImportProgressStep.vue`, `ImportTemplateFlow.vue`, `src/i18n/locales/{en,it}/templates.json`
- Test: `frontend/tests/unit/templates/ImportTemplateDialog.test.ts`, `frontend/tests/e2e/mocked.spec.ts`

**Interfaces:**
- Consumes: Task 9.
- Copy (en; translate to it):
  - `templates.import.review.presenterLabel`: "Add presenter slides"
  - `templates.import.review.presenterHelp`: "We'll design {count} extra layouts with a slot for your presenter avatar, in this template's style."
  - `templates.import.progress.presenterStage`: "Designing presenter slides ({current} of {total})"
  - `templates.import.presenterPartial`: "{kept} of {total} presenter slides were added"
  - `templates.import.presenterFailed`: "Presenter slides couldn't be added this time"

- [ ] **Step 1: Write the failing tests:**
  - Review step: the switch (`data-testid="import-presenter-switch"`) is on by default; the help text says "3" for 8 slides and "6" for 30; turning it off makes `create` send `presenter_layouts: false`.
  - Progress step: with `presenter.status === 'running'`, the stage shows "Designing presenter slides (2 of 3)" and there are N + 3 tiles; a `kept` tile shows its `previewUrl`, a `dropped` tile has `data-state="dropped"`; the bar reaches 100% only when the phase is done (slides weigh 80%, the presenter phase 20%).
  - Flow: `onDone` with `kept === total` → `toast.success(done)`; with `0 < kept < total` → also `toast.warning(presenterPartial)`; with `failed` → `toast.warning(presenterFailed)`; with `skipped` → no warning.
  - e2e mocked: import with the switch on shows the presenter phase; with it off, it doesn't.
- [ ] **Step 2: Run** `npx vitest run tests/unit/templates` → FAIL.
- [ ] **Step 3: Implement.** Use `@/components/ui/switch`; the presenter tiles use `/presenter-silhouette.png` with the existing shimmer until `kept`, and fade out when `dropped`. Keep the Aera look (existing tokens and classes only).
- [ ] **Step 4: Run** `npm run check` and `npx playwright test tests/e2e/mocked.spec.ts` → PASS.
- [ ] **Step 5: Commit** `feat(frontend): presenter slides switch and progress phase in template import`.

### Task 11: Live verification

- [ ] **Step 1:** Rebuild the stack (`docker compose up production` + the frontend compose). Import 3 real decks through the Vue UI at `http://localhost:5173`: a photo-heavy one, a text-only corporate one and a dark-theme one.
- [ ] **Step 2:** For each, render the new layouts with `node .claude/skills/slideshows-templates/scripts/render_layouts.mjs` (`--variants sample,avatar`, on the template exported from the DB) and check: style match, the empty state looks designed, no text on the face, no overflow. Note K and the kept count.
- [ ] **Step 3:** Generate one 8-slide deck with `n_videos=3` from each template and confirm the presenter slides use the new layouts (not injected corners).
- [ ] **Step 4:** Record the results (screenshots and a short note) in the PR description, and save a project memory about the feature. Commit any prompt tweaks as `fix(templates): tune presenter agents`.
