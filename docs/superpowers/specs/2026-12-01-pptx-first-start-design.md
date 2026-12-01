# PowerPoint-first start page ("phase zero")

Approved 2026-12-01.

## Why
Most users start from an existing corporate deck. `/new` opens on PowerPoint; "From a topic" is the secondary path and behaves as before.

## Modes
Upload first, then choose (URL `?start=pptx&mode=content|template|both`, default selection **both**):

| Mode | Takes from the PPTX | The user supplies | Result |
| --- | --- | --- | --- |
| `content` | the content | optional instructions, settings, one of our templates | normal template deck; the AI restructures |
| `template` | the design | the topic, as in "From a topic" | normal template deck on a hidden template made from the PPTX |
| `both` | content and design | language | imported deck (`source = "pptx"`) |

`?start=topic`, and `?template=` alone, open topic mode. Bare `/new` or `?start=pptx` without `mode` show the start page. The Presenter step stays its own step in every mode.

## Decisions
- Reuse existing APIs; compute what we can in the frontend.
- No Smart features. Imported slides are never rebuilt from a template; `ensure_not_imported` stays.
- `template`: the template is hidden (`assets.hidden`), excluded from `/template/all`, and the deck offers "Save to my templates" (`PATCH hidden=false`). Presenter layouts are always requested; voice-only leaves them unused. The outline streams while the template builds; "Generate slides" waits for it. Orphan cleanup is a follow-up.
- `both` with avatar: **insert + corner**. Presenter slides in the deck's style are inserted; extra videos go in a corner of existing slides.
  - Presenter layouts come from a hidden `template.create` task on the same PPTX; `K` = layouts it kept.
  - Fixed count `n`: insert `min(n, K)`, corners `n - inserted`.
  - Auto: insert `min(K, presenterLayoutCount(slides))`, no corners.
  - Failed or `K = 0`: corners only, as today. The import never fails.
  - Placement: title after slide 1, closing at the end, section at section breaks, the rest spread evenly.
  - One new endpoint `POST /presentation/{id}/presenter-slides` (pptx decks only) fills and inserts them as plain `ui`; notes via the existing speaker-notes endpoint; the hidden template is then deleted.

## Delivery
Three phases that ship separately: **A** start page + `content` (frontend only); **B** `template`; **C** `both` insert + corner. A mode's card appears only once it works. Each phase gets its own plan.
