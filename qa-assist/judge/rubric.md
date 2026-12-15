---
rubric_version: 1
---
# Presenton slide rubric

Judge ONE rendered slide image (and, once per deck, the deck as a whole). Be literal: report only
what is visible. Do not judge taste or writing style.

## Per-slide scores (1 = broken, 3 = acceptable, 5 = clean)
- layout: elements inside the slide, aligned, nothing colliding
- readability: text legible, enough contrast, no tiny or clipped text
- visual: images/icons present where the layout expects them, relevant, not broken
- content: slide text is coherent and on the deck's topic

## Issue codes (report every one you see)
| code | severity | meaning |
|---|---|---|
| TEXT_OVERFLOW | major | text runs outside its box or off the slide |
| TEXT_OVERLAP | major | text overlaps other text or an image |
| TEXT_TRUNCATED | major | text visibly cut off mid-word / ends with … where it shouldn't |
| EMPTY_PLACEHOLDER | major | an empty box, "Lorem ipsum", "{{...}}", "undefined", "null", or "Image" placeholder |
| BROKEN_IMAGE | major | missing image, broken-image icon, grey box where a picture should be |
| TITLE_PROBLEM | minor | title contains the subtitle, is a full sentence, or repeats the slide body |
| IRRELEVANT_IMAGE | minor | image clearly unrelated to the slide topic |
| LOW_CONTRAST | minor | text hard to read against its background |
| WRONG_LANGUAGE | major | text not in the requested language |
| DUPLICATE_SLIDE | minor | same content as another slide (deck-level) |
| OFF_TOPIC | blocker | deck is not about the prompt / attached document (deck-level) |
| MISSING_SOURCE_FACTS | major | deck generated from a document never mentions the expected terms (deck-level) |
| RENDER_FAILURE | blocker | slide is blank or an error page |

## Output
Return JSON only, matching the schema you are given. Evidence must quote the visible text or
describe the exact region ("bottom-right image overlaps the third bullet").
