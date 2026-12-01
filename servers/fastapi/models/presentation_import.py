from typing import Any, Optional

from pydantic import BaseModel, Field


class ImportPresentationRequest(BaseModel):
    """Start a presentation from an uploaded PowerPoint deck."""

    pptx_url: str
    language: str = Field(min_length=1)
    # None lets the AI choose the presenter slides.
    n_videos: Optional[int] = Field(default=None, ge=0)
    # Slides to leave without a corner presenter when `n_videos` is set, e.g.
    # because a presenter slide will be inserted next to them.
    presenter_avoid: list[int] = Field(default_factory=list)
    fonts: Optional[dict[str, Any]] = None
    title: Optional[str] = Field(default=None, max_length=255)
    source_name: Optional[str] = Field(default=None, max_length=255)


class PresenterInsert(BaseModel):
    """One presenter slide to add: the template layout and where it goes."""

    layout_id: str = Field(min_length=1)
    # How many of the deck's own slides come before it (0: first).
    after: int = Field(ge=0)


class AddPresenterSlidesRequest(BaseModel):
    template_id: str = Field(min_length=1)
    inserts: list[PresenterInsert] = Field(min_length=1, max_length=10)
