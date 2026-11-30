"""Planner agent: decides which presenter layouts to design for a template."""

from __future__ import annotations

import json
from typing import Any

from llmai import get_client
from llmai.shared import SystemMessage, UserMessage
from pydantic import BaseModel

from services.template_presenter.contract import MIN_SIDE
from services.template_presenter.derive import derive_layouts
from services.template_presenter.images import image_part
from services.template_presenter.models import PresenterBrief
from services.template_presenter.style import TemplateStyle
from templates.v2.generation import (
    DEFAULT_VALIDATION_RETRIES,
    _generate_with_validation_retries,
)
from templates.v2.models.layouts import SlideLayout, SlideLayouts
from utils.llm_config import get_llm_config
from utils.llm_provider import get_model

MAX_IMAGES = 6

PLANNER_SYSTEM_PROMPT = """You plan presenter-avatar slide layouts for a slide template.

A presenter layout is a slide with a reserved 9:16 portrait slot where a talking presenter video is shown, designed in the template's own style. You do not design the layouts: you return briefs, and a designer builds each one.

Archetypes: title, content, section, closing, quote, steps, cards.

Rules:
- Return exactly the requested number of briefs.
- Always cover the core archetypes first: when the count is 4 or more, the first four briefs are title, content, section and closing, in that order; when the count is 3, the first three are title, content and section. Fill the remaining briefs with quote, steps, cards, or more content variants.
- vary the slot_side (left, right, center) across briefs so the deck does not look repetitive; use center sparingly and only where the content stays clear of the slot.
- style_source_layout_id must be the id of one of the template's existing layouts whose look the new layout should follow (pick the closest match to the archetype). Use the slide images to judge the visual style.
- derive_from_layout_id is optional: set it only to a layout flagged has_large_photo true (its content photo is replaced by the presenter slot). Otherwise omit it or use null.
- content_outline is one or two sentences saying what the layout holds (headline, body, list, cards...) and how it is arranged around the slot.
- slot_side is the only place that states the slot side: in content_outline never say left, right or center for the slot or the content (write "beside the slot", not "on the right").
"""


class _PlannerResponse(BaseModel):
    briefs: list[PresenterBrief]


def _sample_paths(paths: list[str], limit: int = MAX_IMAGES) -> list[str]:
    """At most `limit` paths, evenly spread, always including the first and the last."""
    if len(paths) <= limit:
        return list(paths)
    last = len(paths) - 1
    indices = sorted({round(i * last / (limit - 1)) for i in range(limit)})
    return [paths[i] for i in indices]


def _bounds(layout: dict[str, Any]) -> dict[str, int]:
    boxes = []
    for component in layout.get("components", []):
        cx = (component.get("position") or {}).get("x") or 0
        cy = (component.get("position") or {}).get("y") or 0
        for element in component.get("elements", []):
            pos, size = element.get("position") or {}, element.get("size") or {}
            if size:
                x, y = cx + (pos.get("x") or 0), cy + (pos.get("y") or 0)
                boxes.append((x, y, x + (size.get("width") or 0), y + (size.get("height") or 0)))
    if not boxes:
        return {}
    left, top = min(b[0] for b in boxes), min(b[1] for b in boxes)
    right, bottom = max(b[2] for b in boxes), max(b[3] for b in boxes)
    return {"x": round(left), "y": round(top), "width": round(right - left), "height": round(bottom - top)}


def _derivable(layout: dict[str, Any]) -> bool:
    """The layout has a content photo with room for a presenter slot the contract accepts."""
    return bool(derive_layouts({"layouts": [layout]}, 1, 1, min_width=MIN_SIDE))


def _layout_summary(layout: SlideLayout) -> dict[str, Any]:
    data = layout.model_dump(mode="json", exclude_none=True)
    kinds = sorted(
        {el.get("type") for comp in data["components"] for el in comp.get("elements", []) if el.get("type")}
    )
    return {
        "id": layout.id,
        "description": layout.description,
        "component_kinds": kinds,
        "bounds": _bounds(data),
        "has_large_photo": _derivable(data),
    }


def _normalize(briefs: list[PresenterBrief], layouts: SlideLayouts, count: int) -> list[PresenterBrief]:
    if len(briefs) < count:
        raise ValueError(f"planner returned {len(briefs)} briefs, expected {count}")
    by_id = {layout.id: layout for layout in layouts.layouts}
    first_id = layouts.layouts[0].id
    out = []
    for brief in briefs[:count]:
        brief = brief.model_copy()
        if brief.style_source_layout_id not in by_id:
            brief.style_source_layout_id = first_id
        derive = by_id.get(brief.derive_from_layout_id or "")
        if derive is None or not _derivable(derive.model_dump(mode="json", exclude_none=True)):
            brief.derive_from_layout_id = None
        out.append(brief)
    return out


def plan_presenter_layouts(
    layouts: SlideLayouts,
    slide_image_paths: list[str],
    style: TemplateStyle,
    count: int,
    *,
    client: Any = None,
    model: str | None = None,
) -> list[PresenterBrief]:
    """Ask the LLM for exactly `count` presenter briefs. Raises on LLM or validation failure."""
    client = client if client is not None else get_client(config=get_llm_config())
    model = model or get_model()

    context = {
        "count": count,
        "layouts": [_layout_summary(layout) for layout in layouts.layouts],
        "style": {
            "background": style.background,
            "accent": style.accent,
            "heading_font": style.heading_font,
            "body_font": style.body_font,
            "heading_size": style.heading_size,
            "body_size": style.body_size,
        },
    }
    parts: list[Any] = [
        f"Plan exactly {count} presenter layouts.\n\nTemplate context:\n"
        f"{json.dumps(context, ensure_ascii=False)}\n\n"
        "Original slides of the template follow."
    ]
    parts.extend(image_part(path) for path in _sample_paths(slide_image_paths))

    def has_count_briefs(response: _PlannerResponse) -> None:
        if len(response.briefs) < count:
            raise ValueError(f"Return exactly {count} briefs; the response has {len(response.briefs)}.")

    result = _generate_with_validation_retries(
        client=client,
        model=model,
        messages=[SystemMessage(content=PLANNER_SYSTEM_PROMPT), UserMessage(content=parts)],
        label="presenter layout plan",
        output_model=_PlannerResponse,
        response_name="PresenterLayoutPlanResponse",
        validation_retries=DEFAULT_VALIDATION_RETRIES,
        extra_validator=has_count_briefs,
        max_tokens=4_000,
    )
    return _normalize(_PlannerResponse.model_validate(result).briefs, layouts, count)
