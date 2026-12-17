from typing import Any, Optional

from pydantic import BaseModel, ConfigDict, model_validator


class SlidePatchRequest(BaseModel):
    """Partial deterministic update payload for an existing slide."""

    model_config = ConfigDict(extra="forbid")

    content: Optional[dict[str, Any]] = None
    html_content: Optional[str] = None
    speaker_note: Optional[str] = None

    @model_validator(mode="after")
    def validate_has_updates(self) -> "SlidePatchRequest":
        updates = self.model_fields_set
        if not updates:
            raise ValueError(
                "At least one of content, html_content, or speaker_note must be provided"
            )
        if "content" in updates and self.content is None:
            raise ValueError("content cannot be null")
        return self
