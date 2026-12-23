"""Parse Standard-mode outline responses into the expected JSON payload.

Some OpenAI-compatible providers ignore ``response_format`` and return plain
Markdown instead of the requested JSON object. The normal JSON path stays
first; only when that fails do these helpers extract fenced JSON or convert a
clear Markdown outline (``##`` headings) into ``{"slides": [{"content": ...}]}``.
"""

import json
import re
from typing import Any, Iterator, Optional

import dirtyjson
from pydantic import ValidationError

from constants.presentation import MAX_NUMBER_OF_SLIDES
from models.presentation_outline_model import PresentationOutlineModel
from utils.outline_limits import normalize_outline_payload
from utils.outline_markdown import restore_flattened_markdown

_FENCE_LINE = re.compile(r"^[ \t]{0,3}(`{3,}|~{3,})(.*)$")
_HEADING_LEVEL_TWO = re.compile(r"^[ \t]{0,3}##(?!#)[ \t]+(\S.*?)(?:[ \t]+#+)?[ \t]*$")


class OutlineParseError(ValueError):
    """Raised when an outline response cannot be parsed or validated."""


def _load_json_payload(
    value: str, *, require_slides: bool = False
) -> Optional[dict[str, Any]]:
    text = (value or "").strip()
    if not text:
        return None

    parsed: Any = None
    try:
        parsed = json.loads(text)
    except (TypeError, ValueError):
        try:
            parsed = dirtyjson.loads(text)
        except Exception:
            return None

    if isinstance(parsed, dict):
        payload = dict(parsed)
        if require_slides and "slides" not in payload:
            return None
        return payload
    if isinstance(parsed, list):
        return {"slides": parsed}
    return None


def _iter_fenced_blocks(text: str) -> Iterator[str]:
    lines = text.splitlines()
    index = 0
    while index < len(lines):
        opening = _FENCE_LINE.match(lines[index])
        if not opening:
            index += 1
            continue
        marker = opening.group(1)
        fence_char, fence_length = marker[0], len(marker)
        index += 1
        block: list[str] = []
        while index < len(lines):
            closing = _FENCE_LINE.match(lines[index])
            if (
                closing
                and closing.group(1)[0] == fence_char
                and len(closing.group(1)) >= fence_length
                and not closing.group(2).strip()
            ):
                index += 1
                break
            block.append(lines[index])
            index += 1
        yield "\n".join(block)


def _iter_markdown_lines(text: str) -> Iterator[tuple[str, bool]]:
    fence_char: Optional[str] = None
    fence_length = 0
    for line in text.splitlines():
        match = _FENCE_LINE.match(line)
        if match:
            marker = match.group(1)
            if fence_char is None:
                fence_char, fence_length = marker[0], len(marker)
                yield line, True
                continue
            if (
                marker[0] == fence_char
                and len(marker) >= fence_length
                and not match.group(2).strip()
            ):
                fence_char, fence_length = None, 0
                yield line, True
                continue
        yield line, fence_char is not None


def markdown_outline_to_payload(text: str) -> Optional[dict[str, Any]]:
    """Convert a Markdown outline with level-2 headings into a slide payload.

    Only real ``##`` headings outside fenced code blocks mark a new slide.
    Level-3+ headings, tables, lists, numbers, line breaks and code blocks stay
    inside the slide they belong to. A standalone presentation title before the
    first ``##`` heading is ignored instead of becoming an extra slide.
    """
    source = (text or "").strip()
    if not source:
        return None
    if "\n" not in source:
        source = restore_flattened_markdown(source)

    slides: list[str] = []
    current: Optional[list[str]] = None
    for line, in_code_block in _iter_markdown_lines(source):
        if not in_code_block:
            heading = _HEADING_LEVEL_TWO.match(line)
            if heading:
                if current is not None:
                    slides.append("\n".join(current).strip())
                current = [f"## {heading.group(1).strip()}"]
                continue
        if current is not None:
            current.append(line)

    if current is not None:
        slides.append("\n".join(current).strip())

    slides = [slide for slide in slides if slide]
    if not slides:
        return None
    return {"slides": [{"content": slide} for slide in slides]}


def parse_outline_response(text: str) -> Optional[dict[str, Any]]:
    """Return an outline payload for valid JSON, fenced JSON, or Markdown."""
    source = (text or "").strip()
    if not source:
        return None

    payload = _load_json_payload(source)
    if payload is not None:
        return payload

    fenced_blocks = list(_iter_fenced_blocks(source))
    for block in fenced_blocks:
        payload = _load_json_payload(block, require_slides=True)
        if payload is not None:
            return payload

    payload = markdown_outline_to_payload(source)
    if payload is not None:
        return payload

    for block in fenced_blocks:
        payload = markdown_outline_to_payload(block)
        if payload is not None:
            return payload

    return None


def validate_outline_payload(
    payload: dict[str, Any],
    *,
    max_slides: int = MAX_NUMBER_OF_SLIDES,
) -> PresentationOutlineModel:
    try:
        return PresentationOutlineModel(
            **normalize_outline_payload(payload, max_slides)
        )
    except ValidationError as exc:
        raise OutlineParseError(
            "The AI returned invalid presentation outlines. Please try again."
        ) from exc


def parse_presentation_outline(
    text: str,
    *,
    max_slides: int = MAX_NUMBER_OF_SLIDES,
) -> PresentationOutlineModel:
    payload = parse_outline_response(text)
    if payload is None:
        raise OutlineParseError(
            "The AI returned invalid presentation outlines. Please try again."
        )
    return validate_outline_payload(payload, max_slides=max_slides)
