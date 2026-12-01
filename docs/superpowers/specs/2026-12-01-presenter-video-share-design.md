# Presenter videos as a share of the deck

**Changed 2026-12-01, during implementation (supersedes the text below where they differ):** there is no Auto and no
None. The choices are 10% · 30% · 50% (default) · 80% · All · or exactly n (at least 1). Having no presenter videos is
the voice-only choice. Without a photo the choice shows, disabled. Old drafts holding Auto or None become 50%.

Status: approved 2026-12-01 (approach B).

## Intent
At the Presenter step, "How many slides with a presenter video?" is answered as a share of the deck, because the
number of slides is often not known yet. The exact count is computed from the slides actually generated.

## Goals / non-goals
- Choices: Auto (default) · None · 30% · 50% · 80% · All · or exactly n.
- The 1, 3 and 5 presets go away; those numbers can still be typed.
- Non-goals: the images count, the one-shot generate API and MCP, `servers/nextjs`, smart presentations.

## Rules
- count = share × base, rounded to the nearest slide (halves up), at least 1. Example: 30% of 16 = 5.
- Topic, content and template modes: base is the outline's slides when slides are generated, without table of
  contents slides (they never get a presenter). All means every other slide. (The outline has none yet when it is
  counted: `/prepare` adds them afterwards, so no filtering is needed.)
- Imported PowerPoint: base is the PowerPoint's own slides, not the presenter slides added to it. As with an
  exact number today, 30/50/80% give the total number of videos, and added presenter slides count towards it.
  All is the exception: every original slide gets a presenter, and the added presenter slides come on top.
- Templates that can't reach a count keep the closest one, as today.

## Approaches
- A (not picked): the deck stores the share (new nullable column); `/prepare` turns it into `n_videos`.
  Needs a migration. The choice survives reloads, other devices and generating again with a changed outline.
- B (picked): the browser remembers the share and sends the count to `/prepare`. No migration, but if its storage is
  lost the deck silently falls back to Auto, which can change how many paid videos are made.

## Design (B)
No migration and no new column.
- Frontend: `options.videos` holds `''`, `'0'`, `'30%'`, `'50%'`, `'80%'`, `'100%'` or digits. For a share, create
  sends `n_videos: null` and the browser remembers the share for that deck (localStorage, keyed by the deck id).
- Outline step: when slides are generated, a remembered share is turned into a count from the outline's slides and
  sent as `n_videos` to `/prepare`. This happens only while the deck has no slides. Regenerate is unchanged
  (decided 2026-12-01): it sends no `n_videos`, so the count already on the deck is kept. Nothing clears the share.
- Backend: `POST /presentation/prepare` takes an optional `n_videos` (0 to the slide limit) and, when given, writes
  it to `presentation.n_videos` before the layouts are chosen. Regenerate `src/api/schema.d.ts`.
- Import mode computes the count before allocating presenter slides; nothing is remembered.
- Note under the choices: "About 30% of the slides get a presenter video, counted when the slides are generated".
  With an import it shows the exact number. Italian and English strings.
- Without a photo the field stays locked on None, as today.
- Accepted limit: on another device, or with cleared storage, a deck not yet generated falls back to Auto.

## Checks
- Unit tests: the rounding (both sides), prepare with and without `n_videos`, regenerate sending no `n_videos`, the create request, import mode, the notes, and restoring an old draft.
- Percent values must not be hidden by the preset cap or turned into Auto by the number conversion. The share is
  resolved before `clampMediaCount` (import, which would read `'30%'` as 30) and `mediaCountForRequest` (create).
- Update the unit and e2e tests that use the 1, 3 and 5 presets.
- One real generation with a share, checking the number of presenter slots.

## Left to the builder
Component split and exact wording.
