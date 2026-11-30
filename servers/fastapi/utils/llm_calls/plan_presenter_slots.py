"""Plan the presenter of an imported PowerPoint deck: which slides get one,
and where on each slide it stands.

With the presenter count on Automatic the AI picks the slides and their spots;
with a set count the slides are already chosen and it picks the spots only.
Planning is a nicety, so this never raises: any failure gives evenly spaced
slides, or the chosen ones, with no spot, and the slot then takes the corner
covering the least content.
"""

from __future__ import annotations

import asyncio
import logging
import math
from typing import Any, Optional, Sequence

from llmai import get_client
from llmai.shared import JSONSchemaResponse, SystemMessage, UserMessage

from services.pptx_import.presenter_slots import (
    fallback_presenter_slides,
    normalize_presenter_slides,
)
from services.slide_video_service import (
    PRESENTER_SPOTS,
    content_element_boxes,
    presenter_spot_boxes,
    presenter_spot_coverage,
)
from utils.llm_config import get_llm_config
from utils.llm_provider import get_model
from utils.llm_utils import generate_structured_with_schema_retries
from utils.slide_ui_text import element_text

LOGGER = logging.getLogger(__name__)

_EXCERPT_CHARS = 300
_ELEMENT_TEXT_CHARS = 60
_MAX_ELEMENTS = 15
PRESENTER_PLAN_TIMEOUT_SECONDS = 45

_SPOTS_HELP = (
    "The slide is 1280x720 pixels, origin top-left. The presenter is a "
    "portrait box {width}x{height} placed at one of these spots: {spots}. Each "
    "slide lists its content elements with their boxes, and for each spot the "
    "share of the presenter box that content covers. Pick the spot where the "
    "presenter hides the least important content: never cover titles, key "
    "numbers, charts or tables; covering empty space is best, a little of a "
    "large photo is acceptable. Prefer a spot beside the content the presenter "
    "talks about, and keep the same spot across slides with similar layouts."
)

CHOOSE_SLIDES_PROMPT = (
    "You plan the video presenter of a presentation. Choose which slides get "
    "the presenter: the first and last slides, chapter or section "
    "introductions, and otherwise roughly one slide in every 3-4. "
    + _SPOTS_HELP
    + " Return each chosen slide's 0-based index with its spot."
)

PLACE_ONLY_PROMPT = (
    "You place the video presenter of a presentation. The slides listed have "
    "already been chosen to show the presenter; return every one of them, with "
    "its 0-based index and the spot where the presenter stands. " + _SPOTS_HELP
)

USER_PROMPT = """# Deck Title:
{deck_title}

# Slides:
{slides}
"""


def presenter_plan_schema() -> dict[str, Any]:
    return {
        "type": "object",
        "properties": {
            "slides": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {
                        "index": {"type": "integer"},
                        "spot": {"type": "string", "enum": list(PRESENTER_SPOTS)},
                    },
                    "required": ["index", "spot"],
                    "additionalProperties": False,
                },
            }
        },
        "required": ["slides"],
        "additionalProperties": False,
    }


def _layout_lines(ui: Any) -> list[str]:
    lines = []
    for element, box in content_element_boxes(ui, include_decorative=True)[:_MAX_ELEMENTS]:
        text = element_text(element, include_decorative=True)[:_ELEMENT_TEXT_CHARS]
        lines.append(
            f"- {element.get('type')} x={round(box.position.x)} "
            f"y={round(box.position.y)} w={round(box.size.width)} "
            f"h={round(box.size.height)}" + (f' "{text}"' if text else "")
        )
    return lines or ["- (no content)"]


def _slide_block(index: int, slide: dict[str, Any]) -> str:
    text = str(slide.get("text") or "")[:_EXCERPT_CHARS]
    note = str(slide.get("note") or "")[:_EXCERPT_CHARS]
    ui = slide.get("ui")
    coverage = ", ".join(
        f"{spot}: {round(share * 100)}%"
        for spot, share in presenter_spot_coverage(ui, include_decorative=True).items()
    )
    return "\n".join(
        [
            f"index: {index}",
            f"text: {text}",
            f"note: {note}",
            "layout:",
            *_layout_lines(ui),
            f"spot coverage: {coverage}",
        ]
    )


def _system_prompt(choose_slides: bool) -> str:
    slot = next(iter(presenter_spot_boxes().values()))
    help_values = {
        "width": round(slot.size.width),
        "height": round(slot.size.height),
        "spots": ", ".join(PRESENTER_SPOTS),
    }
    template = CHOOSE_SLIDES_PROMPT if choose_slides else PLACE_ONLY_PROMPT
    return template.format(**help_values)


async def _ask(
    slides: Sequence[dict[str, Any]], indexes: Sequence[int], *, deck_title: str, choose_slides: bool
) -> dict[int, Optional[str]]:
    """The AI's spot for each slide it returns, valid indexes only."""
    client = get_client(config=get_llm_config())
    model = get_model()
    schema = presenter_plan_schema()
    response = await asyncio.wait_for(
        generate_structured_with_schema_retries(
            client,
            model,
            messages=[
                SystemMessage(content=_system_prompt(choose_slides)),
                UserMessage(
                    content=USER_PROMPT.format(
                        deck_title=deck_title.strip() or "Untitled Presentation",
                        slides="\n\n".join(
                            _slide_block(i, slides[i]) for i in indexes
                        ),
                    )
                ),
            ],
            response_format=JSONSchemaResponse(
                name="response", json_schema=schema, strict=True
            ),
            json_schema=schema,
            strict=False,
            validate_schema=True,
        ),
        timeout=PRESENTER_PLAN_TIMEOUT_SECONDS,
    )
    spots: dict[int, Optional[str]] = {}
    for item in (response or {}).get("slides") or []:
        if not isinstance(item, dict):
            continue
        index, spot = item.get("index"), item.get("spot")
        if isinstance(index, int) and not isinstance(index, bool) and 0 <= index < len(slides):
            spots.setdefault(index, spot if spot in PRESENTER_SPOTS else None)
    return spots


async def plan_presenter_slots(
    slides: Sequence[dict[str, Any]],
    *,
    deck_title: str,
    indexes: Optional[Sequence[int]] = None,
) -> dict[int, Optional[str]]:
    """Slide index → spot (one of `PRESENTER_SPOTS`, or None for the fallback
    corner), in slide order. `slides` hold `text`, `note` and `ui`, imported
    slides whose elements all count as content, decorative or not; `indexes`,
    when given, are the slides already chosen."""
    slide_count = len(slides)
    choose_slides = indexes is None and slide_count > 2
    chosen = (
        sorted({i for i in indexes if 0 <= i < slide_count})
        if indexes is not None
        else normalize_presenter_slides([], slide_count)
        if not choose_slides
        else list(range(slide_count))
    )
    fallback = chosen if not choose_slides else fallback_presenter_slides(slide_count)
    if not chosen:
        return {}
    try:
        spots = await _ask(
            slides, chosen, deck_title=deck_title, choose_slides=choose_slides
        )
    except Exception:
        LOGGER.warning("presenter planning failed; using the fallback", exc_info=True)
        return {i: None for i in fallback}

    if not choose_slides:
        return {i: spots.get(i) for i in chosen}
    picks = normalize_presenter_slides(spots, slide_count)
    if len(picks) > max(2, math.ceil(slide_count / 2)):
        LOGGER.warning(
            "presenter planning picked %d of %d slides; using the fallback slides",
            len(picks),
            slide_count,
        )
        picks = fallback
    return {i: spots.get(i) for i in picks}
