from typing import List, Literal, Optional
from pydantic import BaseModel, Field

from constants.presentation import MAX_NUMBER_OF_SLIDES
from enums.tone import Tone
from enums.verbosity import Verbosity


class GeneratePresentationRequest(BaseModel):
    content: str = Field(..., description="The content for generating the presentation")
    slides_markdown: Optional[List[str]] = Field(
        default=None, description="The markdown for the slides"
    )
    instructions: Optional[str] = Field(
        default=None, description="The instruction for generating the presentation"
    )
    tone: Tone = Field(default=Tone.DEFAULT, description="The tone to use for the text")
    verbosity: Verbosity = Field(
        default=Verbosity.STANDARD, description="How verbose the presentation should be"
    )
    web_search: bool = Field(default=False, description="Whether to enable web search")
    n_slides: Optional[int] = Field(
        default=None,
        description="Number of slides to generate. If omitted, model auto-detects slide count.",
    )
    language: Optional[str] = Field(
        default=None,
        description="Language for the presentation. If omitted, model auto-detects language.",
    )
    n_images: Optional[int] = Field(
        default=None,
        ge=0,
        le=MAX_NUMBER_OF_SLIDES,
        description=(
            "How many slides should show an image. Omit for automatic, 0 for none. "
            "Images only appear on template layouts that have an image slot."
        ),
    )
    n_videos: Optional[int] = Field(
        default=None,
        ge=0,
        le=MAX_NUMBER_OF_SLIDES,
        description=(
            "How many slides should hold a presenter (avatar) video slot. Omit to "
            "let the template decide, 0 for none. Slots show a placeholder until "
            "avatar videos are generated for them."
        ),
    )
    template: str = Field(
        default="general", description="Template to use for the presentation"
    )
    include_table_of_contents: bool = Field(
        default=False, description="Whether to include a table of contents"
    )
    include_title_slide: bool = Field(
        default=True, description="Whether to include a title slide"
    )
    files: Optional[List[str]] = Field(
        default=None, description="Files to use for the presentation"
    )
    export_as: Literal["pptx", "pdf"] = Field(
        default="pptx", description="Export format"
    )
    trigger_webhook: bool = Field(
        default=False, description="Whether to trigger subscribed webhooks"
    )
    animate: bool = Field(
        default=False,
        description="Whether to plan each slide's entrance animation after generation",
    )


class GenerateSmartPresentationRequest(BaseModel):
    content: str = Field(default="", description="Prompt for the presentation")
    n_slides: Optional[int] = Field(default=None, ge=1)
    language: Optional[str] = None
    instructions: Optional[str] = None
    tone: Tone = Tone.DEFAULT
    verbosity: Verbosity = Verbosity.STANDARD
    web_search: bool = False
    include_table_of_contents: bool = False
    include_title_slide: bool = True
    files: Optional[List[str]] = Field(
        default=None,
        description="Previously uploaded Presenton file paths",
    )
    community_design_ids: Optional[List[int]] = None
    export_as: Literal["pptx", "pdf"] = "pptx"
