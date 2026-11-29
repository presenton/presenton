# Assessment rubric and scorecard

The independent reviewer (see `reviewer-prompt.md`) scores every rendered slide and the
deck as a whole, then `deck.py gate` decides whether the fix loop stops. Scores are
integers from 1 to 5. **The pass bar is 4 on every dimension.**

## Scorecard (the reviewer writes exactly this shape)

```json
{"round": 1,
 "slides": [{"index": 0,
             "scores": {"message": 4, "accuracy": 5, "density": 4, "visual": 4, "layout_fit": 4, "consistency": 5},
             "unsourced_claims": [],
             "issues": [{"problem": "Headline is a topic, not a takeaway", "fix": "Say 'Decks narrate themselves in 27 languages'", "tool": "edit"}]}],
 "deck": {"scores": {"narrative": 4, "audience_fit": 4, "cta": 4, "pacing": 4, "redundancy": 4},
          "issues": []}}
```

- `tool` names the fix path: `edit` (rewrite content), `slide-edit` (wrong layout), `visual`
  (replace or refit an image, chart or diagram), `notes` (speaker note).
- Every slide that was rendered must appear. A missing slide fails the gate.

## Hard gate: unsourced claims

Every number, percentage, price, date, customer name, ranking or factual claim on a slide
(text, chart data, table cell or image caption) must trace to an entry in `sources.md`.
Put each one that doesn't in `unsourced_claims`. **Any unsourced claim fails the slide,
whatever its scores.** The fix is to remove the claim or replace it with a sourced one.
Never "find a source" after the fact for a number the generator invented.

## Slide dimensions

| dimension | 2 (fails) | 4 (pass) | 5 (excellent) |
|---|---|---|---|
| `message` | Topic label as headline ("Features"); no clear point | Headline states the takeaway; the body supports it | One sharp, memorable claim the audience could repeat |
| `accuracy` | Contradicts the sources or the product; wrong names | Everything matches `sources.md` and the product | Precise, current, specific (real names, real numbers) |
| `density` | Wall of text, more than ~45 words of body, or tiny type | Scannable: 3–5 short points, readable at a glance | Minimal words, maximum signal; nothing to cut |
| `visual` | Missing, generic stock that adds nothing, blurry, or private data visible | Relevant visual that supports the point, crisp, cropped to the subject | The visual *is* the argument (real UI, real data chart) |
| `layout_fit` | Content fights the layout: empty slots, sample text left, cramped | Layout suits the content type (chart for data, steps for process) | Layout makes the content clearer than prose would |
| `consistency` | Tone, terms or style clash with the rest of the deck | Same voice, terms and visual treatment as its neighbours | Reinforces the deck's through-line |

Leftover template sample text ("Pitch Deck", "John Doe", "Add a short subtitle…") is
`layout_fit` ≤ 2 and an issue with `tool: edit`.

## Deck dimensions

| dimension | 2 | 4 | 5 |
|---|---|---|---|
| `narrative` | Slides in arbitrary order; no arc | Follows the chosen arc (`narratives.md`); each slide earns its place | Builds tension and pays it off |
| `audience_fit` | Wrong level (jargon for buyers, fluff for engineers) | Speaks to the brief's audience and their decision | Anticipates the audience's objections |
| `cta` | No ask, or a vague one | Clear next step on the closing slide | Specific, low-friction, time-bound ask |
| `pacing` | Too long or too short for the brief; uneven depth | Length matches the brief; depth matches importance | Every slide is the right size |
| `redundancy` | Same point made on 3+ slides | Each point made once (the summary may recap) | Tight; nothing repeats |

## Stop rule

Stop when `deck.py gate <scorecard> <render-report>` passes. That means no unsourced claims,
every slide and deck dimension ≥ 4, every rendered slide scored, and 0 measured render issues.
Otherwise run another fix round, up to **3 rounds**. After round 3, stop anyway and report
what is still below the bar, slide by slide, with the reviewer's issues.
