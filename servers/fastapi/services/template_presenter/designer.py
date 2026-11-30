"""Designer/fixer agent: builds one presenter layout from a brief, or fixes a previous attempt."""

from __future__ import annotations

import json
from dataclasses import asdict
from typing import Any

from llmai import get_client
from llmai.shared import SystemMessage, UserMessage

from services.template_presenter.contract import PLACEHOLDER_ELEMENT
from services.template_presenter.models import ContractIssue, PresenterBrief, ReviewIssue
from services.template_presenter.render import render_fonts_payload
from services.template_presenter.style import TemplateStyle
from templates.v2.generation import (
    DEFAULT_VALIDATION_RETRIES,
    _generate_preview_candidate,
    _prompted_layout_context,
    _replace_content_image_urls,
    is_grammar_too_large_error,
)
from templates.v2.anthropic_schema import is_anthropic_model
from templates.v2.models.layouts import MergedComponents, SlideLayout, SlideLayouts
from templates.v2.tools import PreviewSlideTool
from utils.llm_config import get_llm_config
from utils.llm_provider import get_model

PLACEHOLDER_JSON = json.dumps(
    {
        **PLACEHOLDER_ELEMENT,
        "position": {"x": 0, "y": 0},
        "size": {"width": 288, "height": 512},
    }
)

DESIGNER_SYSTEM_PROMPT = f"""You design one slide layout for a slide template: a presenter layout, with a reserved slot where a talking presenter avatar video is shown. The layout must look native to the template: reuse its fonts, colours, spacing, shapes and element styles from the style source layout you are given.

Presenter slot contract (all of it is checked automatically):
1. Exactly one video placeholder, alone in its own component with id "video_placeholder" and description "Avatar video placeholder". Never put any other element in that component.
2. The placeholder element is this JSON, copied verbatim (only position and size change within the component):
{PLACEHOLDER_JSON}
3. The slot is portrait 9:16 (width:height = 9:16, within 2%). Use 288x512, 312x555, 324x576 or 360x640. Both sides must be at least 200 px. The slide is 1280x720: nothing may extend past it.
4. The layout description must contain the phrase "presenter avatar video".
5. Layer order: components before video_placeholder paint behind the video, components after it paint over it. Give the slot a backdrop: at least one component placed before video_placeholder that paints under the slot (an accent panel offset behind it, a soft card or a tinted shape), so the slide looks intentional while the video is still empty.
6. No editable content (text, content images, charts) may sit under or on the slot: keep every content component out of the slot rectangle (overlap must stay under 15% of the component). Captions or badges that overlap the slot edge go after it, off the face (the top 60% of the slot).
7. Never write an image prompt for the placeholder; it stays decorative.

Arrangements that work (adapt them to the template, do not clone them): slot left with accent panel offset behind it and eyebrow, title, paragraph and bullets on the right; title and numbered steps with the slot on the right; centered slot with callout cards on both sides; quote panel with the slot on one side; a full-width band with the slot at one end and cards beside it.

Start from the style source layout: copy the style source layout's background and decorative chrome components verbatim (full-bleed backgrounds, glows, gradient bars, frames, rules), keeping their ids, positions and styling, then add the slot, its backdrop and the content. Never drop them.

The slot side comes from the brief's slot_side: slot_side is authoritative; ignore any side wording in the outline.

Other rules:
- Content elements are editable (decorative false) with realistic sample text; keep text inside its box (size boxes to fit, set min_length and max_length).
- Use only fonts listed in the template context.
- Give the layout a unique snake_case id starting with a lowercase letter.
- You may call previewSlide to render a candidate and refine it. When you are done, return the complete final SlideLayout JSON.
"""

JSON_ONLY_RULE = (
    "Reply with ONLY one JSON object for a SlideLayout: no prose, no explanation and no code "
    "fence. The object has \"id\", \"description\" and \"components\", following the contract "
    "and element JSON above."
)

FIX_RULE = (
    "Keep everything that is not named in an issue exactly as it is in the previous layout "
    "(ids, content, positions, styling). Change only what the issues require, and keep the "
    "contract valid."
)


def _style_json(style: TemplateStyle) -> str:
    return json.dumps(asdict(style), ensure_ascii=False)


def _layout_json(layout: SlideLayout) -> str:
    return json.dumps(layout.model_dump(mode="json", exclude_none=True), ensure_ascii=False)


def _find_layout(layouts: SlideLayouts, layout_id: str | None) -> SlideLayout | None:
    return next((layout for layout in layouts.layouts if layout.id == layout_id), None)


def _slot_instruction(side: str) -> str:
    if side == "center":
        return "Put the presenter slot in the horizontal centre of the slide, with content on both sides of it."
    return f"Put the presenter slot on the {side} side of the slide, with the content on the other side."


def _user_prompt(
    brief: PresenterBrief,
    layouts: SlideLayouts,
    merged_components: MergedComponents | None,
    style: TemplateStyle,
    fonts: dict[str, str],
    previous: SlideLayout | None,
    issues: list[ContractIssue | ReviewIssue] | None,
    allowed_fonts: set[str] | None = None,
) -> str:
    source = _find_layout(layouts, brief.style_source_layout_id)
    sections = [
        f"Design a presenter layout of archetype \"{brief.archetype}\".",
        _slot_instruction(brief.slot_side),
        f"What it holds: {brief.content_outline}",
        f"Template style:\n{_style_json(style)}",
    ]
    if source is not None:
        sections.append(
            f"Style source layout (follow its look and element styling):\n{_layout_json(source)}"
        )
    derive = _find_layout(layouts, brief.derive_from_layout_id)
    if derive is not None:
        sections.append(
            "Derive from this layout: keep its text and backdrop shapes, remove its large content "
            "photo and put the presenter slot (9:16) where the photo was:\n" + _layout_json(derive)
        )
    context = _prompted_layout_context(
        prompt=f"{brief.archetype} {brief.content_outline}",
        template_layouts=layouts,
        merged_components=merged_components,
        template_name=None,
        template_description=None,
        # Only the names are listed: the families the contract accepts, not just those with files.
        fonts=dict.fromkeys(allowed_fonts, "") if allowed_fonts is not None else fonts,
    )
    sections.append(
        "Template context (fonts, existing layout ids, reusable components):\n"
        + json.dumps(
            {"template": context["template"], "reusable_components": context["reusable_components"]},
            ensure_ascii=False,
        )
    )
    if previous is not None and issues:
        listed = "\n".join(f"- [{getattr(i, 'rule', None) or getattr(i, 'kind', '')}] {i.detail}" for i in issues)
        sections.append(
            f"Previous attempt:\n{_layout_json(previous)}\n\nFix these issues:\n{listed}\n\n{FIX_RULE}"
        )
    return "\n\n".join(sections)


def design_presenter_layout(
    brief: PresenterBrief,
    layouts: SlideLayouts,
    merged_components: MergedComponents | None,
    style: TemplateStyle,
    fonts: dict[str, str],
    *,
    allowed_fonts: set[str] | None = None,
    previous: SlideLayout | None = None,
    issues: list[ContractIssue | ReviewIssue] | None = None,
    client: Any = None,
    model: str | None = None,
) -> SlideLayout:
    """Design a presenter layout for `brief`, or fix `previous` given `issues`. Raises on LLM failure.
    `fonts` maps families to files (for previews); `allowed_fonts`, when given, is the family list
    the prompt offers."""
    client = client if client is not None else get_client(config=get_llm_config())
    model = model or get_model()
    prompt = _user_prompt(brief, layouts, merged_components, style, fonts, previous, issues, allowed_fonts)
    preview_fonts = render_fonts_payload(fonts)

    def generate(use_response_schema: bool) -> SlideLayout:
        # Without a response schema the prompt itself must pin the reply to bare JSON.
        user = prompt if use_response_schema else f"{prompt}\n\n{JSON_ONLY_RULE}"
        return _generate_preview_candidate(
            client=client,
            model=model,
            messages=[SystemMessage(content=DESIGNER_SYSTEM_PROMPT), UserMessage(content=user)],
            label=f"presenter layout {brief.archetype}",
            preview_tool=PreviewSlideTool(fonts=preview_fonts),
            validation_retries=DEFAULT_VALIDATION_RETRIES,
            max_tokens=16_000,
            use_response_schema=use_response_schema,
        )

    # Anthropic upstreams reject the SlideLayout schema ("compiled grammar is too large").
    if is_anthropic_model(model):
        layout = generate(use_response_schema=False)
    else:
        try:
            layout = generate(use_response_schema=True)
        except Exception as exc:
            if not is_grammar_too_large_error(exc):
                raise
            layout = generate(use_response_schema=False)
    return _replace_content_image_urls(layout)
