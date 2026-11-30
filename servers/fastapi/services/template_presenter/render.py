"""Render a presenter layout candidate: once empty, once with a person in the slot."""

from __future__ import annotations

import copy
from typing import Any

from services.export_task_service import EXPORT_TASK_SERVICE
from templates.v2.models.layouts import SlideLayout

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
    result = await EXPORT_TASK_SERVICE.render_jsons_to_images(
        [empty, with_person], RENDER_WIDTH, RENDER_HEIGHT, fonts=fonts
    )
    empty_path, person_path = result.paths
    return empty_path, person_path
