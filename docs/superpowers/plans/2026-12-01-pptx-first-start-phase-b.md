# PowerPoint-first start, Phase B (template only) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: superpowers:executing-plans.

**Goal:** a third mode, `?start=pptx&mode=template`: the PPTX becomes a hidden template for one deck, the user writes the topic.

**Spec:** docs/superpowers/specs/2026-12-01-pptx-first-start-design.md

## Global Constraints
- Reuse `template.create`; the flag lives in `assets.hidden` (no migration). Presenter layouts always requested.
- Hidden: absent from `/template/all` and from the Templates page's running imports; `GET /template/{id}` still returns it.
- Copy in `en` and `it`; no Smart features.

## Review Focus
- Reload on Outline while the template builds: the gate and progress come back.
- Template task fails: retry, or pick another template; the deck is never stuck.
- A hidden look must not be dropped because the template list does not know it.
- Submitting twice after a failed create must not start a second template task for the same upload.
- A failed hidden import must not show up on the Templates page.

### Task 1: Backend hidden flag
**Files:** `api/v1/ppt/endpoints/template.py`; test `tests/unit/test_template_api.py`.
**Interfaces:** `CreateTemplateRequest.hidden: bool = False`; `task.data["hidden"] is True` for hidden tasks (kept through progress and retry); `TemplateResponse.hidden: bool`; `UpdateTemplateMetadataRequest.hidden: Optional[bool]`; `list_templates` skips `assets["hidden"]`.
- [ ] Tests, fail, implement, pass, commit.

### Task 2: Frontend template mode
**Files:** `api/schema.d.ts`, `api/templateImport.ts` (`startImport` meta gains `hidden?`; `listImportTasks` drops `data.hidden`), `StartChooser.vue`, `PowerPointStart.vue` (`variant: 'template'`), `NewView.vue`, `composables/useDeckLook.ts`.
**Interfaces:** `DeckLook = { template: string; own?: boolean; templateTask?: string }`; `useDeckLook` trusts an `own` template the list does not know.
- [ ] Tests, fail, implement, pass, commit.

### Task 3: Outline gate and "Save to my templates"
**Files:** `OutlineStep.vue`, `ExportStep.vue`, `api/templates.ts`.
- [ ] While `templateTask` is pending: footer says how far it is, Generate disabled. Error: Retry, or pick a template. Export shows "Save this look to my templates" for a hidden own look.
- [ ] Tests, fail, implement, `npm run check`, commit.

## Outcome (2026-12-01)
Tasks 1-3 done; unit tests pass. **Not run:** a signed-in live run on a rebuilt stack.
Rulings: running imports are filtered on `task.data.hidden` (task `payload` is not returned to clients); the unknown-template cleanup on `/new` now only runs on that page.
Follow-up: orphaned hidden templates are never deleted; another browser (no localStorage) asks the user to pick a template.
