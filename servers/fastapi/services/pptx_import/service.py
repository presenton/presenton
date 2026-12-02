"""Turn an uploaded PowerPoint deck into the slides of a new presentation."""

import asyncio
import logging
import os
import tempfile
from dataclasses import dataclass
from pathlib import PurePath
from typing import Any, Optional

from fastapi import HTTPException
from pydantic import ValidationError

from constants.presentation import MAX_NUMBER_OF_SLIDES
from models.presentation_import import ImportPresentationRequest
from services.export_task_service import EXPORT_TASK_SERVICE
from services.pptx_import.fidelity import (
    improve_imported_layouts,
    with_placeholder_positions,
)
from services.pptx_import.fit import fit_slide_to_stage, slide_background_color
from services.pptx_import.notes import align_speaker_notes, read_speaker_notes
from services.pptx_import.presenter_slots import (
    add_presenter_slot,
    spread_presenter_slides,
)
from templates.fonts_and_slides_preview import _preview_dimensions_from_pptx
from templates.v2.models.layouts import RawSlideLayouts
from utils.asset_directory_utils import resolve_app_path_to_filesystem
from utils.llm_calls.plan_presenter_slots import plan_presenter_slots
from utils.slide_ui_text import slide_ui_text

LOGGER = logging.getLogger(__name__)

DEFAULT_IMPORT_TITLE = "Imported presentation"


@dataclass
class ImportedSlide:
    ui: dict
    speaker_note: str


@dataclass
class ImportedDeck:
    slides: list[ImportedSlide]
    presenter_indexes: list[int]


def imported_presentation_title(request: ImportPresentationRequest) -> str:
    return (
        (request.title or "").strip()
        or PurePath(request.source_name or "").stem
        or DEFAULT_IMPORT_TITLE
    )


async def _converted_layouts(pptx_path: str) -> list[dict[str, Any]]:
    pptx_json = await EXPORT_TASK_SERVICE.convert_pptx_to_json(pptx_path)
    try:
        RawSlideLayouts.model_validate(pptx_json.model_dump(mode="json"))
    except ValidationError as exc:
        LOGGER.exception(
            "[presentation.import] PPTX-to-JSON export produced invalid slide "
            "layout JSON pptx_path=%s",
            pptx_path,
        )
        raise HTTPException(
            status_code=500,
            detail="PPTX-to-JSON export produced invalid slide layout JSON",
        ) from exc
    # The converter's own dicts: the validated model would drop or add keys.
    return pptx_json.layouts


async def _converted_layouts_with_placeholders(pptx_path: str) -> list[dict[str, Any]]:
    """Convert a copy whose layout-positioned placeholders carry their position.

    The converter drops those placeholders (and their text). Everything else keeps reading the
    original file.
    """
    handle, positioned = tempfile.mkstemp(
        prefix=".positioned-", suffix=".pptx", dir=os.path.dirname(pptx_path)
    )
    os.close(handle)
    try:
        if await asyncio.to_thread(with_placeholder_positions, pptx_path, positioned):
            try:
                return await _converted_layouts(positioned)
            except Exception:
                LOGGER.exception(
                    "[presentation.import] positioned copy failed to convert, "
                    "converting the original pptx_path=%s",
                    pptx_path,
                )
        return await _converted_layouts(pptx_path)
    finally:
        try:
            os.remove(positioned)
        except OSError:
            pass


async def _speaker_notes(pptx_path: str, layout_ids: list[str]) -> list[str]:
    try:
        notes = await asyncio.to_thread(read_speaker_notes, pptx_path)
    except Exception:
        LOGGER.exception(
            "[presentation.import] could not read speaker notes pptx_path=%s",
            pptx_path,
        )
        return [""] * len(layout_ids)
    return align_speaker_notes(layout_ids, notes)


def _corner_slides(slide_count: int, count: int, avoid: list[int]) -> list[int]:
    """`count` slides for a corner presenter, spread over those not in `avoid` when enough remain."""
    candidates = [i for i in range(slide_count) if i not in set(avoid)]
    if len(candidates) < min(count, slide_count):
        candidates = list(range(slide_count))
    return [candidates[i] for i in spread_presenter_slides(len(candidates), count)]


async def _presenter_plan(
    request: ImportPresentationRequest, slides: list[ImportedSlide]
) -> dict[int, Optional[str]]:
    """Slide index → the spot its presenter stands at (None: quietest corner)."""
    if request.n_videos == 0:
        return {}
    return await plan_presenter_slots(
        [
            {
                "text": slide_ui_text(slide.ui, include_decorative=True),
                "note": slide.speaker_note,
                "ui": slide.ui,
            }
            for slide in slides
        ],
        deck_title=imported_presentation_title(request),
        indexes=(
            None
            if request.n_videos is None
            else _corner_slides(len(slides), request.n_videos, request.presenter_avoid)
        ),
    )


async def build_imported_deck(request: ImportPresentationRequest) -> ImportedDeck:
    pptx_path = resolve_app_path_to_filesystem(request.pptx_url)
    if not pptx_path or not os.path.isfile(pptx_path):
        raise HTTPException(
            status_code=404, detail="PowerPoint file not found. Upload it again."
        )

    layouts = await _converted_layouts_with_placeholders(pptx_path)
    if not layouts:
        raise HTTPException(status_code=400, detail="The PowerPoint has no slides.")
    if len(layouts) > MAX_NUMBER_OF_SLIDES:
        LOGGER.info(
            "[presentation.import] capping slides=%d to %d",
            len(layouts),
            MAX_NUMBER_OF_SLIDES,
        )
        layouts = layouts[:MAX_NUMBER_OF_SLIDES]

    width, height = _preview_dimensions_from_pptx(pptx_path)
    layouts = await asyncio.to_thread(
        improve_imported_layouts, pptx_path, layouts, width
    )
    notes =await _speaker_notes(pptx_path, [layout["id"] for layout in layouts])
    slides = [
        ImportedSlide(
            ui={
                "id": layout["id"],
                "description": layout["description"],
                "background": slide_background_color(
                    layout["elements"], width, height
                ),
                "components": [],
                "elements": fit_slide_to_stage(layout["elements"], width, height),
            },
            speaker_note=note,
        )
        for layout, note in zip(layouts, notes)
    ]

    plan = await _presenter_plan(request, slides)
    for index, spot in plan.items():
        slides[index].ui = add_presenter_slot(slides[index].ui, spot)
    return ImportedDeck(slides=slides, presenter_indexes=list(plan))
