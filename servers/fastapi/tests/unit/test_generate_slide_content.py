import asyncio

from services.configured_llm import ResolvedLLM

import pytest

from models.presentation_layout import SlideLayoutModel
from models.presentation_outline_model import SlideOutlineModel
from utils.llm_calls import generate_slide_content


def _outline() -> SlideOutlineModel:
    return SlideOutlineModel(content="Slide outline")


def test_slide_content_prompt_keeps_visual_commands_out_of_output_fields():
    prompt = generate_slide_content.get_system_prompt(
        instructions="Create a bar chart on slide 5"
    )

    assert "visual instructions as production" in prompt
    assert "never emit those instructions" in prompt
    assert "populate the requested labels, series, and values" in prompt


def test_slide_content_prompt_forbids_invented_quotes_and_people():
    prompt = generate_slide_content.get_system_prompt()

    assert "Never invent quotes, testimonials, named people" in prompt
    assert "use a statement and the organization or topic from the content" in prompt


def test_slide_content_user_prompt_includes_one_indexed_slide_number():
    prompt = generate_slide_content.get_user_prompt(
        "Slide outline",
        language="English",
        slide_number=1,
    )

    assert "# Slide Number:\n1" in prompt


def test_slide_content_generation_skips_schema_without_content_fields(monkeypatch):
    monkeypatch.setattr(
        generate_slide_content,
        "resolve_configured_llm",
        lambda **_kwargs: pytest.fail("LLM client should not be created"),
    )

    result = asyncio.run(
        generate_slide_content.get_slide_content_from_type_and_outline(
            SlideLayoutModel(
                id="decorative",
                json_schema={"title": "Decorative only"},
            ),
            _outline(),
            language="English",
        )
    )

    assert result == {}


def test_slide_content_generation_skips_asset_only_schema(monkeypatch):
    monkeypatch.setattr(
        generate_slide_content,
        "resolve_configured_llm",
        lambda **_kwargs: pytest.fail("LLM client should not be created"),
    )

    result = asyncio.run(
        generate_slide_content.get_slide_content_from_type_and_outline(
            SlideLayoutModel(
                id="asset-only",
                json_schema={
                    "type": "object",
                    "properties": {
                        "__image_url__": {"type": "string"},
                        "__icon_url__": {"type": "string"},
                    },
                    "required": ["__image_url__", "__icon_url__"],
                },
            ),
            _outline(),
            language="English",
        )
    )

    assert result == {}


def test_slide_content_generation_normalizes_object_schema_and_calls_llm(
    monkeypatch,
):
    captured = {}

    async def fake_generate_structured_with_schema_retries(
        _client,
        _model,
        *,
        response_format,
        json_schema,
        **_kwargs,
    ):
        captured["response_format"] = response_format
        captured["json_schema"] = json_schema
        captured["messages"] = _kwargs["messages"]
        return {
            "title": "Generated title",
            "__speaker_note__": "Speaker note",
        }

    monkeypatch.setattr(generate_slide_content, "resolve_configured_llm", lambda: ResolvedLLM(object(), "test-model", None, None, {}))
    monkeypatch.setattr(
        generate_slide_content,
        "generate_structured_with_schema_retries",
        fake_generate_structured_with_schema_retries,
    )

    result = asyncio.run(
        generate_slide_content.get_slide_content_from_type_and_outline(
            SlideLayoutModel(
                id="content",
                json_schema={
                    "title": "Content",
                    "properties": {
                        "title": {"type": "string"},
                    },
                    "required": ["title"],
                },
            ),
            _outline(),
            language="English",
            slide_number=2,
        )
    )

    assert result["title"] == "Generated title"
    assert captured["json_schema"]["type"] == "object"
    assert "__speaker_note__" in captured["json_schema"]["properties"]
    provider_schema = captured["response_format"].json_schema
    assert provider_schema["properties"].keys() == captured["json_schema"]["properties"].keys()
    assert "maxLength" in captured["json_schema"]["properties"]["__speaker_note__"]
    assert "maxLength" not in provider_schema["properties"]["__speaker_note__"]
    assert "minLength" not in provider_schema["properties"]["__speaker_note__"]
    assert captured["response_format"].strict is True
    assert "# Slide Number:\n2" in captured["messages"][1].content


def test_slide_content_over_limit_after_retries_is_cut_on_a_word_boundary(monkeypatch):
    async def fake_generate(*_args, **_kwargs):
        return {
            "date_value": "December 14, 2026",
            "body": "Solar is a sustainable energy source that can be deployed quickly",
            "__speaker_note__": "x" * 120,
        }

    monkeypatch.setattr(generate_slide_content, "resolve_configured_llm", lambda: ResolvedLLM(object(), "test-model", None, None, {}))
    monkeypatch.setattr(
        generate_slide_content, "generate_structured_with_schema_retries", fake_generate
    )

    result = asyncio.run(
        generate_slide_content.get_slide_content_from_type_and_outline(
            SlideLayoutModel(
                id="content",
                json_schema={
                    "type": "object",
                    "properties": {
                        "date_value": {"type": "string", "maxLength": 16},
                        "body": {"type": "string", "maxLength": 50},
                    },
                    "required": ["date_value", "body"],
                },
            ),
            _outline(),
            language="English",
        )
    )

    assert result["date_value"] == "December 14"
    assert result["body"] == "Solar is a sustainable energy source that can be"
    assert len(result["__speaker_note__"]) == 120


def test_slide_content_drops_table_row_that_repeats_the_header(monkeypatch):
    # Shape from a QA run: the model repeated the header as the first row.
    async def fake_generate(*_args, **_kwargs):
        return {
            "comparison_table_card": {
                "comparison_matrix_table": {
                    "columns": ["City", "Population", "Bike-lane km", "Cycling modal share"],
                    "rows": [
                        ["City", "Population", "Bike-lane km", "Cycling modal share"],
                        ["Amsterdam", "0.9 million", "767", "36%"],
                        ["Paris", "2.1 million", "1,000", "11%"],
                    ],
                }
            }
        }

    monkeypatch.setattr(generate_slide_content, "resolve_configured_llm", lambda: ResolvedLLM(object(), "test-model", None, None, {}))
    monkeypatch.setattr(
        generate_slide_content, "generate_structured_with_schema_retries", fake_generate
    )
    table_schema = {
        "type": "object",
        "properties": {
            "columns": {"type": "array", "items": {"type": "string"}},
            "rows": {
                "type": "array",
                "items": {"type": "array", "items": {"type": "string"}},
            },
        },
        "required": ["columns", "rows"],
    }

    result = asyncio.run(
        generate_slide_content.get_slide_content_from_type_and_outline(
            SlideLayoutModel(
                id="table",
                json_schema={
                    "type": "object",
                    "properties": {
                        "comparison_table_card": {
                            "type": "object",
                            "properties": {"comparison_matrix_table": table_schema},
                            "required": ["comparison_matrix_table"],
                        }
                    },
                    "required": ["comparison_table_card"],
                },
            ),
            _outline(),
            language="English",
        )
    )

    assert result["comparison_table_card"]["comparison_matrix_table"]["rows"] == [
        ["Amsterdam", "0.9 million", "767", "36%"],
        ["Paris", "2.1 million", "1,000", "11%"],
    ]
