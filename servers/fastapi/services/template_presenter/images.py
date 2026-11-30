"""Shared helper for sending filesystem images to a vision LLM."""

from __future__ import annotations

import mimetypes

from llmai.shared import ImageContentPart


def image_part(path: str) -> ImageContentPart:
    with open(path, "rb") as image_file:
        data = image_file.read()
    return ImageContentPart(data=data, mime_type=mimetypes.guess_type(path)[0] or "image/png")
