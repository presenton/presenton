# PowerPoint-first start, Phase C (content + template, insert + corner): record

**Spec:** docs/superpowers/specs/2026-12-01-pptx-first-start-design.md. Built straight from the approved plan, test first.

- Rule and placement: `frontend/src/lib/presenterAllocation.ts`; flow: `NewView.submitImport`.
- Endpoint: `POST /api/v1/ppt/presentation/{id}/presenter-slides` (imported decks only), in the presentation endpoint module (its materialising helpers live there).
- Template imports now store `assets.presenter_archetypes`; `GET /template/{id}` returns `presenter_layouts`.

**Not run:** any live run. In particular, no designed slide has been inserted into a real deck.
Known limits: the user waits on the Presenter step while the design runs (minutes) and a reload loses it; if zero layouts are kept the deck silently gets corners only; slides are filled one after another.

Final review: self-review (no subagent). Fixed from it: corners next to inserted slides; leaving `/new` mid-design still created the deck; designing for a full 50-slide deck.
