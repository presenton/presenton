from typing import Any, List, Literal, Optional
from datetime import datetime
import uuid

from pydantic import BaseModel, ConfigDict

from models.sql.slide import SlideModel


class SlideSummary(BaseModel):
    """Compact slide representation without heavy layout UI payloads."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    presentation: uuid.UUID
    index: int
    layout_group: str
    layout: str
    content: dict[str, Any]
    html_content: Optional[str] = None
    speaker_note: Optional[str] = None


class PresentationSlidesSummary(BaseModel):
    """Compact deck outline and slide identifiers for inspection and editing."""

    presentation_id: uuid.UUID
    title: Optional[str] = None
    generation_mode: Literal["standard", "smart"] = "standard"
    n_slides: int
    slides: List[SlideSummary]


class PresentationWithSlides(BaseModel):
    id: uuid.UUID
    version: Optional[str] = None
    content: str
    n_slides: int
    language: str
    title: Optional[str] = None
    created_at: datetime
    updated_at: datetime
    tone: Optional[str] = None
    verbosity: Optional[str] = None
    slides: List[SlideModel]
    fonts: Optional[Any] = None
    theme: Optional[dict[str, Any]] = None
    generation_mode: Literal["standard", "smart"] = "standard"
    type: Literal["standard", "smart"] = "standard"
    can_regenerate: bool = False
    community_design_ids: Optional[List[int]] = None
