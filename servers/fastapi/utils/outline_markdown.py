"""Read and repair outline Markdown that a model wrote on a single line.

Some models (seen with DeepSeek V4.1 Flash) return a whole outline slide on
one line: the ``## title`` runs straight into the body ("## Quarterly Team
ReviewThe team closed ..."), a table (``| a | b | |---|---|``) or a list
(``- one - two``). These helpers find where the heading ends and put tables
and lists back on their own lines. They only use the shape of the text, so
they stay conservative: when no clear boundary is found the text is left as
it is.
"""

import re
from typing import Optional

# Lowercase words that also appear inside Title Case headings ("Growth of
# Urban Cycling", "What is AI"), so they don't show that a sentence started.
_TITLE_SMALL_WORDS = frozenset(
    {
        "a", "an", "and", "are", "as", "at", "be", "but", "by", "for", "from",
        "in", "into", "is", "nor", "of", "on", "onto", "or", "over", "per",
        "so", "the", "to", "up", "via", "vs", "was", "were", "with", "yet",
    }
)
# Words that open a sentence and may be followed by a number ("The 2,290
# hours ...", "In 2026, the company ...").
_SENTENCE_OPENERS = frozenset(
    {
        "a", "after", "across", "an", "at", "by", "during", "each", "every",
        "for", "in", "it", "its", "our", "over", "since", "that", "the",
        "these", "this", "those", "we",
    }
)
_WORD_STRIP = "\"'“”‘’()[]{}.,;:!?—–-"
_NUMBER = re.compile(r"[$€£]?\d[\d,.:%/–-]*\w{0,2}")
_SENTENCE_END = re.compile(r"[.!?][\"'’”)\]]*(?=\s|$)")
# A lowercase-to-uppercase join inside a word where the newline between the
# heading and the body was dropped ("SummaryMarrowfield", "CoffeeA", "2026Marrowfield").
_GLUED_SENTENCE = re.compile(
    r"(?:(?<=[a-z]{3})|(?<=\d{4}))(?=[A-Z](?:[a-z]|\s|$))"
)
_DASH_THEN_PROSE = re.compile(r"\s[—–]\s+(?=[a-z])")

# Where a heading line ends: a Markdown line break (2+ spaces), a <br>, the
# start of an HTML block or the next inline heading ("## Title ## Overview").
_INLINE_BREAK = re.compile(
    r"\s{2,}|<br\s*/?>|<(?:table|thead|tbody|tr|p|div|ul|ol)\b|\s(?=#{1,6}\s)",
    re.IGNORECASE,
)
_INLINE_BREAK_SPLIT = re.compile(r"\s{2,}|<br\s*/?>|\s(?=#{1,6}\s)", re.IGNORECASE)
_TABLE_SEPARATOR = re.compile(r"\|(?:\s*:?-{3,}:?\s*\|)+")
_BULLET = re.compile(r"(?:^|(?<=\s))([-*+•])\s+(?=\S)")
_NUMBERED_ITEM = re.compile(r"(?:^|(?<=\s))(\d{1,2})[.)]\s+(?=\S)")
_TRAILING_SEPARATOR_CHARS = frozenset("-–—:;,|")


def _strip_trailing_separators(text: str) -> str:
    """Drop trailing whitespace and separator punctuation in linear time (a
    `[...]+$` regex is quadratic on long runs of whitespace)."""
    end = len(text)
    while end and (text[end - 1].isspace() or text[end - 1] in _TRAILING_SEPARATOR_CHARS):
        end -= 1
    return text[:end]
# "With only 3 slides, this would be too long. Instead use: ## ..." -- the
# model talking about the task instead of writing the slide.
_SLIDE_COUNT_COMMENTARY = re.compile(
    r"\s*\b(?:With|Since|Given|Because)\s+(?:there\s+(?:are|is)\s+)?(?:only|just)\s+"
    r"\d+\s+slides?\b[^.!?\n]*[.!?]?(?:\s*Instead,?\s+use\s*:[^\n]*)?",
    re.IGNORECASE,
)


def _clean_word(word: str) -> str:
    return word.strip(_WORD_STRIP)


def _is_number(word: str) -> bool:
    return bool(_NUMBER.fullmatch(word))


def _starts_sentence(words: list[str], max_capitalized: int) -> bool:
    """Whether ``words`` read like the start of a sentence, not of a title.

    The first word is capitalized (or a number); within the next few words a
    lowercase word that is not a Title Case small word must follow, with at
    most ``max_capitalized`` capitalized words in between. Numbers count only
    after a lowercase word ("Use a 1:16 ratio", not "Summary 2026 ...") or a
    sentence opener ("The 2,290 hours").
    """
    capitalized = 0
    opener = _clean_word(words[0]).lower() in _SENTENCE_OPENERS
    seen_lowercase = opener
    for word in words[1:4 + max_capitalized]:
        if word in {"—", "–", "-"}:
            return False
        cleaned = _clean_word(word)
        if not cleaned:
            continue
        if _is_number(cleaned):
            if not seen_lowercase:
                return False
            if word.endswith(","):
                return True
            continue
        if cleaned[0].islower():
            if cleaned.lower() not in _TITLE_SMALL_WORDS:
                return True
            seen_lowercase = True
            continue
        if opener and capitalized == 0 and word.endswith(","):
            return True  # "In Amsterdam, cyclists ..."
        capitalized += 1
        if capitalized > max_capitalized:
            return False
    return False


def _sentence_start(text: str) -> Optional[int]:
    """Index where a body sentence starts inside a heading line, if any."""
    if not _SENTENCE_END.search(text):
        return None

    # "Challenges and Blockers — a review of the quarter's issues: ..."
    dash = _DASH_THEN_PROSE.search(text)
    limit = dash.start() if dash else len(text)

    tokens = list(re.finditer(r"\S+", text))
    words = [token.group(0) for token in tokens]
    for index, token in enumerate(tokens):
        if token.start() >= limit:
            break
        word = token.group(0)
        # A newline dropped between heading and body: "ReviewThe team ...".
        for glued in _GLUED_SENTENCE.finditer(word):
            rest = [word[glued.start():]] + words[index + 1:]
            if _starts_sentence(rest, max_capitalized=1):
                return token.start() + glued.start()
        if index == 0:
            continue
        cleaned = _clean_word(word)
        if not cleaned or not (cleaned[0].isupper() or _is_number(cleaned)):
            continue
        # Headings end before the first lowercase word of a sentence, so a
        # candidate after one ("Challenges and Blockers", "under 4 hours") is
        # inside the heading or inside the body.
        if _clean_word(words[index - 1])[:1].islower():
            continue
        if _starts_sentence(words[index:], max_capitalized=0):
            return token.start()
    return dash.start() if dash else None


def _drop_repeated_tail(heading: str) -> tuple[str, str]:
    """Split off a trailing phrase that already appears earlier in the heading.

    "... Observatory 2026 Annual Summary Report Osterveld Observatory" is the
    heading followed by the subject of the body's first sentence.
    """
    words = heading.split()
    keys = [_clean_word(word).lower() for word in words]
    for size in range(len(words) // 2, 0, -1):
        if size == 1 and not words[-1][:1].isupper():
            continue
        tail = keys[-size:]
        head = keys[:-size]
        if any(head[i:i + size] == tail for i in range(len(head) - size + 1)):
            return " ".join(words[:-size]), " ".join(words[-size:])
    return heading, ""


def _bullets(text: str) -> list[re.Match[str]]:
    # "5 - 10%" is a range, not two list items.
    return [
        match
        for match in _BULLET.finditer(text)
        if not (
            text[: match.start()].rstrip()[-1:].isdigit()
            and text[match.end(): match.end() + 1].isdigit()
        )
    ]


def _first_list_marker(text: str) -> Optional[int]:
    bullets = _bullets(text)
    if bullets and (bullets[0].group(1) == "•" or len(bullets) >= 2):
        return bullets[0].start()
    numbers = list(_NUMBERED_ITEM.finditer(text))
    if len(numbers) >= 2 and [m.group(1) for m in numbers[:2]] == ["1", "2"]:
        return numbers[0].start()
    return None


def split_heading_line(text: str) -> tuple[str, str]:
    """Split a heading line into the heading and whatever the model ran into it.

    ``text`` is the heading without its leading ``#`` marks. Returns
    ``(heading, rest)``; ``rest`` is empty when the line is only a heading.
    """
    text = text.strip()
    cut = len(text)

    match = _INLINE_BREAK.search(text)
    if match:
        cut = match.start()
    if _TABLE_SEPARATOR.search(text) and "|" in text[:cut]:
        cut = text.index("|")
    list_start = _first_list_marker(text[:cut])
    if list_start is not None and list_start > 0:
        cut = list_start

    heading, rest = text[:cut], text[cut:]
    sentence_start = _sentence_start(heading)
    if sentence_start:
        heading, rest = heading[:sentence_start], heading[sentence_start:] + rest
        heading, repeated = _drop_repeated_tail(heading)
        if repeated:
            rest = f"{repeated} {rest}"

    heading = _strip_trailing_separators(heading.strip())
    if not heading:
        return text, ""
    return heading, re.sub(r"^[—–]\s*", "", rest.strip())


def strip_slide_count_commentary(content: str) -> str:
    """Remove a sentence where the model comments on the number of slides."""
    stripped = _SLIDE_COUNT_COMMENTARY.sub("", content or "").strip()
    return stripped or content


def _restore_table(text: str) -> Optional[list[str]]:
    separator = _TABLE_SEPARATOR.search(text)
    if not separator:
        return None
    before = text[: separator.start()].rstrip()
    if not before.endswith("|"):
        return None

    header_start = before.index("|")
    body = re.match(r"\s*(\|.*\|)", text[separator.end():])
    rows_text = body.group(1) if body else ""
    after = text[separator.end() + (body.end() if body else 0):]

    rows = [before[header_start:], separator.group(0)]
    if rows_text:
        rows.extend(re.sub(r"\|\s+\|", "|\n|", rows_text).split("\n"))
    return [before[:header_start].strip(), "\n".join(rows), after.strip()]


def _restore_list(text: str) -> Optional[list[str]]:
    start = _first_list_marker(text)
    if start is None:
        return None

    bullets = _bullets(text)
    numbered = not bullets or bullets[0].start() != start
    if numbered:
        markers = list(_NUMBERED_ITEM.finditer(text, start))
    else:
        markers = [match for match in bullets if match.group(1) == bullets[0].group(1)]

    ends = [match.start() for match in markers[1:]] + [len(text)]
    items = [
        text[match.end():end].strip() for match, end in zip(markers, ends)
    ]
    lines = [
        f"{number}. {item}" if numbered else f"- {item}"
        for number, item in enumerate((item for item in items if item), start=1)
    ]
    return [text[:start].strip(), "\n".join(lines)]


def _restore_block(text: str) -> list[str]:
    text = text.strip()
    if not text:
        return []

    heading = re.match(r"(#{1,6})\s*(.*)$", text)
    if heading:
        title, rest = split_heading_line(heading.group(2))
        return [f"{heading.group(1)} {title}", *_restore_block(rest)]

    for restore in (_restore_table, _restore_list):
        parts = restore(text)
        if parts:
            before, restored, after = (parts + [""])[:3]
            return [*_restore_block(before), restored, *_restore_block(after)]
    return [text]


def restore_flattened_markdown(content: str) -> str:
    """Put the line breaks back into outline Markdown written on one line.

    Content that already has line breaks is returned unchanged.
    """
    text = (content or "").strip()
    if not text or "\n" in text:
        return content

    blocks: list[str] = []
    for part in _INLINE_BREAK_SPLIT.split(text):
        blocks.extend(_restore_block(part))
    return "\n\n".join(block for block in blocks if block)
