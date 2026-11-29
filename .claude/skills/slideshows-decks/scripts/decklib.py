"""Pure helpers for deck.py: no network, no environment. Everything here is unit-tested."""

from __future__ import annotations

from typing import Any, Iterator

MAX_SLIDES = 50  # servers/fastapi/constants/presentation.py MAX_NUMBER_OF_SLIDES


def _layout_list(template: dict) -> list[dict]:
    layouts = template.get("layouts") or []
    if isinstance(layouts, dict):
        layouts = layouts.get("layouts") or []
    return [l for l in layouts if isinstance(l, dict)]


def _has_video_placeholder(node: Any) -> bool:
    if isinstance(node, dict):
        if node.get("video_placeholder") is True:
            return True
        return any(_has_video_placeholder(v) for v in node.values())
    if isinstance(node, list):
        return any(_has_video_placeholder(v) for v in node)
    return False


def layout_rows(template: dict) -> list[tuple[str, str, bool]]:
    """(layout id, description, has an avatar video slot) for every layout of a template."""
    return [
        (str(l.get("id", "")), " ".join(str(l.get("description") or "").split()), _has_video_placeholder(l))
        for l in _layout_list(template)
    ]


ASSET_KEYS = {"image_url", "image_prompt", "icon_url", "icon_query", "__image_url__", "__image_prompt__",
              "__icon_url__", "__icon_query__", "url", "prompt"}


def _text_leaves(node: Any) -> Iterator[str]:
    if isinstance(node, dict):
        for k, v in node.items():
            if k in ASSET_KEYS or k.startswith("__"):
                continue
            yield from _text_leaves(v)
    elif isinstance(node, list):
        for v in node:
            yield from _text_leaves(v)
    elif isinstance(node, str) and node.strip():
        yield " ".join(node.split())


def first_text(content: Any, limit: int = 60) -> str:
    for text in _text_leaves(content):
        return text[:limit]
    return ""


def summarise_deck(deck: dict) -> list[str]:
    """Human-readable lines: a header, a theme line, then one line per slide in index order."""
    slides = sorted(deck.get("slides") or [], key=lambda s: s.get("index", 0))
    lines = [
        f'deck {deck.get("id")} "{deck.get("title") or ""}" source={deck.get("source") or "generated"} '
        f'slides={len(slides)}',
        f'theme: {"set" if deck.get("theme") else "none"}',
    ]
    for s in slides:
        text = first_text(s.get("content")).replace('"', "'")
        lines.append(f'{s.get("index", "?"):>2} {str(s.get("layout", "")):<34} "{text}"')
    return lines
