# Text paragraphs, shape containers and bullets for imported decks — design (2026-12-02)

Follow-up to `docs/superpowers/plans/2026-12-02-pptx-import-fidelity.md`. The user chose (2026-12-02):
extend the text model with paragraph properties; merge rectangle/rounded shapes with their text into
one `container`; real bullets. Fonts and WMF pictures are out of scope.

## Problem
A template-v2 `text` element has one `alignment` and a flat list of runs; `"\n"` inside run text is
the only structure. Imported PowerPoint text mixes alignments (left body with a centred line), uses
paragraph spacing, hanging indents and bullets. The converter flattens all of it: bullets become
literal prefixes ("• 7", Wingdings "q costi…"), spacing and per-paragraph alignment are lost.
Shapes with text import as a fill vector plus a separate text box that the editor moves separately.

## 1. Model: `Text.paragraphs` (optional, backward compatible)

```python
class ParagraphBullet(BaseModel):
    char: Optional[str] = None            # glyph drawn before the paragraph ("•", "▪", "➢", "–")
    number: Optional[Literal["arabic-period", "arabic-paren", "alpha-lower-period",
                             "alpha-upper-period", "roman-lower-period", "roman-upper-period"]] = None
    start_at: Optional[int] = None
    color: Optional[str] = None
    size: Optional[float] = None          # relative to the paragraph's text size, 1.0 = same
    font_family: Optional[str] = None

class Paragraph(BaseModel):
    alignment: Optional[HorizontalAlignment] = None   # overrides Text.alignment.horizontal
    indent: Optional[float] = None        # px, left edge of the text (PowerPoint marL)
    first_line: Optional[float] = None    # px, first line offset from indent; negative = hanging
    space_before: Optional[float] = None  # px
    space_after: Optional[float] = None   # px
    bullet: Optional[ParagraphBullet] = None
    continues: Optional[bool] = None      # soft line break: same paragraph as the line before

class Text(BaseModel):
    ...
    paragraphs: Optional[list[Paragraph]] = None
```

- **Indexing:** `paragraphs[i]` describes line `i` of the runs' text split on `"\n"`. A soft line
  break (`<a:br>`) is a line with `continues: true` (no spacing, no bullet, same alignment), so every
  consumer that ignores `paragraphs` still shows the same line breaks as today.
- **Mismatch rule:** if `len(paragraphs)` differs from the number of lines, every renderer ignores
  `paragraphs` and renders as today. Code that rewrites runs without knowing about paragraphs
  (chat, content filling, markdown normalisation) can therefore never produce broken output.
- **LLM schemas:** removed from `slide_layout_llm_json_schema()` (layout generation must not see or
  emit it; keeps the grammar small). The content-filling schema is hand-written and unaffected.

## 2. Rendering
- **HTML renderer** (`frontend/src/render/legacy/lib/template-v2-json-to-html.ts`, used by the
  editor canvas, viewer and playback): when paragraphs apply, runs are split into lines and grouped
  into paragraph blocks; each block is a `div` with `text-align`, `margin-top/bottom`,
  `padding-left: indent`, `text-indent: first_line`; `continues` lines join with `<br>`; the bullet
  is an inline-block of width `-first_line` (or a default gap) holding the glyph or number.
  Vertical anchoring stays on the outer box.
- **Export** (`servers/nextjs/lib/template-v2-json-to-html.ts`, the `/pdf-maker` page used for
  PDF/PPTX export and video composition): the same change, or exported files fall back to today's
  rendering. The user approved (2026-12-02) changing only this renderer copy and its text helper in
  `servers/nextjs`; nothing else there.
- **Previews made by export-core** (`json-to-image(s)`, external package): ignore the field and
  render as today. Acceptable.

## 3. Editor
- **Measurement/layout** (`template-v2-text.ts`: `layoutRichText`, `layoutRenderTextRuns`,
  `textVisualLocalBox`, height measurement in `template-v2-text-editing.ts`, `flowLayout` estimate):
  per-line alignment, indent and spacing when paragraphs apply.
- **Inline editing (Tiptap, `slide-editor/tiptapRuns.ts`)**: `runsToDoc` makes one Tiptap paragraph
  per paragraph block (its own `textAlign`), `continues` lines as hard breaks; `docToRuns` rebuilds
  runs and `paragraphs` from the document: existing paragraphs keep their properties by position,
  a paragraph created with Enter copies the one it was split from, deleted ones are dropped.
- **Run rewrites** (`setRawTextRunsContent`, `setRawTextContent`, `mergeFont`, markdown
  normalisation): keep `paragraphs` when the line count is unchanged; otherwise reconcile by line
  diff, or drop it (falls back to element alignment) when no mapping is possible.
- **Inspector alignment**: while editing, applies to the selected paragraphs; on a selected element,
  sets `alignment.horizontal` and clears per-paragraph alignment.
- **TypeScript types** (`types.ts`, regenerated `api/schema.d.ts`).

## 4. Import (`services/pptx_import/fidelity.py`)
- **Paragraph properties** resolved per property along PowerPoint's chain: `a:pPr` → shape
  `a:lstStyle` → layout/master placeholder `a:lstStyle` → master `p:txStyles` (title/body) or
  presentation `p:defaultTextStyle` (other shapes), at the paragraph's `lvl`. Units: EMU → px with
  the canvas scale; `spcPts` (1/100 pt) → px; `spcPct` → % of 1.2 × the paragraph's font size.
- **Mapping onto converter runs**: the converter's runs keep their resolved fonts; they are split at
  the XML paragraph and `<a:br>` boundaries by walking the XML text through the converter text. A
  converter bullet prefix ("• ", "q ") is removed. If the text does not line up, the element is left
  as converted.
- **Bullets**: `buChar` (+ `buFont`, Wingdings/Symbol mapped to Unicode with the existing table),
  `buAutoNum` → `number`/`start_at`, `buClr`, `buSzPct`; `buNone` → none.
- **Containers**: a `rect`, `roundRect` or `flowChartAlternateProcess` shape whose fill vector and text
  element both matched it, unrotated, becomes one `container`: the shape's position/size, `fill`,
  `stroke`, `border_radius` (rounded presets), `padding` = text insets, `alignment.vertical` = anchor,
  `child` = the text element without position (fills the content box). Other presets stay as vector +
  text. Only if the editor can select and inline-edit a container's text child; otherwise skipped.

## Compatibility
- Old data: no `paragraphs` → unchanged behaviour everywhere.
- Imported decks are never rebuilt from templates (existing guards). Chat/AI edits that rewrite runs
  trigger the mismatch fallback rather than corrupting layout.
- Existing imported decks change only if re-imported.

## Testing
- Backend: model validation (with/without paragraphs), LLM schema excludes the field, import
  resolver on generated PPTX fixtures (alignment mix, spacing, hanging bullets, autonumber, soft
  breaks, container merge), IFRS deck dry run + renders.
- Frontend: vitest for the HTML renderer (paragraph blocks, mismatch fallback), Tiptap round-trip
  (paragraph props survive edit, Enter copies, delete drops), measurement.
- Visual: render the IFRS deck before/after; inline-edit a container text and a mixed-alignment box
  in the Vue app.

## Out of scope
Fonts, WMF/EMF, smiley/multi-part presets, rotated presets, live autofit.

## Status (2026-12-02)

Built and committed on `dev`. On the IFRS deck: 40 of 104 text boxes get `paragraphs` (the rest are
single-style and need none), 25 shape+text pairs become containers, every layout validates.
A merged card's text keeps a size (the card's content box) and its own vertical anchor, with no
position: the Next.js export renderer draws a sizeless flow child one line wide, and presenter
placement only sees content with a box. Verified live: re-import on the rebuilt stack and a PDF export
(paragraph alignment, bullets and wrapped, centred card text); inline-editing a card's text keeps its
frame relative to the card (`frontend/tests/unit/slide-editor/containerTextEdit.test.ts`). The
paragraph resolver also reads the theme's `objectDefaults` (spDef/txDef) and tolerates empty
paragraphs and a leading soft break the converter drops.
