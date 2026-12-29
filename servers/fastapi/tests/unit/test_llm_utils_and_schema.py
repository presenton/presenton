import asyncio
from unittest.mock import AsyncMock, patch

import pytest
from fastapi import HTTPException
from llmai.shared import ResponseStreamCompletionChunk, ResponseStreamContentChunk

from utils.llm_utils import (
    extract_structured_content,
    generate_structured_with_schema_retries,
    serialize_structured_content,
)
from utils.provider_errors import ProviderHTTPException
from utils.schema_utils import (
    ensure_array_schemas_have_items,
    get_schema_validation_errors,
)


def test_extract_structured_content_from_json_text():
    payload = extract_structured_content('{"slides": [{"content": "A"}]}')
    assert payload == {"slides": [{"content": "A"}]}


@pytest.mark.parametrize(
    "raw_text",
    [
        '```json\n{"slides": [{"content": "A"}]}\n```',
        '```\n{"slides": [{"content": "A"}]}\n```',
        '  ```JSON  \r\n{"slides": [{"content": "A"}]}\r\n```  ',
        '~~~json\n{"slides": [{"content": "A"}]}\n~~~',
        '```json\n{"slides": [{"content": "A",},]}\n```',
    ],
)
def test_extract_structured_content_unwraps_single_outer_markdown_fence(raw_text):
    assert extract_structured_content(raw_text) == {"slides": [{"content": "A"}]}


def test_extract_structured_content_preserves_inner_code_fences_in_json_strings():
    raw_text = (
        '```json\n'
        '{"title": "Code", "body": "```python\\nprint(1)\\n```"}\n'
        '```'
    )
    assert extract_structured_content(raw_text) == {
        "title": "Code",
        "body": "```python\nprint(1)\n```",
    }


@pytest.mark.parametrize(
    "raw_text",
    [
        'Here is the JSON:\n```json\n{"a": 1}\n```',
        '```json\n{"a": 1}\n```\nExtra explanation\n```json\n{"b": 2}\n```',
        "```python\n{'a': 1}\n```",
        '```json\n[1, 2, 3]\n```',
        "1. Slide One\n2. Slide Two",
    ],
)
def test_extract_structured_content_rejects_prose_multi_blocks_and_non_objects(
    raw_text,
):
    assert extract_structured_content(raw_text) is None


def test_serialize_structured_content_prefers_json_serialization():
    serialized = serialize_structured_content({"slides": [{"content": "A"}]})
    assert serialized == '{"slides": [{"content": "A"}]}'


def test_generate_structured_accepts_single_fenced_json_without_retrying(monkeypatch):
    monkeypatch.setenv("LLM", "ollama")

    class FencedClient:
        def __init__(self):
            self.calls = 0

        def generate(self, **_kwargs):
            self.calls += 1
            return iter(
                [
                    ResponseStreamContentChunk(chunk="```json\n"),
                    ResponseStreamContentChunk(chunk='{"result": "ok"}\n'),
                    ResponseStreamContentChunk(chunk="```"),
                ]
            )

    client = FencedClient()
    result = asyncio.run(
        generate_structured_with_schema_retries(
            client,
            "test-model",
            messages=[],
            response_format=object(),
            json_schema={},
        )
    )
    assert result == {"result": "ok"}
    assert client.calls == 1


def test_generate_structured_distinguishes_empty_from_non_json_response(monkeypatch):
    monkeypatch.setenv("LLM", "ollama")

    class EmptyClient:
        def generate(self, **_kwargs):
            return iter([])

    with patch("utils.llm_utils.asyncio.sleep", new=AsyncMock()):
        with pytest.raises(HTTPException) as empty_exc:
            asyncio.run(
                generate_structured_with_schema_retries(
                    EmptyClient(),
                    "test-model",
                    messages=[],
                    response_format=object(),
                    json_schema={},
                )
            )
    assert empty_exc.value.status_code == 400
    assert empty_exc.value.detail == "LLM did not return any content"

    class ProseClient:
        def generate(self, **_kwargs):
            return iter(
                [
                    ResponseStreamContentChunk(
                        chunk="Here is your slide outline:\n- Secret internal note"
                    )
                ]
            )

    with patch("utils.llm_utils.asyncio.sleep", new=AsyncMock()):
        with pytest.raises(ProviderHTTPException) as prose_exc:
            asyncio.run(
                generate_structured_with_schema_retries(
                    ProseClient(),
                    "test-model",
                    messages=[],
                    response_format=object(),
                    json_schema={},
                )
            )
    assert prose_exc.value.status_code == 400
    assert prose_exc.value.error_code == "provider_invalid_response"
    assert prose_exc.value.retryable is True
    assert prose_exc.value.source == "llm"
    assert "structured json" in prose_exc.value.detail.lower()
    assert "Secret internal note" not in prose_exc.value.detail


def test_generate_structured_reports_non_object_completion_payload(monkeypatch):
    monkeypatch.setenv("LLM", "ollama")

    class ListClient:
        def generate(self, **_kwargs):
            return iter([ResponseStreamCompletionChunk(content=[{"slide": 1}])])

    with patch("utils.llm_utils.asyncio.sleep", new=AsyncMock()):
        with pytest.raises(ProviderHTTPException) as exc:
            asyncio.run(
                generate_structured_with_schema_retries(
                    ListClient(),
                    "test-model",
                    messages=[],
                    response_format=object(),
                    json_schema={},
                )
            )
    assert exc.value.status_code == 400
    assert exc.value.error_code == "provider_invalid_response"
    assert "structured json" in exc.value.detail.lower()


def test_generate_structured_treats_whitespace_text_parts_as_empty(monkeypatch):
    from llmai.shared import TextContentPart

    monkeypatch.setenv("LLM", "ollama")

    class WhitespacePartsClient:
        def generate(self, **_kwargs):
            return iter(
                [ResponseStreamCompletionChunk(content=[TextContentPart(text="   \n")])]
            )

    with patch("utils.llm_utils.asyncio.sleep", new=AsyncMock()):
        with pytest.raises(HTTPException) as exc:
            asyncio.run(
                generate_structured_with_schema_retries(
                    WhitespacePartsClient(),
                    "test-model",
                    messages=[],
                    response_format=object(),
                    json_schema={},
                )
            )
    assert not isinstance(exc.value, ProviderHTTPException)
    assert exc.value.status_code == 400
    assert exc.value.detail == "LLM did not return any content"


def test_get_schema_validation_errors_reports_path_and_message():
    schema = {
        "type": "object",
        "properties": {
            "title": {"type": "string", "maxLength": 5},
        },
        "required": ["title"],
        "additionalProperties": False,
    }
    errors = get_schema_validation_errors(schema, {"title": "too long title"}, strict=False)
    assert errors
    assert any("too long" in e.lower() for e in errors)


def test_ensure_array_schemas_have_items_adds_missing_items_recursively():
    schema = {
        "type": "object",
        "properties": {
            "slides": {
                "type": "array",
                "items": {"type": "object", "properties": {"tags": {"type": "array"}}},
            }
        },
    }

    fixed = ensure_array_schemas_have_items(schema)

    assert fixed["properties"]["slides"]["items"]["properties"]["tags"]["items"] == {
        "type": "string"
    }
