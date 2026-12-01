# PowerPoint-first start, Phase A Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: superpowers:executing-plans. Steps use checkbox syntax.

**Goal:** `/new` opens on a PowerPoint upload with two working modes (`both`, `content`) and topic as a secondary link.

**Architecture:** Frontend only. `content` is the topic path with the held `.pptx` attached as a source document; `both` is today's import path.

**Spec:** docs/superpowers/specs/2026-12-01-pptx-first-start-design.md

## Global Constraints
- Only `frontend/` changes; no backend change; copy in both `en` and `it`.
- Keep the aera look (add, don't remove); theme tokens only; usable at 559px and below.
- URL `?start=pptx&mode=content|both`; `template` card is not shown until Phase B.
- `content` default instruction (when the box is empty): "Build this presentation from the content of the attached PowerPoint."

## Review Focus
- Reload on `?start=pptx&mode=content`: dropzone shown with the "upload again" note; submit blocked.
- Language left on Auto in `content`: blocked with a footer link, never sent.
- 8 attached documents plus the PowerPoint: the request stays within `MAX_FILES`, with a message.
- Deck over 50 slides in `content`: the original file is sent (all content), while the limit note does not claim slides are dropped.
- Non-pptx/oversize file on the start page: error under the dropzone, no mode cards.

### Task 1: Start page
**Files:** rewrite `src/components/create/StartChooser.vue`; modify `PowerPointStart.vue`; i18n `create.json`; test `tests/unit/create/StartChooser.test.ts`.
**Interfaces:** `StartChooser` props `{ start: PowerPointStart }`, emits `choose(mode: 'topic' | 'content' | 'both')`. `PowerPointStart.vue` gains prop `variant?: 'import' | 'content' | 'start'` (default `import`); `content`/`start` hide the language picker, fit and font notes.
- [ ] Tests: dropzone and `start-choose-topic` before upload, no mode cards; after a preview, `start-mode-both` is checked, `start-continue` emits `both`; picking `start-mode-content` emits `content`.
- [ ] Run, see them fail; implement; run, pass; commit.

### Task 2: NewView routing and content mode
**Files:** `src/views/NewView.vue`; i18n `views.json`; test `tests/unit/create/NewView.test.ts`; `tests/e2e/mocked.spec.ts`.
**Interfaces:** `mode: 'topic' | 'content' | 'both' | null` derived from the query as in the spec.
- [ ] Tests: bare `/new` shows the start page; `?start=pptx&mode=content` + deck + language + template submits `uploadFiles([pptx, ...docs])`, `createPresentation` with the default instruction and `generation_mode: 'standard'`, never `importPresentation`, then routes to `outline` with `?template=`; `mode=both` still imports; the Review Focus cases.
- [ ] Topic-mode "switch to PowerPoint" hint goes to the start page with the file loaded (copy: "Start from it instead?").
- [ ] Run, fail; implement; `npm run check`; commit.

### Task 3: Visual and live check
- [ ] Screenshots at :5173 (start page before/after upload, content step 1; light, dark, 390px).
- [ ] Live run of `content` with a real deck: outline reflects its content.

## Outcome (2026-12-01)
Tasks 1-2 done. Task 3: screenshots taken on mocked data; `.pptx` decompose checked on a real deck inside the backend container. **Not run:** the signed-in live run (create + outline) and the 390px/dark screenshots of content step 1.
Rulings: the topic-mode PowerPoint hint goes to the start page (not straight to `content`), because it asks about keeping the design; no separate reviewer agent.
