"""Data shapes shared by the presenter-layout phase."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel

from templates.v2.models.layouts import SlideLayout


class ContractIssue(BaseModel):
    """One broken avatar-slot rule: `rule` is a stable slug, `detail` says what to fix."""

    rule: str
    detail: str


Archetype = Literal["title", "content", "section", "closing", "quote", "steps", "cards"]


class PresenterBrief(BaseModel):
    """What the designer agent is asked to build for one presenter layout."""

    archetype: Archetype
    style_source_layout_id: str
    slot_side: Literal["left", "right", "center"]
    content_outline: str
    derive_from_layout_id: str | None = None


class ReviewIssue(BaseModel):
    kind: Literal["style", "empty_state", "face_covered", "overflow", "legibility", "brief"]
    detail: str


class ReviewVerdict(BaseModel):
    passed: bool
    issues: list[ReviewIssue] = []


class PresenterLayoutState(BaseModel):
    status: Literal["pending", "kept", "dropped"]
    preview_url: str | None = None
    archetype: Archetype | None = None


class PresenterPhaseResult(BaseModel):
    status: Literal["pending", "running", "skipped", "done", "failed"]
    total: int
    kept_layouts: list[SlideLayout] = []
    layouts: list[PresenterLayoutState] = []

    @property
    def kept(self) -> int:
        return len(self.kept_layouts)
