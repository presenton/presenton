"""Reviewer agent: an independent vision check of a drafted presenter layout."""

from __future__ import annotations

from typing import Any

from llmai import get_client
from llmai.shared import SystemMessage, UserMessage

from services.template_presenter.images import image_part
from services.template_presenter.models import PresenterBrief, ReviewIssue, ReviewVerdict
from templates.v2.generation import (
    DEFAULT_VALIDATION_RETRIES,
    _generate_with_validation_retries,
)
from utils.llm_config import get_llm_config
from utils.llm_provider import get_model

MAX_REFERENCES = 3

REVIEWER_SYSTEM_PROMPT = """You review a newly designed presenter-avatar slide layout for a slide template. You did not design it: judge it independently.

You receive, in order: the layout rendered with an empty presenter slot, the layout rendered with a presenter silhouette in the slot, and then a few original slides of the template as style references. The slot is a 9:16 portrait area where a talking presenter video is shown.

Check each point and report every problem as an issue with one of these kinds:
- style: the layout does not match the reference slides (palette, fonts, background treatment, shapes). Judge typography by family class (serif, sans-serif, script) only when the rendered fonts plainly differ.
- empty_state: the empty-slot render does not look intentionally designed. A tinted, framed or solid accent panel behind the slot counts as a designed empty state; fail empty_state only when the slot area is invisible, indistinguishable from the background, or looks broken.
- face_covered: any text or content sits on the presenter's face, meaning the top 60% of the slot, in the silhouette render.
- overflow: text or content is clipped, overlaps other content badly, or falls outside the slide. An accent panel or frame offset behind the slot (the presenter may overlap it or extend past it) is an intended design, not overflow.
- legibility: text is hard to read (low contrast, too small, cluttered).
- brief: the layout does not match the requested brief (archetype, slot side, content outline). slot_side is authoritative; ignore any side wording in the outline.

Fail only for clear, user-visible problems. Minor differences from the references (a rule's length, a corner radius, a spacing tweak) are not failures.

Set passed to true only when there are no issues. Set passed to false and list every issue otherwise, each with a short concrete detail.
"""


def review_presenter_layout(
    brief: PresenterBrief,
    empty_png: str,
    silhouette_png: str,
    reference_pngs: list[str],
    *,
    client: Any = None,
    model: str | None = None,
) -> ReviewVerdict:
    """Grade the two renders against the brief and reference slides. Raises on LLM or validation failure."""
    client = client if client is not None else get_client(config=get_llm_config())
    model = model or get_model()

    parts: list[Any] = [
        "Review this presenter layout.\n\nBrief:\n"
        f"{brief.model_dump_json()}\n\n"
        "Image 1 is the empty-slot render, image 2 the presenter-silhouette render; "
        "the remaining images are original slides of the template."
    ]
    parts.extend(image_part(path) for path in [empty_png, silhouette_png, *reference_pngs[:MAX_REFERENCES]])

    result = _generate_with_validation_retries(
        client=client,
        model=model,
        messages=[SystemMessage(content=REVIEWER_SYSTEM_PROMPT), UserMessage(content=parts)],
        label="presenter layout review",
        output_model=ReviewVerdict,
        response_name="PresenterLayoutReviewResponse",
        validation_retries=DEFAULT_VALIDATION_RETRIES,
        max_tokens=2_000,
    )
    verdict = ReviewVerdict.model_validate(result)
    if not verdict.passed and not verdict.issues:
        verdict = ReviewVerdict(
            passed=False,
            issues=[ReviewIssue(kind="brief", detail="Reviewer rejected the layout without specifying an issue (unspecified).")],
        )
    return verdict
