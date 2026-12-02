# PowerPoint import fidelity — data-only pass (2026-12-02)

Problem: "From PowerPoint" decks differ from the source deck (seen on
`IFRS 3-BUSINESS COMBINATION-MARZO 2016 -v2.pptx`, deck 78022a64…; deck slide 7 = PPTX slide 5).
The external pptx-to-json converter (`presentation-export/runner.mjs`) drops several PowerPoint
features. We cannot change it, so we correct its output from the PPTX XML.

## Constraints
- Only the deck import path (`services/pptx_import/service.py::build_imported_deck`) calls the new
  pass. Template import (`template.py`), font previews and the shared converter wrapper
  (`export_task_service.py`) are untouched.
- Output uses only fields the element model, Vue renderer and editor already support. No schema,
  renderer, editor, export or Docker change.
- Each fix has a strict precondition (it only fills what the converter left out) and the pass
  never fails an import: any error → that slide keeps the converter output, logged.
- Existing decks are not rewritten (imported decks are never rebuilt); re-import to benefit.

## In scope (new module `services/pptx_import/fidelity.py`)
1. Text colour from the shape style (`p:style/a:fontRef`) when no run sets a colour.
2. Outline colour/width from `a:lnRef` + theme line styles when `a:ln` leaves them unset.
3. Arrowheads (`a:headEnd`/`a:tailEnd`) → top-level `start_marker`/`end_marker` (the field the
   editor's line control reads) when the converter dropped them.
4. Preset geometry for shapes the converter turned into rectangles: arrows (4 directions,
   left-right, up-down), roundRect / flowChartAlternateProcess (`corner_radii`), plus,
   mathMultiply, star4, star5. Unrotated shapes only.
5. Elbow connectors (bentConnector2/3) → their real open path.
6. Text box insets (inherited from layout/master or OOXML defaults) and inherited vertical anchor
   (e.g. master title `anchor="b"`), only where the converter did not apply them.
7. Wingdings / Symbol private-use characters → Unicode equivalents (known glyphs only).
8. The shrink PowerPoint stored (`a:normAutofit fontScale` / `lnSpcReduction`) applied to font
   sizes and line height.
9. Middle/bottom anchoring is applied only when a generous estimate says the text fits its box
   (and never on boxes PowerPoint shrank): overflowing text would otherwise grow off the slide.

## Status (2026-12-02)
Built in `services/pptx_import/fidelity.py`, called from `build_imported_deck`; 21 unit tests.
IFRS deck dry run: 126 elements corrected, output validates with `RawSlideLayouts`; renders show
real arrows, stars, ×/plus, rounded boxes, arrowheads, white text on dark boxes, the elbow rule.
Measured overflows 12 → 18: text boxes are now (correctly) inset, and substitute fonts are wider
than Century Gothic; expected to drop once fonts are handled.

## Deferred (need code rewrites or system changes)
- ~~Per-paragraph alignment and paragraph spacing~~: done in a second pass (with bullets, indents and shape+text containers), see `docs/superpowers/specs/2026-12-02-text-paragraphs-design.md`.
  in the text model, renderer, editor run handling, PPTX export and LLM schemas.
- Live autofit (shrinking text the converter's fonts make overflow); only PowerPoint's stored
  shrink is applied.
- Upload preview thumbnails (`fonts_and_slides_preview.py`) do not run the pass.
- Font embedding / metric-compatible substitutes: needs font loading in renderer and export.
- WMF/EMF pictures → PNG: needs LibreOffice/ImageMagick in dev and prod images.
- Smiley face and other multi-part presets: no single-element form (group or SVG image).
- Rotated preset shapes; bullet leaking onto slide-number placeholders.

## Verification
- Unit tests with generated PPTX fixtures (`tests/unit/test_pptx_import_fidelity.py`).
- Existing pptx import / template tests stay green.
- Run the pass on the IFRS deck's cached converter output, validate with `RawSlideLayouts`, render
  before/after with `render_deck.mjs` and compare against the PPTX.
