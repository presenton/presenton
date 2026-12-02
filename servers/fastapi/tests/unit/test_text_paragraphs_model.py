"""`Text.paragraphs`: optional per-line paragraph properties, kept out of every JSON schema."""

import json

import pytest
from pydantic import ValidationError

from templates.v2.models.elements import Text
from templates.v2.models.layouts import slide_layout_llm_json_schema


def _text(**extra):
    return {"type": "text", "runs": [{"text": "a\nb"}], "decorative": True, "name": "Body",
            "max_length": 10, "min_length": 0, **extra}


def test_text_without_paragraphs_is_unchanged():
    assert Text.model_validate(_text()).paragraphs is None


def test_paragraphs_round_trip():
    paragraphs = [
        {"alignment": "center", "indent": 24.0, "first_line": -24.0, "space_before": 6.0,
         "bullet": {"char": "•", "color": "#FF0000", "size": 0.8}},
        {"continues": True},
    ]
    dumped = Text.model_validate(_text(paragraphs=paragraphs)).model_dump(mode="json", exclude_none=True)
    assert dumped["paragraphs"] == paragraphs


@pytest.mark.parametrize(
    "paragraph",
    [
        {"alignment": "middle"},
        {"space_before": -1},
        {"bullet": {"number": "hebrew"}},
        {"bullet": {"char": "too long"}},
        {"bullet": {"start_at": 0}},
    ],
)
def test_invalid_paragraphs_are_rejected(paragraph):
    with pytest.raises(ValidationError):
        Text.model_validate(_text(paragraphs=[paragraph, {}]))


def test_paragraphs_stay_out_of_json_schemas():
    assert "paragraphs" not in Text.model_json_schema()["properties"]
    schema = json.dumps(slide_layout_llm_json_schema())
    assert '"paragraphs"' not in schema
    assert "ParagraphBullet" not in schema
