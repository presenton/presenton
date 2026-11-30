"""Render a presenter layout candidate: once empty, once with a person in the slot."""

from __future__ import annotations

import asyncio
import copy
from pathlib import Path
from typing import Any

from services.export_task_service import EXPORT_TASK_SERVICE
from templates.fonts_and_slides_preview import _css_string, _font_face_css_for_local_fonts
from templates.v2.models.layouts import SlideLayout
from utils.asset_directory_utils import resolve_app_path_to_filesystem

RENDER_WIDTH = 1280
RENDER_HEIGHT = 720
SILHOUETTE_URL = "/static/images/presenter-silhouette.png"


def _swap_placeholder(value: Any) -> None:
    if isinstance(value, list):
        for item in value:
            _swap_placeholder(item)
    elif isinstance(value, dict):
        if value.get("video_placeholder"):
            value["data"] = SILHOUETTE_URL
        for item in value.values():
            _swap_placeholder(item)


def render_fonts_payload(fonts: dict[str, str]) -> dict[str, str]:
    """Renderer `fonts` payload ({"css": @font-face rules}) for a {family: font URL/path} map.

    The renderer does not load a bare family map; it needs @font-face CSS pointing at local files.
    Each map family is declared explicitly so the name the layouts use always matches, even when
    the file's internal family name differs. Empty when no font file resolves."""
    resolved: list[tuple[str, str]] = []
    for family, url in fonts.items():
        path = resolve_app_path_to_filesystem(url) if family and url else None
        if path:
            resolved.append((family, path))
    if not resolved:
        return {}
    rules = [_font_face_css_for_local_fonts(list(dict.fromkeys(path for _, path in resolved)))]
    rules.extend(
        '@font-face { '
        f'font-family: "{_css_string(family)}"; '
        f'src: url("{Path(path).resolve().as_uri()}"); '
        "font-weight: 100 900; "
        "font-display: block; "
        "}"
        for family, path in resolved
    )
    return {"css": "\n".join(rule for rule in rules if rule)}


async def render_presenter_candidate(
    layout: SlideLayout, fonts: dict[str, str]
) -> tuple[str, str]:
    """Return (empty-slot PNG path, silhouette PNG path) for the layout."""
    empty = [
        component.model_dump(mode="json", exclude_none=True)
        for component in layout.components
    ]
    with_person = copy.deepcopy(empty)
    _swap_placeholder(with_person)
    fonts_payload = await asyncio.to_thread(render_fonts_payload, fonts)
    result = await EXPORT_TASK_SERVICE.render_jsons_to_images(
        [empty, with_person], RENDER_WIDTH, RENDER_HEIGHT, fonts=fonts_payload
    )
    empty_path, person_path = result.paths
    return empty_path, person_path
