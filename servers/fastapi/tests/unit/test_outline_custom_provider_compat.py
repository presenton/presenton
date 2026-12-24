import asyncio
import json
import logging
import tempfile
import uuid
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import pytest
from fastapi import HTTPException
from llmai.shared import (
    JSONSchemaResponse,
    ResponseStreamCompletionChunk,
)
from llmai.shared.errors import LLMError

from api.v1.ppt.endpoints import outlines as outlines_endpoint
from services.configured_llm import ResolvedLLM
from tests.mocks.llm import content_event
from utils import outline_debug
from utils.llm_calls import generate_presentation_outlines as outline_module
from utils.outline_parsing import parse_presentation_outline

MARKDOWN_OUTLINE = """## Cats: An Introduction

Domestic cats are agile companions with sharp senses.

## Care Basics

Provide food, water, scratching surfaces, and routine veterinary care.
"""

JSON_OUTLINE = json.dumps(
    {
        "slides": [
            {"content": "## Cats: An Introduction\nDomestic cats are agile companions."},
            {"content": "## Care Basics\nProvide food, water, and routine care."},
        ]
    }
)


def _collect_async_chunks(generator):
    async def _collect():
        return [chunk async for chunk in generator]

    return asyncio.run(_collect())


def _resolution(provider: str):
    client = SimpleNamespace(_presenton_environment={"LLM": provider})
    config = SimpleNamespace(base_url="http://127.0.0.1:3065/v1")
    return (
        ResolvedLLM(client, "deepseek-v4.1-flash", None, None, config),
        "unavailable",
        None,
        "auto",
    )


def _run_outline(events, *, provider="custom", n_slides=2):
    captured = {}

    async def fake_stream_generate_events(_client, **kwargs):
        captured.update(kwargs)
        for event in events:
            yield event

    with patch.object(
        outline_module,
        "_resolve_outline_request",
        return_value=_resolution(provider),
    ), patch.object(
        outline_module, "get_generate_kwargs", side_effect=lambda **kwargs: kwargs
    ), patch.object(
        outline_module,
        "stream_generate_events",
        side_effect=fake_stream_generate_events,
    ):
        chunks = _collect_async_chunks(
            outline_module.generate_ppt_outline(
                content="cats",
                n_slides=n_slides,
                language="English",
            )
        )
    return chunks, captured


def test_custom_provider_uses_prompt_json_without_response_format():
    chunks, captured = _run_outline(
        [
            content_event(MARKDOWN_OUTLINE),
            ResponseStreamCompletionChunk(content=None, finish_reason="stop"),
        ],
        provider="custom",
    )

    assert all(isinstance(chunk, str) for chunk in chunks)
    assert "".join(chunks) == MARKDOWN_OUTLINE
    assert captured["response_format"] is None
    system_prompt = captured["messages"][0].content
    assert "Output format:" in system_prompt
    assert '{"slides": [{"content": "..."}]}' in system_prompt
    outline = parse_presentation_outline("".join(chunks))
    assert len(outline.slides) == 2
    assert outline.slides[0].content.startswith("## Cats: An Introduction")


def test_custom_provider_prompt_json_response_is_returned_unchanged():
    chunks, captured = _run_outline(
        [
            content_event(JSON_OUTLINE),
            ResponseStreamCompletionChunk(content=None, finish_reason="stop"),
        ],
        provider="custom",
    )

    assert "".join(chunks) == JSON_OUTLINE
    assert captured["response_format"] is None
    assert len(parse_presentation_outline("".join(chunks)).slides) == 2


@pytest.mark.parametrize("provider", ["openai", "deepseek", "groq"])
def test_other_providers_keep_json_schema_response_format(provider):
    chunks, captured = _run_outline(
        [
            content_event(JSON_OUTLINE),
            ResponseStreamCompletionChunk(content=None, finish_reason="stop"),
        ],
        provider=provider,
    )

    assert "".join(chunks) == JSON_OUTLINE
    assert isinstance(captured["response_format"], JSONSchemaResponse)
    assert captured["response_format"].type == "json_schema"
    assert "Output format:" not in captured["messages"][0].content


def test_non_json_structured_response_falls_back_to_outline_parser():
    decode_error = json.JSONDecodeError("Expecting value", MARKDOWN_OUTLINE, 0)
    stream_error = LLMError(500, "Expecting value", cause=decode_error)

    async def fake_stream_generate_events(_client, **_kwargs):
        yield content_event(MARKDOWN_OUTLINE)
        raise stream_error

    with patch.object(
        outline_module,
        "_resolve_outline_request",
        return_value=_resolution("openai"),
    ), patch.object(
        outline_module, "get_generate_kwargs", side_effect=lambda **kwargs: kwargs
    ), patch.object(
        outline_module,
        "stream_generate_events",
        side_effect=fake_stream_generate_events,
    ):
        chunks = _collect_async_chunks(
            outline_module.generate_ppt_outline(
                content="cats", n_slides=2, language="English"
            )
        )

    assert chunks == [MARKDOWN_OUTLINE]
    assert len(parse_presentation_outline("".join(chunks)).slides) == 2


@pytest.mark.parametrize(
    ("error", "status"),
    [
        (LLMError(400, "bad request"), 400),
        (LLMError(401, "unauthorized"), 401),
        (LLMError(429, "rate limited"), 429),
        (LLMError(500, "server error"), 500),
        (TimeoutError("timed out"), 504),
    ],
)
def test_non_json_stream_failures_are_still_reported(error, status):
    async def fake_stream_generate_events(_client, **_kwargs):
        yield content_event("partial")
        raise error

    with patch.object(
        outline_module,
        "_resolve_outline_request",
        return_value=_resolution("openai"),
    ), patch.object(
        outline_module, "get_generate_kwargs", side_effect=lambda **kwargs: kwargs
    ), patch.object(
        outline_module,
        "stream_generate_events",
        side_effect=fake_stream_generate_events,
    ), patch.object(
        outline_module,
        "handle_llm_client_exceptions",
        return_value=HTTPException(status_code=status, detail="provider failed"),
    ) as handler:
        chunks = _collect_async_chunks(
            outline_module.generate_ppt_outline(
                content="cats", n_slides=2, language="English"
            )
        )

    assert chunks[0] == "partial"
    assert isinstance(chunks[-1], HTTPException)
    assert chunks[-1].status_code == status
    handler.assert_called_once()


def test_custom_provider_reformat_uses_prompt_json_without_response_format():
    captured = {}

    async def fake_stream_generate_events(_client, **kwargs):
        captured.update(kwargs)
        yield content_event(JSON_OUTLINE)

    with patch.object(
        outline_module,
        "_resolve_outline_request",
        return_value=_resolution("custom"),
    ), patch.object(
        outline_module, "get_generate_kwargs", side_effect=lambda **kwargs: kwargs
    ), patch.object(
        outline_module,
        "stream_generate_events",
        side_effect=fake_stream_generate_events,
    ):
        text = asyncio.run(
            outline_module.reformat_outline_response(MARKDOWN_OUTLINE, n_slides=2)
        )

    assert text == JSON_OUTLINE
    assert captured["response_format"] is None
    assert "Output format:" in captured["messages"][0].content


def test_outline_debug_requires_explicit_switches_and_redacts_secrets(
    monkeypatch, caplog
):
    logger = logging.getLogger("presenton.outline-debug.test")
    monkeypatch.delenv("PRESENTON_OUTLINE_DEBUG", raising=False)
    monkeypatch.delenv("PRESENTON_OUTLINE_DEBUG_RAW", raising=False)

    with caplog.at_level(logging.INFO, logger=logger.name):
        outline_debug.log_outline_debug(logger, "outline_request", provider="custom")
        outline_debug.log_outline_raw(logger, "response", "raw secret")
    assert not caplog.records

    monkeypatch.setenv("PRESENTON_OUTLINE_DEBUG", "1")
    monkeypatch.setenv("PRESENTON_OUTLINE_DEBUG_RAW", "1")
    raw_text = "Authorization: Bearer sk-supersecretvalue api_key=topsecret"
    with caplog.at_level(logging.INFO, logger=logger.name):
        outline_debug.log_outline_debug(logger, "outline_request", provider="custom")
        outline_debug.log_outline_raw(logger, "response", raw_text)

    messages = [record.getMessage() for record in caplog.records]
    assert any(
        "OUTLINE_DEBUG event=outline_request provider='custom'" in message
        for message in messages
    )
    raw_log = next(
        message for message in messages if message.startswith("OUTLINE_DEBUG_RAW")
    )
    assert "sk-supersecretvalue" not in raw_log
    assert "topsecret" not in raw_log
    assert "[redacted]" in raw_log


class _EndpointPresentation:
    def __init__(self, n_slides=2):
        self.id = uuid.uuid4()
        self.web_search = False
        self.file_paths = []
        self.n_slides = n_slides
        self.include_table_of_contents = False
        self.include_title_slide = False
        self.content = "cats"
        self.language = "English"
        self.tone = "default"
        self.verbosity = "default"
        self.instructions = None
        self.outlines = None
        self.title = None

    def model_dump(self, mode="json"):
        return {
            "id": str(self.id),
            "title": self.title,
            "outlines": self.outlines,
        }


class _EndpointSession:
    def __init__(self, presentation):
        self.presentation = presentation
        self.commits = 0

    async def get(self, _model, _id):
        return self.presentation

    def add(self, _obj):
        return None

    async def commit(self):
        self.commits += 1

    async def rollback(self):
        return None


class _EndpointRequest:
    async def is_disconnected(self):
        return False


def test_standard_mode_endpoint_end_to_end_with_custom_provider_markdown():
    presentation = _EndpointPresentation(n_slides=2)
    session = _EndpointSession(presentation)

    async def fake_stream_generate_events(_client, **_kwargs):
        yield content_event(MARKDOWN_OUTLINE)
        yield ResponseStreamCompletionChunk(content=None, finish_reason="stop")

    async def collect():
        with patch.object(
            outline_module,
            "_resolve_outline_request",
            return_value=_resolution("custom"),
        ), patch.object(
            outline_module,
            "get_generate_kwargs",
            side_effect=lambda **kwargs: kwargs,
        ), patch.object(
            outline_module,
            "stream_generate_events",
            side_effect=fake_stream_generate_events,
        ), patch.object(
            outlines_endpoint,
            "get_web_search_route",
            return_value=("unavailable", None),
        ), patch.object(
            outlines_endpoint,
            "get_selected_web_search_provider",
            return_value=SimpleNamespace(value="none"),
        ), patch.object(
            outlines_endpoint.TEMP_FILE_SERVICE,
            "create_temp_dir",
            return_value=tempfile.gettempdir(),
        ), patch.object(
            outlines_endpoint.MEM0_PRESENTATION_MEMORY_SERVICE,
            "store_generation_context",
            new=AsyncMock(),
        ), patch.object(
            outlines_endpoint.MEM0_PRESENTATION_MEMORY_SERVICE,
            "store_generated_outlines",
            new=AsyncMock(),
        ):
            response = await outlines_endpoint.stream_outlines(
                presentation.id,
                _EndpointRequest(),
                session,
            )
            return [chunk async for chunk in response.body_iterator]

    body = "".join(asyncio.run(collect()))

    assert '"type": "complete"' in body
    assert '"type": "error"' not in body
    assert len(presentation.outlines["slides"]) == 2
    assert presentation.outlines["slides"][0]["content"].startswith(
        "## Cats: An Introduction"
    )
    assert presentation.title == "Cats: An Introduction"
    assert session.commits == 1
