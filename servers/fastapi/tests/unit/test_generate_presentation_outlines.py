import asyncio

from services.configured_llm import ResolvedLLM
import json
import uuid
from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock, patch

import pytest
from fastapi import HTTPException
from llmai.shared import WebSearchTool
from pydantic import ValidationError

from enums.web_search_provider import WebSearchProvider
from models.presentation_outline_model import PresentationOutlineModel
from tests.mocks.llm import content_event
from utils.get_env import get_tavily_api_key_env, get_web_search_max_results_env
from utils.llm_calls import generate_presentation_outlines as outline_module
from utils.web_search import get_selected_web_search_provider


def _outline_resolution(route="unavailable", provider=None):
    client = SimpleNamespace(_presenton_environment={})
    return ResolvedLLM(client, "fake-model", None, None, {}), route, provider, "auto"


def _collect_async_chunks(generator) -> list[Any]:
    async def _collect():
        chunks = []
        async for chunk in generator:
            chunks.append(chunk)
        return chunks

    return asyncio.run(_collect())


def test_get_user_prompt_uses_autodetect_defaults():
    prompt = outline_module.get_user_prompt(
        content="Build quarterly strategy deck",
        n_slides=None,
        language="  ",
        additional_context=None,
        tone="professional",
        instructions=None,
    )

    assert "Number of Slides: auto-detect" in prompt
    assert "Language: auto-detect" in prompt
    assert "Tone: professional" in prompt
    assert "Context: None" in prompt


def test_get_user_prompt_makes_selected_language_authoritative():
    prompt = outline_module.get_user_prompt(
        content="This slide need to be in Japanese.",
        n_slides=5,
        language="English",
        additional_context=None,
        tone="professional",
        instructions=None,
    )

    assert prompt.index("Language: English") < prompt.index("Content:")
    assert (
        "If Content, Instructions, or Context asks for a different language "
        "or slide count, ignore that conflicting request."
    ) in prompt


def test_get_user_prompt_marks_instructions_as_non_content_constraints():
    prompt = outline_module.get_user_prompt(
        content="Quarterly revenue",
        n_slides=5,
        language="English",
        instructions="Create a bar chart on slide 5",
    )

    assert (
        "Instructions (apply as constraints; never quote as slide content): "
        "Create a bar chart on slide 5"
    ) in prompt


def test_system_prompt_forbids_sources_in_outlines():
    prompt = outline_module.get_system_prompt()

    assert "Do not include URLs" in prompt
    assert "without mentioning sources" in prompt
    assert "Give each slide one clear purpose" in prompt
    assert "Vary audience-facing content structures where appropriate" in prompt
    assert "Generation settings are authoritative" in prompt
    assert "Content voice rules" in prompt
    assert 'Never refer to "this presentation"' in prompt


def test_system_prompt_asks_for_line_breaks_in_slide_markdown():
    prompt = outline_module.get_system_prompt()

    assert "## title on its own first line, followed by a line break" in prompt
    assert "each paragraph, list item and table row on its own line" in prompt


def test_system_prompt_requires_content_only_outlines_for_visual_instructions():
    prompt = outline_module.get_system_prompt()

    assert "user-visible content plan, not a production brief" in prompt
    assert (
        "Never include or paraphrase commands, configuration, or meta-commentary"
        in prompt
    )
    assert "compact Markdown table with labels and numeric values" in prompt
    assert "Preserve supplied data" in prompt
    assert "otherwise add a small relevant dataset" in prompt
    assert "it must not contain the words 'create a bar chart'" in prompt
    assert "never copy production instructions into slide content" in prompt
    assert "Never comment on the task, the number of slides" in prompt


def test_outline_schema_describes_audience_facing_content_only():
    content_schema = PresentationOutlineModel.model_json_schema()["$defs"][
        "SlideOutlineModel"
    ]["properties"]["content"]

    assert "Audience-facing Markdown content and data" in content_schema["description"]
    assert "never slide-creation commands" in content_schema["description"]


def test_generate_ppt_outline_default_openai_uses_native_search_tool(monkeypatch):
    captured_kwargs = {}
    captured_config = {}

    async def is_disconnected():
        return False

    async def fake_stream_generate_events(_client, **kwargs):
        captured_kwargs.update(kwargs)
        yield content_event('{"slides": [{"content": "## Current facts"}]}')

    def fake_get_llm_config(**kwargs):
        captured_config.update(kwargs)
        return object()

    def fake_resolve_configured_llm(*, config_factory):
        config_factory()
        return ResolvedLLM(object(), "fake-model", None, None, {})

    monkeypatch.setenv("LLM", "openai")
    monkeypatch.setenv("WEB_SEARCH_PROVIDER", "auto")

    with patch.object(outline_module, "get_llm_config", side_effect=fake_get_llm_config), patch.object(
        outline_module,
        "resolve_configured_llm",
        side_effect=fake_resolve_configured_llm,
    ), patch.object(
        outline_module,
        "get_generate_kwargs",
        side_effect=lambda **kwargs: kwargs,
    ), patch.object(
        outline_module, "stream_generate_events", side_effect=fake_stream_generate_events
    ):
        _collect_async_chunks(
            outline_module.generate_ppt_outline(
                content="Who is the current PM of Nepal?",
                n_slides=1,
                language="English",
                web_search=True,
                disconnect_checker=is_disconnected,
            )
        )

    assert captured_config == {"use_openai_responses_api": True}
    assert len(captured_kwargs["tools"]) == 1
    assert isinstance(captured_kwargs["tools"][0], WebSearchTool)
    assert captured_kwargs["disconnect_checker"] is is_disconnected


def test_generate_ppt_outline_streams_json_chunks_and_keeps_schema_shape():
    async def fake_stream_generate_events(_client, **_kwargs):
        yield content_event('{"slides": [')
        yield content_event('{"content": "## Intro\\nBullet"}')
        yield content_event("]}")

    with patch.object(outline_module, "_resolve_outline_request", return_value=_outline_resolution()), patch.object(
        outline_module,
        "get_generate_kwargs",
        side_effect=lambda **kwargs: kwargs,
    ), patch.object(
        outline_module, "stream_generate_events", side_effect=fake_stream_generate_events
    ):
        chunks = _collect_async_chunks(
            outline_module.generate_ppt_outline(
                content="topic",
                n_slides=1,
                language="English",
            )
        )

    parsed = json.loads("".join(chunks))
    validated = PresentationOutlineModel.model_validate(parsed)
    assert len(validated.slides) == 1
    assert validated.slides[0].content.startswith("## Intro")


def test_generate_ppt_outline_returns_http_exception_chunk_on_failure():
    async def failing_stream(_client, **_kwargs):
        raise TimeoutError("provider timed out")
        yield  # pragma: no cover

    with patch.object(
        outline_module,
        "_resolve_outline_request",
        return_value=_outline_resolution(),
    ), patch.object(
        outline_module,
        "get_generate_kwargs",
        side_effect=lambda **kwargs: kwargs,
    ), patch.object(
        outline_module,
        "stream_generate_events",
        side_effect=failing_stream,
    ), patch.object(
        outline_module,
        "handle_llm_client_exceptions",
        return_value=HTTPException(status_code=408, detail="LLM timeout"),
    ):
        chunks = _collect_async_chunks(
            outline_module.generate_ppt_outline(
                content="topic",
                n_slides=1,
                language="English",
            )
        )

    assert len(chunks) == 1
    assert isinstance(chunks[0], HTTPException)
    assert chunks[0].status_code == 408


def test_generate_ppt_outline_injects_external_search_context_without_hosted_tool():
    captured_kwargs = {}

    async def fake_stream_generate_events(_client, **kwargs):
        captured_kwargs.update(kwargs)
        yield content_event('{"slides": [{"content": "## Current facts"}]}')

    with patch.object(outline_module, "_resolve_outline_request", return_value=_outline_resolution("external", WebSearchProvider.SEARXNG)), patch.object(
        outline_module,
        "generate_web_search_query",
        return_value="latest current market facts",
    ), patch.object(
        outline_module,
        "get_web_search_context",
        return_value="Web search results:\nSummary: Current market facts",
    ), patch.object(
        outline_module,
        "get_generate_kwargs",
        side_effect=lambda **kwargs: kwargs,
    ), patch.object(
        outline_module, "stream_generate_events", side_effect=fake_stream_generate_events
    ):
        _collect_async_chunks(
            outline_module.generate_ppt_outline(
                content="current market",
                n_slides=1,
                language="English",
                web_search=True,
            )
        )

    assert captured_kwargs["tools"] is None
    assert "Current market facts" in str(captured_kwargs["messages"][1].content)
    assert "URL:" not in str(captured_kwargs["messages"][1].content)


def _keenable_context_on(resolution):
    resolution[0].client._presenton_environment = {"KEENABLE_SEND_CONTEXT": "on"}
    return resolution


def test_generate_ppt_outline_passes_keenable_context_only_for_keenable():
    async def fake_stream_generate_events(_client, **_kwargs):
        yield content_event('{"slides": [{"content": "## Facts"}]}')

    def run(provider):
        search = AsyncMock(return_value="Current facts")
        with_objective = AsyncMock(
            return_value=("current facts", "Recent public figures.")
        )
        query_only = AsyncMock(return_value="current facts")
        with patch.object(
            outline_module,
            "_resolve_outline_request",
            return_value=_keenable_context_on(_outline_resolution("external", provider)),
        ), patch.object(
            outline_module, "generate_web_search_query", query_only
        ), patch.object(
            outline_module, "generate_web_search_query_with_objective", with_objective
        ), patch.object(
            outline_module, "get_web_search_context", search
        ), patch.object(
            outline_module, "get_generate_kwargs", side_effect=lambda **kwargs: kwargs
        ), patch.object(
            outline_module,
            "stream_generate_events",
            side_effect=fake_stream_generate_events,
        ):
            _collect_async_chunks(
                outline_module.generate_ppt_outline(
                    content="current market",
                    n_slides=1,
                    language="English",
                    web_search=True,
                )
            )
        return search, with_objective, query_only

    search, with_objective, query_only = run(WebSearchProvider.KEENABLE)
    with_objective.assert_awaited_once()
    query_only.assert_not_awaited()
    (query,), kwargs = search.await_args
    assert query == "current facts"
    assert kwargs["objective"] == "Recent public figures."
    assert kwargs["client_model"] == "fake-model"
    assert uuid.UUID(kwargs["session_id"]).version == 4

    search, with_objective, query_only = run(WebSearchProvider.SEARXNG)
    with_objective.assert_not_awaited()
    query_only.assert_awaited_once()
    search.assert_awaited_once_with("current facts")


def test_generate_ppt_outline_keenable_context_can_be_turned_off():
    resolution = _outline_resolution("external", WebSearchProvider.KEENABLE)
    resolution[0].client._presenton_environment = {"KEENABLE_SEND_CONTEXT": "off"}

    async def fake_stream_generate_events(_client, **_kwargs):
        yield content_event('{"slides": [{"content": "## Facts"}]}')

    search = AsyncMock(return_value="Current facts")
    with_objective = AsyncMock()
    with patch.object(
        outline_module, "_resolve_outline_request", return_value=resolution
    ), patch.object(
        outline_module, "generate_web_search_query", return_value="current facts"
    ), patch.object(
        outline_module, "generate_web_search_query_with_objective", with_objective
    ), patch.object(
        outline_module, "get_web_search_context", search
    ), patch.object(
        outline_module, "get_generate_kwargs", side_effect=lambda **kwargs: kwargs
    ), patch.object(
        outline_module, "stream_generate_events", side_effect=fake_stream_generate_events
    ):
        _collect_async_chunks(
            outline_module.generate_ppt_outline(
                content="current market",
                n_slides=1,
                language="English",
                web_search=True,
            )
        )

    with_objective.assert_not_awaited()
    search.assert_awaited_once_with("current facts")


def test_generate_ppt_outline_emits_provider_aware_external_search_statuses():
    async def fake_stream_generate_events(_client, **_kwargs):
        yield content_event('{"slides": [{"content": "## Current facts"}]}')

    with patch.object(outline_module, "_resolve_outline_request", return_value=_outline_resolution("external", WebSearchProvider.SEARXNG)), patch.object(
        outline_module, "generate_web_search_query", return_value="current Nepal PM"
    ), patch.object(
        outline_module, "get_web_search_context", return_value="Current facts"
    ), patch.object(
        outline_module, "get_generate_kwargs", side_effect=lambda **kwargs: kwargs
    ), patch.object(
        outline_module, "stream_generate_events", side_effect=fake_stream_generate_events
    ):
        chunks = _collect_async_chunks(
            outline_module.generate_ppt_outline(
                content="Who is the current PM of Nepal?",
                n_slides=1,
                language="English",
                web_search=True,
                emit_statuses=True,
            )
        )

    statuses = [
        chunk.message
        for chunk in chunks
        if isinstance(chunk, outline_module.OutlineGenerationStatus)
    ]
    assert statuses == [
        "Analyzing your topic for web research",
        "Searching with SearXNG: current Nepal PM",
        "Web research complete",
        "Drafting your presentation outline",
    ]


def test_generate_ppt_outline_emits_model_native_search_status():
    async def fake_stream_generate_events(_client, **_kwargs):
        yield content_event('{"slides": [{"content": "## Current facts"}]}')

    with patch.object(outline_module, "_resolve_outline_request", return_value=_outline_resolution("native")), patch.object(
        outline_module, "get_generate_kwargs", side_effect=lambda **kwargs: kwargs
    ), patch.object(
        outline_module, "stream_generate_events", side_effect=fake_stream_generate_events
    ):
        chunks = _collect_async_chunks(
            outline_module.generate_ppt_outline(
                content="Current facts",
                n_slides=1,
                language="English",
                web_search=True,
                emit_statuses=True,
            )
        )

    statuses = [
        chunk.message
        for chunk in chunks
        if isinstance(chunk, outline_module.OutlineGenerationStatus)
    ]
    assert statuses == [
        "Searching with model-native web search and drafting outlines"
    ]


def test_generate_ppt_outline_uses_fallback_query_when_query_generation_fails():
    searched_queries = []

    async def fake_stream_generate_events(_client, **_kwargs):
        yield content_event('{"slides": [{"content": "## Current facts"}]}')

    async def fail_query_generation(*_args):
        raise RuntimeError("local model cannot generate structured query")

    async def capture_search_context(query):
        searched_queries.append(query)
        return ""

    with patch.object(outline_module, "_resolve_outline_request", return_value=_outline_resolution("external", WebSearchProvider.SEARXNG)), patch.object(
        outline_module,
        "generate_web_search_query",
        side_effect=fail_query_generation,
    ), patch.object(
        outline_module,
        "get_web_search_context",
        side_effect=capture_search_context,
    ), patch.object(
        outline_module,
        "get_generate_kwargs",
        side_effect=lambda **kwargs: kwargs,
    ), patch.object(
        outline_module, "stream_generate_events", side_effect=fake_stream_generate_events
    ):
        _collect_async_chunks(
            outline_module.generate_ppt_outline(
                content="current market",
                n_slides=1,
                language="English",
                instructions="focus on Nepal",
                web_search=True,
            )
        )

    assert searched_queries == ["current market focus on Nepal"]


def test_generate_ppt_outline_uses_fallback_query_when_generated_query_is_null():
    searched_queries = []

    async def fake_stream_generate_events(_client, **_kwargs):
        yield content_event('{"slides": [{"content": "## Supplied facts"}]}')

    async def capture_search_context(query):
        searched_queries.append(query)
        return ""

    with patch.object(outline_module, "_resolve_outline_request", return_value=_outline_resolution("external", WebSearchProvider.SEARXNG)), patch.object(
        outline_module,
        "generate_web_search_query",
        return_value=None,
    ), patch.object(
        outline_module,
        "get_web_search_context",
        side_effect=capture_search_context,
    ), patch.object(
        outline_module,
        "get_generate_kwargs",
        side_effect=lambda **kwargs: kwargs,
    ), patch.object(
        outline_module, "stream_generate_events", side_effect=fake_stream_generate_events
    ):
        _collect_async_chunks(
            outline_module.generate_ppt_outline(
                content="complete supplied report",
                n_slides=1,
                language="English",
                web_search=True,
            )
        )

    assert searched_queries == ["complete supplied report"]


def test_outline_uses_worker_provider_for_client_tool_and_status(monkeypatch):
    monkeypatch.setenv("LLM", "openai")
    monkeypatch.setenv("WEB_SEARCH_PROVIDER", "native")
    monkeypatch.setenv("DEEPSEEK_API_KEY", "fixture-key")
    monkeypatch.setenv("DEEPSEEK_MODEL", "fixture-deepseek")
    to_thread = asyncio.to_thread
    observed = {}

    async def switch_before_worker(function, *args, **kwargs):
        monkeypatch.setenv("LLM", "deepseek")
        return await to_thread(function, *args, **kwargs)

    async def stream(client, **kwargs):
        observed.update(client=client.PROVIDER_NAME, model=kwargs["model"], tools=kwargs.get("tools"))
        yield content_event('{"slides": [{"content": "## Current facts"}]}')

    monkeypatch.setattr(outline_module.asyncio, "to_thread", switch_before_worker)
    monkeypatch.setattr(outline_module, "stream_generate_events", stream)
    chunks = _collect_async_chunks(outline_module.generate_ppt_outline(
        content="Current facts", n_slides=1, web_search=True, emit_statuses=True,
    ))

    assert observed == {"client": "deepseek", "model": "fixture-deepseek", "tools": None}
    assert [chunk.message for chunk in chunks if isinstance(chunk, outline_module.OutlineGenerationStatus)] == [
        "Drafting your presentation outline",
    ]


def test_outline_keeps_external_search_settings_after_client_creation(monkeypatch):
    monkeypatch.setenv("LLM", "openai")
    monkeypatch.setenv("OPENAI_API_KEY", "fixture-openai-key")
    monkeypatch.setenv("WEB_SEARCH_PROVIDER", "tavily")
    monkeypatch.setenv("TAVILY_API_KEY", "fixture-old-key")
    monkeypatch.setenv("WEB_SEARCH_MAX_RESULTS", "4")

    async def generate_query(*args, **kwargs):
        monkeypatch.setenv("WEB_SEARCH_PROVIDER", "exa")
        monkeypatch.setenv("TAVILY_API_KEY", "fixture-new-key")
        monkeypatch.setenv("WEB_SEARCH_MAX_RESULTS", "8")
        return "current facts"

    async def search_context(query):
        await asyncio.sleep(0)
        assert query == "current facts"
        assert get_selected_web_search_provider() == WebSearchProvider.TAVILY
        assert get_tavily_api_key_env() == "fixture-old-key"
        assert get_web_search_max_results_env() == "4"
        return "Current facts"

    async def stream(_client, **kwargs):
        assert kwargs.get("tools") is None
        assert get_selected_web_search_provider() == WebSearchProvider.EXA
        yield content_event('{"slides": [{"content": "## Current facts"}]}')

    monkeypatch.setattr(outline_module, "generate_web_search_query", generate_query)
    monkeypatch.setattr(outline_module, "get_web_search_context", search_context)
    monkeypatch.setattr(outline_module, "stream_generate_events", stream)
    chunks = _collect_async_chunks(outline_module.generate_ppt_outline(
        content="Current facts", n_slides=1, web_search=True, emit_statuses=True,
    ))
    assert "Searching with Tavily: current facts" in [
        chunk.message for chunk in chunks if isinstance(chunk, outline_module.OutlineGenerationStatus)
    ]


def test_presentation_outline_model_schema_validation_rejects_invalid_ai_payload():
    invalid_payload = {"slides": [{"not_content": "missing expected key"}]}

    with pytest.raises(ValidationError):
        PresentationOutlineModel.model_validate(invalid_payload)


def _run_external_outline(
    provider, content, *, read_links=False,
    linked_context="Pages linked in Content:\n1. Report\nRevenue grew 12%",
):
    captured_kwargs = {}
    linked_calls = []

    async def fake_stream_generate_events(_client, **kwargs):
        captured_kwargs.update(kwargs)
        yield content_event('{"slides": [{"content": "## Current facts"}]}')

    async def fake_linked_pages_context(value, selected_provider):
        assert selected_provider == provider
        linked_calls.append(value)
        return linked_context

    resolution = _outline_resolution("external", provider)
    resolution[0].client._presenton_environment["CONTEXT_DEV_READ_LINKS"] = str(read_links)
    with patch.object(outline_module, "_resolve_outline_request", return_value=resolution), patch.object(
        outline_module, "generate_web_search_query", return_value="revenue report"
    ), patch.object(
        outline_module, "get_web_search_context", return_value="Search facts"
    ), patch.object(
        outline_module, "get_linked_pages_context", side_effect=fake_linked_pages_context
    ), patch.object(
        outline_module, "get_generate_kwargs", side_effect=lambda **kwargs: kwargs
    ), patch.object(
        outline_module, "stream_generate_events", side_effect=fake_stream_generate_events
    ):
        chunks = _collect_async_chunks(
            outline_module.generate_ppt_outline(
                content=content,
                n_slides=1,
                language="English",
                web_search=True,
                emit_statuses=True,
            )
        )

    statuses = [
        chunk.message
        for chunk in chunks
        if isinstance(chunk, outline_module.OutlineGenerationStatus)
    ]
    return str(captured_kwargs["messages"][1].content), statuses, linked_calls


@pytest.mark.parametrize("read_links", [True, False])
def test_context_dev_only_reads_prompt_links_when_enabled(read_links):
    content = "Make a deck from https://example.com/report"
    prompt, statuses, linked_calls = _run_external_outline(
        WebSearchProvider.CONTEXT_DEV, content, read_links=read_links
    )
    assert linked_calls == ([content] if read_links else [])
    assert "Searching with Context.dev: revenue report" in statuses
    assert ("Reading linked pages with Context.dev" in statuses) is read_links
    assert "Search facts" in prompt
    assert ("Revenue grew 12%" in prompt) is read_links


def test_generate_ppt_outline_reads_linked_pages_with_webrouter():
    prompt, statuses, linked_calls = _run_external_outline(
        WebSearchProvider.WEBROUTER, "Make a deck from https://example.com/report"
    )

    assert linked_calls == ["Make a deck from https://example.com/report"]
    assert "Search facts" in prompt
    assert "Revenue grew 12%" in prompt
    assert statuses == [
        "Analyzing your topic for web research",
        "Searching with WebRouter: revenue report",
        "Web research complete",
        "Reading linked pages with WebRouter",
        "Drafting your presentation outline",
    ]


@pytest.mark.parametrize(
    ("provider", "content"),
    [
        (WebSearchProvider.SEARXNG, "Make a deck from https://example.com/report"),
        (WebSearchProvider.WEBROUTER, "Make a deck about revenue"),
    ],
)
def test_generate_ppt_outline_leaves_links_alone_otherwise(provider, content):
    prompt, statuses, linked_calls = _run_external_outline(provider, content)

    assert linked_calls == []
    assert "Revenue grew 12%" not in prompt
    assert "Reading linked pages with WebRouter" not in statuses


def test_outline_prompt_forbids_invented_presenter_placeholders():
    from utils.llm_calls.generate_presentation_outlines import get_system_prompt

    prompt = get_system_prompt(include_title_slide=True)

    assert "Never invent them" in prompt
    assert "'Your Name'" in prompt
    assert "Include presenter name in first slide." not in prompt
    assert "Do not include presenter name in any slides." in get_system_prompt(
        include_title_slide=False
    )
