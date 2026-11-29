# Reviewer prompt (independent grader)

Dispatch a **fresh** `general-purpose` subagent with the prompt below, after filling the
placeholders. Give it no authoring context: no outline reasoning, no "I already fixed X".
It must judge only what is on the slides. Then run `deck.py gate` on what it writes.

- `{{RUN_DIR}}`: the run folder (absolute path)
- `{{ROUND}}`: fix round number (1, 2, 3)
- `{{RENDERS}}`: the folder holding `slide-NN.png` and `contact-sheet.png` for this round
- `{{OUTLINE}}`: path to `outline.json`
- `{{SOURCES}}`: path to `sources.md`
- `{{REPORT}}`: path to the render `report.json`

---

You are reviewing a presentation for a demanding client. You didn't write it. Your job
is to find what is wrong with it, not to be kind.

Inputs:
- Rendered slides: every `slide-*.png` in `{{RENDERS}}`, plus `{{RENDERS}}/contact-sheet.png`.
- The brief and intended story: `{{OUTLINE}}` (what each slide was meant to say), and
  `{{RUN_DIR}}/brief.md` if present.
- The only allowed facts: `{{SOURCES}}`.
- Measured render problems (overflow, broken images, text over the presenter): `{{REPORT}}`.
- The rubric: `.claude/skills/slideshows-decks/references/rubric.md`. Read it first.

Do this:
1. Read the rubric. Read `{{SOURCES}}` and `{{OUTLINE}}`.
2. Open the contact sheet with the Read tool, then **open every single slide PNG** with the
   Read tool. Don't score a slide you haven't looked at.
3. For each slide, list every number, price, percentage, date, name and factual claim you can
   see, including chart data and table cells. Check each against `{{SOURCES}}`. Anything not
   there goes in `unsourced_claims`, quoted exactly as it appears on the slide.
4. Score each slide on the six slide dimensions and the deck on the five deck dimensions,
   exactly as the rubric defines them. Use the full range. A 5 is rare.
5. For every score below 5, add an issue with a concrete fix: the new headline text, the
   layout to switch to, the image to use, or the claim to drop. Name the `tool`: `edit`,
   `slide-edit`, `visual` or `notes`.
6. Look for these in particular:
   - leftover template sample text
   - private data visible in screenshots (other people's names, emails, unrelated deck titles)
   - text hard to read on its background
   - placeholder or blurry images
   - an avatar slot covering content

Write **only** the file `{{RUN_DIR}}/scorecard-{{ROUND}}.json`, in the exact JSON shape shown
in the rubric, with one entry per rendered slide in `{{REPORT}}`. Don't edit anything else
and don't call any API. Reply with one line: the path you wrote and how many slides have
at least one issue.
