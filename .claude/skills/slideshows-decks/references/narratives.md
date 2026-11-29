# Story arcs

Pick one arc from the brief's goal, then write the outline slide by slide. Rules for every arc:
- **One message per slide.** The headline states the takeaway ("Decks narrate themselves in
  27 languages"), not the topic ("Narration").
- **Every claim is sourced** (`sources.md`). No source means no claim.
- **Length follows the brief.** Without one, aim for 8–12 slides; a 5-minute talk gets 6–8.
- **The presenter avatar** (the product's flagship) works best on the opening, the key turn,
  and the close: 3–5 avatar slides (`n_videos`), not every slide.
- **End on an ask.** The closing slide names one concrete next step.

## Commercial / sales: "buy or try this" (10–12 slides)

| # | job of the slide | typical layout need |
|---|---|---|
| 1 | Title: the promise in one line, and who it is for | title + hero image or avatar |
| 2 | The status quo hurts: the buyer's pain, in their words | text + image, or 3 pain cards |
| 3 | Why now: what changed (AI, remote work, cost) | short bullets or KPI |
| 4 | The solution in one sentence + hero visual | image right (product screenshot) |
| 5–7 | Three capabilities, one per slide: benefit headline, proof screenshot | text + screenshot |
| 8 | How it works: 3–4 steps | process / steps infographic |
| 9 | Proof: real numbers, customers, a case (sourced only) | KPI cards or chart |
| 10 | Why us vs alternatives | comparison table |
| 11 | Plans / packaging (only if sourced) | table or cards |
| 12 | The ask: trial, demo or pilot, with a date or link | closing / CTA |

## Investor pitch (10–12 slides)

Title → Problem → Solution → Product (demo screenshots) → Market size (sourced) →
Business model → Traction (chart) → Competition (table/matrix) → Go-to-market → Team →
Financials and the ask → Closing. The ask slide states the amount and what it buys.

## Product tour / demo (6–10 slides)

Title → "What you will see" (3 points) → one slide per workflow step, each a focused screenshot
with a highlighted control → power features → getting started (steps) → CTA. Screenshots
carry this arc, so capture them in workflow order.

## Report / update (6–10 slides)

Title → TL;DR (3 bullets: result, reason, next) → KPIs (native chart vs target) → highlights →
lowlights and risks (honest) → plan for next period → decisions or asks. Numbers only from the
user's data or files.

## Training / onboarding (8–14 slides)

Title → objectives (what they'll be able to do) → agenda → for each module: concept →
example → try it → recap → quick check (2–3 questions) → resources. Speaker notes do the
teaching; slides stay sparse.

## Turning the arc into `outline.json`

```json
{"arc": "commercial", "audience": "heads of L&D at 200–2000 person companies", "goal": "book a pilot",
 "language": "English", "template": "<template id>", "n_videos": 4,
 "slides": [
   {"n": 1, "headline": "Training decks that present themselves",
    "points": ["Write once, narrated in 27 languages", "A lip-synced presenter on every key slide"],
    "sources": ["S2", "S4"],
    "visual": {"type": "screenshot", "subject": "present mode with avatar", "master": "assets/masters/present.png"},
    "layout_hint": "title with large image", "avatar": true,
    "note_intent": "Open with the cost of re-recording training videos"}
 ]}
```

`slides_markdown` for generation is built from this, one block per slide:

```markdown
# Training decks that present themselves
- Write once, narrated in 27 languages
- A lip-synced presenter on every key slide
Layout: title slide with a large product image.
```
