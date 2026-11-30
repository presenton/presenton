"""Deterministic avatar-slot contract for AI-drafted presenter layouts.

Mirrors `.claude/skills/slideshows-templates/references/avatar-placeholder.md`.
Every issue is a hard failure here: the layout is fixed or dropped before it is rendered.
"""

from __future__ import annotations

from typing import Any, Iterable, Iterator

from pydantic import ValidationError

from services.slide_video_service import find_video_placeholder_box
from services.template_presenter.derive import STAGE_H, STAGE_W, _content_boxes
from services.template_presenter.models import ContractIssue
from templates.v2.models.layouts import SlideLayout

PLACEHOLDER_ID = "video_placeholder"
PLACEHOLDER_DESCRIPTION = "Avatar video placeholder"
PLACEHOLDER_DATA = "/static/images/video-placeholder.png"
PHRASE = "presenter avatar video"
PORTRAIT = 16 / 9
ASPECT_TOLERANCE = 0.02
MIN_SIDE = 200
MAX_OVERLAP = 0.15
EDGE_SLACK = 0.5
# Fields the placeholder element must carry exactly.
PLACEHOLDER_ELEMENT = {
    "type": "image",
    "data": PLACEHOLDER_DATA,
    "fit": "cover",
    "decorative": True,
    "name": "avatar_video",
    "is_icon": False,
    "video_placeholder": True,
}

Box = tuple[float, float, float, float]


def _is_placeholder(el: Any) -> bool:
    return isinstance(el, dict) and el.get("type") == "image" and el.get("video_placeholder") is True


def _placeholder_elements(components: list[dict]) -> list[tuple[dict, dict]]:
    return [(c, el) for c in components for el in c.get("elements", []) if _is_placeholder(el)]


def _intersection(a: Box, b: Box) -> float:
    w = min(a[0] + a[2], b[0] + b[2]) - max(a[0], b[0])
    h = min(a[1] + a[3], b[1] + b[3]) - max(a[1], b[1])
    return w * h if w > 0 and h > 0 else 0.0


def _element_box(el: dict, origin: tuple[float, float]) -> Box | None:
    pos = el.get("position") or {}
    x, y = origin[0] + (pos.get("x") or 0), origin[1] + (pos.get("y") or 0)
    size = el.get("size")
    if isinstance(size, dict) and size.get("width") and size.get("height"):
        return (x, y, size["width"], size["height"])
    points = [p for p in el.get("points") or [] if isinstance(p, dict)]
    if points:
        xs, ys = [p.get("x", 0) for p in points], [p.get("y", 0) for p in points]
        return (x + min(xs), y + min(ys), max(xs) - min(xs), max(ys) - min(ys))
    return None


def _component_origin(comp: dict) -> tuple[float, float]:
    pos = comp.get("position") or {}
    return pos.get("x") or 0, pos.get("y") or 0


def _content_boxes_of(components: list[dict]) -> list[Box]:
    """Boxes of non-decorative content (text, charts, tables ...) on the stage."""
    boxes: list[Box] = []
    for comp in components:
        origin = _component_origin(comp)
        for el in comp.get("elements", []):
            if not el.get("decorative"):
                boxes.extend(_content_boxes(el, origin))
    return boxes


def _text_families(value: Any) -> Iterator[str]:
    if isinstance(value, dict):
        if value.get("type") == "text":
            fonts = [value.get("font")] + [r.get("font") for r in value.get("runs") or [] if isinstance(r, dict)]
            for font in fonts:
                if isinstance(font, dict) and font.get("family"):
                    yield font["family"]
        for child in value.values():
            yield from _text_families(child)
    elif isinstance(value, list):
        for child in value:
            yield from _text_families(child)


def allowed_fonts(fonts: Iterable[str], layouts: list[dict[str, Any]]) -> set[str]:
    """Font families a presenter layout may use: the template's font files plus every family
    its own layouts already use (system fonts such as Arial have no file)."""
    return set(fonts) | set(_text_families(layouts))


def check_presenter_layout(layout: dict[str, Any], fonts: set[str]) -> list[ContractIssue]:
    """Every contract rule the layout breaks; an empty list means it passes.
    `fonts` is the allowed family set (see `allowed_fonts`); when empty the font rule is skipped."""
    try:
        SlideLayout.model_validate(layout)
    except ValidationError as error:
        return [ContractIssue(rule="schema", detail=str(error.errors()[0]["msg"]) + f" at {error.errors()[0]['loc']}")]

    issues: list[ContractIssue] = []

    def add(rule: str, detail: str) -> None:
        issues.append(ContractIssue(rule=rule, detail=detail))

    components = layout["components"]
    found = _placeholder_elements(components)
    if len(found) != 1:
        add("placeholder_count", f"a layout needs exactly one video_placeholder image, found {len(found)}")
        return issues
    comp, el = found[0]

    if comp.get("id") != PLACEHOLDER_ID or len(comp.get("elements", [])) != 1:
        add(
            "placeholder_component",
            f"the placeholder must sit alone in a component with id '{PLACEHOLDER_ID}' "
            f"(id '{comp.get('id')}', {len(comp.get('elements', []))} elements)",
        )
    elif comp.get("description") != PLACEHOLDER_DESCRIPTION:
        add("placeholder_component", f"the component description must be '{PLACEHOLDER_DESCRIPTION}'")

    for key, want in PLACEHOLDER_ELEMENT.items():
        if el.get(key) != want:
            add("placeholder_element", f"placeholder {key} must be {want!r} (is {el.get(key)!r})")

    if PHRASE not in layout["description"].lower():
        add("description_phrase", f"the layout description must contain '{PHRASE}'")

    slot = find_video_placeholder_box(layout)
    if slot is None:
        add("placeholder_element", "the placeholder has no usable position and size")
        return issues
    sx, sy = slot.position.x, slot.position.y
    sw, sh = slot.size.width, slot.size.height
    slot_box: Box = (sx, sy, sw, sh)

    if sw > 0 and sh > 0 and abs(sh / sw - PORTRAIT) > PORTRAIT * ASPECT_TOLERANCE:
        add("aspect", f"the slot is {sw:g}x{sh:g}; it must be 9:16 within 2% (e.g. 288x512)")
    if sw < MIN_SIDE or sh < MIN_SIDE:
        add("min_size", f"the slot is {sw:g}x{sh:g}; both sides must be at least {MIN_SIDE}px")

    index = components.index(comp)
    behind = any(
        (box := _element_box(e, _component_origin(c))) and _intersection(box, slot_box) > 0
        for c in components[:index]
        for e in c.get("elements", [])
    )
    if not behind:
        add("backdrop", "no component before the slot paints behind it; add a panel or card under the slot")

    content = _content_boxes_of(components)
    for box in content:
        if box[2] * box[3] <= 0:
            continue
        share = _intersection(box, slot_box) / (box[2] * box[3])
        if share > MAX_OVERLAP:
            add("content_overlap", f"a content box at ({box[0]:g},{box[1]:g}) is {share:.0%} under the slot (max 15%)")

    for x, y, w, h in [slot_box, *content]:
        if x < -EDGE_SLACK or y < -EDGE_SLACK or x + w > STAGE_W + EDGE_SLACK or y + h > STAGE_H + EDGE_SLACK:
            add("off_stage", f"a box at ({x:g},{y:g}) {w:g}x{h:g} leaves the {STAGE_W}x{STAGE_H} stage")

    unknown = sorted({f for f in _text_families(components) if f not in fonts}) if fonts else []
    if unknown:
        add("font", f"fonts not available in this template: {', '.join(unknown)}")
    return issues
