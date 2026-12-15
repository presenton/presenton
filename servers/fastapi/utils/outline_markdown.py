"""Read outline Markdown that a model wrote on a single line.

Some models (seen with DeepSeek V4.1 Flash) return a whole outline slide on
one line: the ``## title`` runs straight into the body ("## Quarterly Team
ReviewThe team closed ..."), a table (``| a | b | |---|---|``) or a list
(``- one - two``). These helpers find where the heading ends. They only use
the shape of the text, so they stay conservative: when no clear boundary is
found the text is left as it is.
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
_WORD_STRIP = "\"'“”‘’()[]{}.,;:!?—–-"
_NUMBER = re.compile(r"[$€£]?\d[\d,.:%/–-]*\w{0,2}")
_SENTENCE_END = re.compile(r"[.!?][\"'’”)\]]*(?=\s|$)")
# A lowercase-to-uppercase join inside a word where the newline between the
# heading and the body was dropped ("SummaryMarrowfield", "CoffeeA").
_GLUED_SENTENCE = re.compile(r"(?<=[a-z]{3})(?=[A-Z](?:[a-z]|\s|$))")

# Where a heading line ends: a Markdown line break (2+ spaces), a <br>, the
# start of an HTML block or the next inline heading ("## Title ## Overview").
_INLINE_BREAK = re.compile(
    r"\s{2,}|<br\s*/?>|<(?:table|thead|tbody|tr|p|div|ul|ol)\b|\s(?=#{1,6}\s)",
    re.IGNORECASE,
)
_TABLE_SEPARATOR = re.compile(r"\|(?:\s*:?-{3,}:?\s*\|)+")
_BULLET = re.compile(r"(?:^|(?<=\s))([-*+•])\s+(?=\S)")
_NUMBERED_ITEM = re.compile(r"(?:^|(?<=\s))(\d{1,2})[.)]\s+(?=\S)")
_TRAILING_SEPARATORS = re.compile(r"[\s\-–—:;,|]+$")


def _clean_word(word: str) -> str:
    return word.strip(_WORD_STRIP)


def _is_number(word: str) -> bool:
    return bool(_NUMBER.fullmatch(word))


def _starts_sentence(words: list[str], max_capitalized: int) -> bool:
    """Whether ``words`` read like the start of a sentence, not of a title.

    The first word is capitalized (or a number); within the next few words a
    lowercase word that is not a Title Case small word must follow, with at
    most ``max_capitalized`` capitalized words in between. Numbers count only
    after a lowercase word ("Use a 1:16 ratio", not "Summary 2026 ...").
    """
    capitalized = 0
    seen_lowercase = False
    for word in words[1:4 + max_capitalized]:
        cleaned = _clean_word(word)
        if not cleaned:
            continue
        if _is_number(cleaned):
            if not seen_lowercase:
                return False
            continue
        if cleaned[0].islower():
            if cleaned.lower() not in _TITLE_SMALL_WORDS:
                return True
            seen_lowercase = True
            continue
        capitalized += 1
        if capitalized > max_capitalized:
            return False
    return False


def _sentence_start(text: str) -> Optional[int]:
    """Index where a body sentence starts inside a heading line, if any."""
    if not _SENTENCE_END.search(text):
        return None

    tokens = list(re.finditer(r"\S+", text))
    words = [token.group(0) for token in tokens]
    for index, token in enumerate(tokens):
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
        if _starts_sentence(words[index:], max_capitalized=0):
            return token.start()
    return None


def _drop_repeated_tail(heading: str) -> tuple[str, str]:
    """Split off a trailing phrase that already appears earlier in the heading.

    "... Observatory 2026 Annual Summary Report Osterveld Observatory" is the
    heading followed by the subject of the body's first sentence.
    """
    words = heading.split()
    keys = [_clean_word(word).lower() for word in words]
    for size in range(len(words) // 2, 1, -1):
        tail = keys[-size:]
        head = keys[:-size]
        if any(head[i:i + size] == tail for i in range(len(head) - size + 1)):
            return " ".join(words[:-size]), " ".join(words[-size:])
    return heading, ""


def _first_list_marker(text: str) -> Optional[int]:
    bullets = list(_BULLET.finditer(text))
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

    heading = _TRAILING_SEPARATORS.sub("", heading.strip())
    if not heading:
        return text, ""
    return heading, rest.strip()
