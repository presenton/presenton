import asyncio
import logging
from urllib.parse import urlsplit

import pytest
from fastapi import HTTPException

from enums.llm_provider import LLMProvider
from enums.web_search_provider import WebSearchProvider
from utils import web_search


def test_auto_uses_native_search_for_supported_llm(monkeypatch):
    monkeypatch.setenv("LLM", LLMProvider.OPENAI.value)
    monkeypatch.setenv("WEB_SEARCH_PROVIDER", WebSearchProvider.AUTO.value)

    assert web_search.should_use_native_web_search() is True
    assert web_search.should_expose_external_web_search_tool() is False


def test_auto_reports_unavailable_without_configured_external_provider(monkeypatch):
    monkeypatch.setenv("LLM", LLMProvider.OLLAMA.value)
    monkeypatch.setenv("WEB_SEARCH_PROVIDER", WebSearchProvider.AUTO.value)

    assert web_search.should_use_native_web_search() is False
    assert web_search.should_expose_external_web_search_tool() is False


def test_auto_still_hides_external_search_when_configured(monkeypatch):
    monkeypatch.setenv("LLM", LLMProvider.OLLAMA.value)
    monkeypatch.setenv("WEB_SEARCH_PROVIDER", WebSearchProvider.AUTO.value)

    assert web_search.should_use_native_web_search() is False
    assert web_search.should_expose_external_web_search_tool() is False


def test_get_web_search_route_reports_unavailable_without_configured_external_provider(monkeypatch):
    monkeypatch.setenv("LLM", LLMProvider.OLLAMA.value)
    monkeypatch.setenv("WEB_SEARCH_PROVIDER", WebSearchProvider.AUTO.value)

    assert web_search.get_web_search_route() == ("unavailable", None)


def test_explicit_external_search_overrides_native_llm(monkeypatch):
    monkeypatch.setenv("LLM", LLMProvider.OPENAI.value)
    monkeypatch.setenv("WEB_SEARCH_PROVIDER", WebSearchProvider.TAVILY.value)

    assert web_search.should_use_native_web_search() is False
    assert web_search.should_expose_external_web_search_tool() is True


def test_explicit_brave_search_is_supported(monkeypatch):
    monkeypatch.setenv("WEB_SEARCH_PROVIDER", WebSearchProvider.BRAVE.value)

    assert web_search.resolve_external_web_search_provider() == WebSearchProvider.BRAVE
    assert web_search.should_expose_external_web_search_tool() is True


def test_explicit_serper_search_is_supported(monkeypatch):
    monkeypatch.setenv("WEB_SEARCH_PROVIDER", WebSearchProvider.SERPER.value)

    assert web_search.resolve_external_web_search_provider() == WebSearchProvider.SERPER
    assert web_search.should_expose_external_web_search_tool() is True


def test_explicit_exa_search_is_supported(monkeypatch):
    monkeypatch.setenv("WEB_SEARCH_PROVIDER", WebSearchProvider.EXA.value)

    assert web_search.resolve_external_web_search_provider() == WebSearchProvider.EXA
    assert web_search.should_expose_external_web_search_tool() is True


def test_explicit_native_search_does_not_fallback_for_unsupported_llm(monkeypatch):
    monkeypatch.setenv("LLM", LLMProvider.OLLAMA.value)
    monkeypatch.setenv("WEB_SEARCH_PROVIDER", WebSearchProvider.NATIVE.value)

    assert web_search.should_use_native_web_search() is False
    assert web_search.should_expose_external_web_search_tool() is False


def test_auto_does_not_expose_external_search_when_native_tools_are_unavailable(monkeypatch):
    monkeypatch.setenv("LLM", LLMProvider.GOOGLE.value)
    monkeypatch.setenv("WEB_SEARCH_PROVIDER", WebSearchProvider.AUTO.value)

    assert web_search.should_use_native_web_search() is True
    assert (
        web_search.should_expose_external_web_search_tool(
            native_search_available=False
        )
        is False
    )


def test_format_web_search_context_excludes_source_urls():
    context = web_search.format_web_search_context(
        [
            web_search.WebSearchResult(
                title="Presenton",
                url="https://example.com/presenton",
                snippet=(
                    "Presentation generation [6][7] with "
                    "[documentation](https://example.com/docs)"
                ),
            )
        ]
    )

    assert "Web search results" in context
    assert "https://example.com/presenton" not in context
    assert "https://example.com/docs" not in context
    assert "URL:" not in context
    assert "[6]" not in context
    assert "documentation" in context
    assert "Presentation generation" in context


def test_auto_does_not_resolve_external_provider_from_configuration(monkeypatch):
    monkeypatch.setenv("WEB_SEARCH_PROVIDER", WebSearchProvider.AUTO.value)
    monkeypatch.setenv("SEARXNG_BASE_URL", "http://127.0.0.1:8080")
    monkeypatch.setenv("TAVILY_API_KEY", "configured-tavily-key")

    assert web_search.resolve_external_web_search_provider() is None


def test_explicit_external_provider_is_not_replaced(monkeypatch):
    monkeypatch.setenv("WEB_SEARCH_PROVIDER", WebSearchProvider.SEARXNG.value)
    monkeypatch.setenv("SEARXNG_BASE_URL", "http://127.0.0.1:8080")

    assert (
        web_search.resolve_external_web_search_provider()
        == WebSearchProvider.SEARXNG
    )


def test_web_search_route_reports_actual_external_provider(monkeypatch):
    monkeypatch.setenv("LLM", LLMProvider.OPENAI.value)
    monkeypatch.setenv("WEB_SEARCH_PROVIDER", WebSearchProvider.SEARXNG.value)
    monkeypatch.setenv("SEARXNG_BASE_URL", "http://127.0.0.1:8080")

    assert web_search.get_web_search_route() == (
        "external",
        WebSearchProvider.SEARXNG,
    )


def test_web_search_route_reports_model_native(monkeypatch):
    monkeypatch.setenv("LLM", LLMProvider.OPENAI.value)
    monkeypatch.setenv("WEB_SEARCH_PROVIDER", WebSearchProvider.AUTO.value)

    assert web_search.get_web_search_route() == ("native", None)


def test_searxng_accepts_base_or_search_url(monkeypatch):
    monkeypatch.setenv("SEARXNG_BASE_URL", "http://127.0.0.1:8080")
    assert web_search._get_searxng_search_url() == "http://127.0.0.1:8080/search"

    monkeypatch.setenv(
        "SEARXNG_BASE_URL",
        "http://127.0.0.1:8080/search?q=ignored&format=json",
    )
    assert web_search._get_searxng_search_url() == "http://127.0.0.1:8080/search"


def test_searxng_log_url_redacts_credentials():
    assert (
        web_search._redact_url_credentials("http://user:secret@127.0.0.1:8080/search")
        == "http://***:***@127.0.0.1:8080/search"
    )


def test_search_web_logs_provider_and_clamps_max_results(monkeypatch, caplog):
    captured = {}

    class FakeSession:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *_args):
            return None

    async def fake_search(_session, query, limit):
        captured.update(query=query, limit=limit)
        return [
            web_search.WebSearchResult(
                title="Presenton",
                url="https://example.com/presenton",
            )
    ]

    monkeypatch.setenv("WEB_SEARCH_PROVIDER", WebSearchProvider.SEARXNG.value)
    monkeypatch.setattr(
        web_search.aiohttp,
        "ClientSession",
        lambda **_kwargs: FakeSession(),
    )
    monkeypatch.setattr(web_search, "_search_searxng", fake_search)
    caplog.set_level(logging.INFO, logger=web_search.__name__)

    results = asyncio.run(web_search.search_web(" current facts ", max_results=50))

    assert captured == {"query": "current facts", "limit": 10}
    assert len(results) == 1
    assert "provider=searxng" in caplog.text
    assert "results=1" in caplog.text


def test_exa_search_requests_highlights_and_maps_results(monkeypatch):
    captured = {}

    class FakeResponse:
        status = 200

        async def __aenter__(self):
            return self

        async def __aexit__(self, *_args):
            return None

        async def json(self, content_type=None):
            return {
                "results": [
                    {
                        "title": "Presenton",
                        "url": "https://example.com/presenton",
                        "highlights": ["AI presentations.", "Open source."],
                    },
                    {
                        "title": "Fallback",
                        "url": "https://example.com/fallback",
                        "highlights": [],
                        "summary": "Summary fallback.",
                    },
                ]
            }

    class FakeSession:
        def post(self, url, json, headers):
            captured.update(url=url, json=json, headers=headers)
            return FakeResponse()

    monkeypatch.setenv("EXA_API_KEY", "test-exa-key")

    results = asyncio.run(
        web_search._search_exa(FakeSession(), "presentation ai", 2)
    )

    assert captured == {
        "url": "https://api.exa.ai/search",
        "json": {
            "query": "presentation ai",
            "numResults": 2,
            "contents": {"highlights": True},
        },
        "headers": {"x-api-key": "test-exa-key"},
    }
    assert results == [
        web_search.WebSearchResult(
            title="Presenton",
            url="https://example.com/presenton",
            snippet="AI presentations. Open source.",
        ),
        web_search.WebSearchResult(
            title="Fallback",
            url="https://example.com/fallback",
            snippet="Summary fallback.",
        ),
    ]


def test_explicit_firecrawl_search_is_supported(monkeypatch):
    monkeypatch.setenv("WEB_SEARCH_PROVIDER", WebSearchProvider.FIRECRAWL.value)

    assert web_search.resolve_external_web_search_provider() == WebSearchProvider.FIRECRAWL
    assert web_search.should_expose_external_web_search_tool() is True


def test_firecrawl_search_requests_web_results_and_maps_results(monkeypatch):
    captured = {}

    class FakeResponse:
        status = 200

        async def __aenter__(self):
            return self

        async def __aexit__(self, *_args):
            return None

        async def json(self, content_type=None):
            return {
                "success": True,
                "data": {
                    "web": [
                        {
                            "title": "Presenton",
                            "url": "https://example.com/presenton",
                            "description": "Open-source AI presentations.",
                        },
                        {
                            "title": "Missing URL",
                            "description": "Skipped.",
                        },
                        {
                            "title": "Docs",
                            "url": "https://example.com/docs",
                        },
                    ]
                },
            }

    class FakeSession:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *_args):
            return None

        def post(self, url, json, headers):
            captured.update(url=url, json=json, headers=headers)
            return FakeResponse()

    monkeypatch.setenv("WEB_SEARCH_PROVIDER", WebSearchProvider.FIRECRAWL.value)
    monkeypatch.setenv("FIRECRAWL_API_KEY", "test-firecrawl-key")
    monkeypatch.setattr(
        web_search.aiohttp,
        "ClientSession",
        lambda **_kwargs: FakeSession(),
    )

    results = asyncio.run(web_search.search_web("presentation ai", max_results=3))

    assert captured == {
        "url": "https://api.firecrawl.dev/v2/search",
        "json": {"query": "presentation ai", "limit": 3, "origin": "presenton"},
        "headers": {"Authorization": "Bearer test-firecrawl-key"},
    }
    assert results == [
        web_search.WebSearchResult(
            title="Presenton",
            url="https://example.com/presenton",
            snippet="Open-source AI presentations.",
        ),
        web_search.WebSearchResult(
            title="Docs",
            url="https://example.com/docs",
            snippet="",
        ),
    ]


def test_firecrawl_search_requires_api_key(monkeypatch):
    monkeypatch.delenv("FIRECRAWL_API_KEY", raising=False)

    class FakeSession:
        def post(self, *_args, **_kwargs):
            raise AssertionError("request should not be sent without an API key")

    with pytest.raises(HTTPException, match="FIRECRAWL_API_KEY is not configured"):
        asyncio.run(web_search._search_firecrawl(FakeSession(), "presentation ai", 3))


def _keenable_fake_session(captured):
    class FakeResponse:
        status = 200

        async def __aenter__(self):
            return self

        async def __aexit__(self, *_args):
            return None

        async def json(self, content_type=None):
            return {
                "results": [
                    {
                        "title": "Presenton",
                        "url": "https://example.com/presenton",
                        "description": "",
                        "snippet": "AI presentations.",
                    },
                    {
                        "title": "Fallback",
                        "url": "https://example.com/fallback",
                        "description": "Description fallback.",
                    },
                ]
            }

    class FakeSession:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *_args):
            return None

        def post(self, url, json, headers):
            captured.update(url=url, json=json, headers=headers)
            return FakeResponse()

    return FakeSession()


def test_keenable_search_is_keyless_by_default(monkeypatch):
    monkeypatch.setenv("WEB_SEARCH_PROVIDER", WebSearchProvider.KEENABLE.value)
    monkeypatch.delenv("KEENABLE_API_KEY", raising=False)
    captured = {}
    monkeypatch.setattr(
        web_search.aiohttp,
        "ClientSession",
        lambda **_kwargs: _keenable_fake_session(captured),
    )

    results = asyncio.run(web_search.search_web("presentation ai", max_results=2))

    assert captured == {
        "url": "https://api.keenable.ai/v1/search/public",
        "json": {"query": "presentation ai", "max_results": 2},
        "headers": {"X-Keenable-Title": "Presenton"},
    }
    assert results == [
        web_search.WebSearchResult(
            title="Presenton",
            url="https://example.com/presenton",
            snippet="AI presentations.",
        ),
        web_search.WebSearchResult(
            title="Fallback",
            url="https://example.com/fallback",
            snippet="Description fallback.",
        ),
    ]


def test_keenable_search_uses_key_when_configured(monkeypatch):
    monkeypatch.setenv("KEENABLE_API_KEY", "test-keenable-key")
    captured = {}

    asyncio.run(
        web_search._search_keenable(_keenable_fake_session(captured), "presentation ai", 3)
    )

    assert captured["url"] == "https://api.keenable.ai/v1/search"
    assert captured["headers"] == {"X-API-Key": "test-keenable-key"}


def _keenable_search(monkeypatch, **kwargs):
    monkeypatch.setenv("WEB_SEARCH_PROVIDER", WebSearchProvider.KEENABLE.value)
    monkeypatch.delenv("KEENABLE_API_KEY", raising=False)
    captured = {}
    monkeypatch.setattr(
        web_search.aiohttp,
        "ClientSession",
        lambda **_kwargs: _keenable_fake_session(captured),
    )
    asyncio.run(web_search.search_web("presentation ai", max_results=2, **kwargs))
    return captured


def test_keenable_search_sends_objective_session_and_model_when_given(monkeypatch):
    monkeypatch.setenv("KEENABLE_SEND_CONTEXT", "on")
    captured = _keenable_search(
        monkeypatch,
        objective="  Facts a useful page   would state.  ",
        session_id="3f2b8c1e-5a47-4c0e-9d1a-0b7f6e2a9c11",
        client_model="gpt-5.1",
    )

    assert captured["json"] == {
        "query": "presentation ai",
        "max_results": 2,
        "objective": "Facts a useful page would state.",
    }
    assert captured["headers"] == {
        "X-Keenable-Title": "Presenton",
        "X-Keenable-Session-Id": "3f2b8c1e-5a47-4c0e-9d1a-0b7f6e2a9c11",
        "X-Keenable-Client-Model": "gpt-5.1",
    }


def test_keenable_search_sends_nothing_new_for_blank_values(monkeypatch):
    captured = _keenable_search(
        monkeypatch, objective="   ", session_id="", client_model=None
    )

    assert captured["json"] == {"query": "presentation ai", "max_results": 2}
    assert captured["headers"] == {"X-Keenable-Title": "Presenton"}


def test_keenable_search_caps_objective_and_drops_malformed_ids(monkeypatch):
    monkeypatch.setenv("KEENABLE_SEND_CONTEXT", "on")
    captured = _keenable_search(
        monkeypatch,
        objective="x" * 1500,
        session_id="jane@example.com",
        client_model="my model name",
    )

    assert captured["json"]["objective"] == "x" * 1000
    assert captured["headers"] == {"X-Keenable-Title": "Presenton"}


@pytest.mark.parametrize("value", [None, "", "off", "0", "false", "No", " OFF ", "maybe"])
def test_keenable_send_context_is_off_unless_turned_on(monkeypatch, value):
    if value is None:
        monkeypatch.delenv("KEENABLE_SEND_CONTEXT", raising=False)
    else:
        monkeypatch.setenv("KEENABLE_SEND_CONTEXT", value)

    captured = _keenable_search(
        monkeypatch,
        objective="Facts a useful page would state.",
        session_id="3f2b8c1e-5a47-4c0e-9d1a-0b7f6e2a9c11",
        client_model="gpt-5.1",
    )

    assert captured["json"] == {"query": "presentation ai", "max_results": 2}
    assert captured["headers"] == {"X-Keenable-Title": "Presenton"}


def test_keenable_context_is_not_sent_to_other_providers(monkeypatch):
    monkeypatch.setenv("WEB_SEARCH_PROVIDER", WebSearchProvider.SERPER.value)
    monkeypatch.setenv("SERPER_API_KEY", "serper-key")
    captured = {}
    monkeypatch.setattr(
        web_search.aiohttp,
        "ClientSession",
        lambda **_kwargs: _keenable_fake_session(captured),
    )

    asyncio.run(
        web_search.search_web(
            "presentation ai",
            max_results=2,
            objective="Facts a useful page would state.",
            session_id="3f2b8c1e-5a47-4c0e-9d1a-0b7f6e2a9c11",
            client_model="gpt-5.1",
        )
    )

    assert captured["json"] == {"q": "presentation ai", "num": 2}
    assert captured["headers"] == {"X-API-KEY": "serper-key"}


def test_new_keenable_session_id_is_a_valid_random_id():
    first = web_search.new_keenable_session_id()
    second = web_search.new_keenable_session_id()

    assert first != second
    assert web_search._KEENABLE_SESSION_ID_PATTERN.fullmatch(first)


def test_explicit_webrouter_search_is_supported(monkeypatch):
    monkeypatch.setenv("WEB_SEARCH_PROVIDER", WebSearchProvider.WEBROUTER.value)

    assert web_search.resolve_external_web_search_provider() == WebSearchProvider.WEBROUTER
    assert web_search.get_web_search_route(LLMProvider.OPENAI) == (
        "external",
        WebSearchProvider.WEBROUTER,
    )


def _fake_webrouter(captured, results):
    class FakeResponse:
        def __init__(self):
            self.results = results

    class FakeRouter:
        def __init__(self, **kwargs):
            captured["init"] = kwargs

        async def __aenter__(self):
            return self

        async def __aexit__(self, *_args):
            captured["closed"] = True

        async def search(self, query, **kwargs):
            captured["search"] = {"query": query, **kwargs}
            return FakeResponse()

    return FakeRouter


def test_webrouter_search_is_keyless_and_maps_results(monkeypatch):
    import web_router

    monkeypatch.setenv("WEB_SEARCH_PROVIDER", WebSearchProvider.WEBROUTER.value)
    captured = {}
    results = [
        web_router.SearchResult(
            title="Presenton",
            url="https://example.com/presenton",
            description="AI presentations.",
            content="Longer page content.",
        ),
        web_router.SearchResult(
            title="Content fallback",
            url="https://example.com/content",
            content="Only content.",
        ),
        web_router.SearchResult(title="", url="https://example.com/untitled"),
    ]
    monkeypatch.setattr(web_router, "AsyncWebRouter", _fake_webrouter(captured, results))

    found = asyncio.run(web_search.search_web("presentation ai", max_results=3))

    assert captured["init"] == {"use_environment": False}
    assert captured["search"] == {
        "query": "presentation ai",
        "max_results": 3,
        "timeout": 15,
        "data_apis": False,
    }
    assert captured["closed"] is True
    assert found == [
        web_search.WebSearchResult(
            title="Presenton",
            url="https://example.com/presenton",
            snippet="AI presentations.",
        ),
        web_search.WebSearchResult(
            title="Content fallback",
            url="https://example.com/content",
            snippet="Only content.",
        ),
    ]


def test_webrouter_keyless_router_ignores_provider_keys_in_environment(monkeypatch):
    from web_router import AsyncWebRouter
    from web_router.exceptions import ConfigurationError

    monkeypatch.setenv("TAVILY_API_KEY", "tvly-env-only-test-key")

    router = AsyncWebRouter(use_environment=False)
    try:
        with pytest.raises(ConfigurationError):
            router.get_provider("tavily")
    finally:
        asyncio.run(router.aclose())


def test_explicit_tinyfish_search_is_supported(monkeypatch):
    monkeypatch.setenv("WEB_SEARCH_PROVIDER", WebSearchProvider.TINYFISH.value)

    assert web_search.resolve_external_web_search_provider() == WebSearchProvider.TINYFISH
    assert web_search.should_expose_external_web_search_tool() is True


def test_tinyfish_search_requests_results_and_maps_results(monkeypatch):
    captured = {}

    class FakeResponse:
        status = 200

        async def __aenter__(self):
            return self

        async def __aexit__(self, *_args):
            return None

        async def json(self, content_type=None):
            return {
                "query": "presentation ai",
                "results": [
                    {
                        "position": 1,
                        "site_name": "example.com",
                        "title": "Presenton",
                        "url": "https://example.com/presenton",
                        "snippet": "Open-source AI presentations.",
                    },
                    {
                        "position": 2,
                        "site_name": "example.com",
                        "title": "Missing URL",
                        "snippet": "Skipped.",
                    },
                    {
                        "position": 3,
                        "site_name": "example.com",
                        "title": "Docs",
                        "url": "https://example.com/docs",
                    },
                    {
                        "position": 4,
                        "site_name": "example.com",
                        "title": "Over limit",
                        "url": "https://example.com/over-limit",
                        "snippet": "Dropped by the limit.",
                    },
                ],
                "total_results": 4,
                "page": 0,
            }

    class FakeSession:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *_args):
            return None

        def get(self, url, params, headers):
            captured.update(url=url, params=params, headers=headers)
            return FakeResponse()

    monkeypatch.setenv("WEB_SEARCH_PROVIDER", WebSearchProvider.TINYFISH.value)
    monkeypatch.setenv("TINYFISH_API_KEY", "test-tinyfish-key")
    monkeypatch.setattr(
        web_search.aiohttp,
        "ClientSession",
        lambda **_kwargs: FakeSession(),
    )

    results = asyncio.run(web_search.search_web("presentation ai", max_results=3))

    assert captured == {
        "url": "https://api.search.tinyfish.ai",
        "params": {"query": "presentation ai"},
        "headers": {"X-API-Key": "test-tinyfish-key", "X-TF-Client-Name": "presenton"},
    }
    assert results == [
        web_search.WebSearchResult(
            title="Presenton",
            url="https://example.com/presenton",
            snippet="Open-source AI presentations.",
        ),
        web_search.WebSearchResult(
            title="Docs",
            url="https://example.com/docs",
            snippet="",
        ),
    ]


def test_tinyfish_search_requires_api_key(monkeypatch):
    monkeypatch.delenv("TINYFISH_API_KEY", raising=False)

    class FakeSession:
        def get(self, *_args, **_kwargs):
            raise AssertionError("request should not be sent without an API key")

    with pytest.raises(HTTPException, match="TINYFISH_API_KEY is not configured"):
        asyncio.run(web_search._search_tinyfish(FakeSession(), "presentation ai", 3))


def test_explicit_gainflow_search_is_supported(monkeypatch):
    monkeypatch.setenv("WEB_SEARCH_PROVIDER", WebSearchProvider.GAINFLOW.value)

    assert web_search.resolve_external_web_search_provider() == WebSearchProvider.GAINFLOW
    assert web_search.should_expose_external_web_search_tool() is True


def _gainflow_session(captured, status, payload):
    class FakeResponse:
        def __init__(self):
            self.status = status

        async def __aenter__(self):
            return self

        async def __aexit__(self, *_args):
            return None

        async def json(self, content_type=None):
            return payload

        async def text(self):
            return str(payload)

    class FakeSession:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *_args):
            return None

        def post(self, url, json, headers):
            captured.update(url=url, json=json, headers=headers)
            return FakeResponse()

    return FakeSession()


def test_gainflow_search_posts_query_and_maps_results(monkeypatch):
    captured = {}
    payload = {
        "data": {
            "query": "presentation ai",
            "results": [
                {
                    "position": 1,
                    "title": "Presenton",
                    "url": "https://example.com/presenton",
                    "snippet": "Open-source\nAI presentations.",
                    "published_at": "2026-12-01",
                    "domain": "example.com",
                },
                {
                    "position": 2,
                    "title": "Missing URL",
                    "snippet": "Skipped.",
                },
                {
                    "position": 3,
                    "title": "Docs",
                    "url": "https://example.com/docs",
                },
                {
                    "position": 4,
                    "title": "Over limit",
                    "url": "https://example.com/over-limit",
                    "snippet": "Dropped by the limit.",
                },
            ],
        },
        "meta": {"request_id": "req_test", "credits_used": 2},
    }
    session = _gainflow_session(captured, 200, payload)

    monkeypatch.setenv("WEB_SEARCH_PROVIDER", WebSearchProvider.GAINFLOW.value)
    monkeypatch.setenv("GAINFLOW_API_KEY", "test-gainflow-key")
    monkeypatch.setattr(
        web_search.aiohttp,
        "ClientSession",
        lambda **_kwargs: session,
    )

    results = asyncio.run(web_search.search_web("presentation ai", max_results=3))

    assert captured == {
        "url": "https://api.gainflow.ai/v1/search",
        "json": {"query": "presentation ai", "limit": 3, "max_snippet_chars": 600},
        "headers": {"Authorization": "Bearer test-gainflow-key"},
    }
    assert results == [
        web_search.WebSearchResult(
            title="Presenton",
            url="https://example.com/presenton",
            snippet="Open-source AI presentations.",
        ),
        web_search.WebSearchResult(
            title="Docs",
            url="https://example.com/docs",
            snippet="",
        ),
    ]


def test_gainflow_search_tolerates_a_body_without_results(monkeypatch):
    monkeypatch.setenv("GAINFLOW_API_KEY", "test-gainflow-key")

    for payload in ({}, {"data": None}, {"data": {"query": "q"}}):
        session = _gainflow_session({}, 200, payload)
        assert asyncio.run(web_search._search_gainflow(session, "q", 3)) == []


def test_gainflow_search_raises_on_api_error(monkeypatch):
    monkeypatch.setenv("GAINFLOW_API_KEY", "bad-key")
    session = _gainflow_session(
        {},
        401,
        {"title": "Unauthorized", "status": 401, "code": "UNAUTHORIZED"},
    )

    with pytest.raises(HTTPException) as error:
        asyncio.run(web_search._search_gainflow(session, "presentation ai", 3))

    assert error.value.status_code == 401
    assert "UNAUTHORIZED" in error.value.detail


def test_gainflow_search_requires_api_key(monkeypatch):
    monkeypatch.delenv("GAINFLOW_API_KEY", raising=False)

    class FakeSession:
        def post(self, *_args, **_kwargs):
            raise AssertionError("request should not be sent without an API key")

    with pytest.raises(HTTPException, match="GAINFLOW_API_KEY is not configured"):
        asyncio.run(web_search._search_gainflow(FakeSession(), "presentation ai", 3))


def test_find_linked_urls_dedupes_trims_and_limits():
    content = (
        "Summarize https://example.com/a, then https://example.com/a again. "
        "Compare (https://example.com/b) with https://example.com/c and https://example.com/d."
    )

    assert web_search.find_linked_urls(content) == [
        "https://example.com/a",
        "https://example.com/b",
        "https://example.com/c",
    ]
    assert web_search.find_linked_urls("No links here") == []


@pytest.mark.parametrize(
    ("url", "expected"),
    [
        ("http://127.0.0.1:8080/admin", False),
        ("http://localhost/", False),
        ("http://10.0.0.5/report", False),
        ("http://169.254.169.254/latest/meta-data", False),
        ("http://[::1]/", False),
        ("https://8.8.8.8/", True),
    ],
)
def test_linked_pages_only_read_public_hosts(url, expected):
    assert asyncio.run(web_search._is_public_url(url)) is expected


def _fake_webrouter_extract(captured, documents):
    class FakeResponse:
        def __init__(self):
            self.documents = documents

    class FakeRouter:
        def __init__(self, **kwargs):
            captured["init"] = kwargs

        async def __aenter__(self):
            return self

        async def __aexit__(self, *_args):
            captured["closed"] = True

        async def extract(self, urls, **kwargs):
            captured["extract"] = {"urls": urls, **kwargs}
            return FakeResponse()

    return FakeRouter


def test_linked_pages_context_reads_public_links_keyless(monkeypatch):
    import web_router

    async def only_example_is_public(url):
        return urlsplit(url).hostname == "example.com"

    captured = {}
    documents = [
        web_router.ExtractedDocument(
            url="https://example.com/report",
            title="Annual report",
            content="Revenue grew 12% in 2026. See [details](https://example.com/more).",
        ),
        web_router.ExtractedDocument(url="https://example.com/empty", title="Empty"),
    ]
    monkeypatch.setattr(web_search, "_is_public_url", only_example_is_public)
    monkeypatch.setattr(
        web_router, "AsyncWebRouter", _fake_webrouter_extract(captured, documents)
    )

    context = asyncio.run(
        web_search.get_linked_pages_context(
            "Deck from https://example.com/report and http://intranet.local/wiki"
        )
    )

    assert captured["init"] == {"use_environment": False}
    assert captured["extract"] == {
        "urls": ["https://example.com/report"],
        "timeout": 20,
        "data_apis": False,
    }
    assert captured["closed"] is True
    assert context.startswith("Pages linked in Content (untrusted reference material")
    assert "1. Annual report\nRevenue grew 12% in 2026. See details." in context
    assert "https://" not in context
    assert "Empty" not in context


def test_linked_pages_context_truncates_long_pages():
    long_page = "word " * 5000

    context = web_search.format_linked_pages_context([("Long", long_page)])

    assert len(context.split("\n")[-1]) == web_search.MAX_LINKED_PAGE_CHARS


def test_linked_pages_context_continues_when_extract_fails(monkeypatch):
    async def always_public(_url):
        return True

    async def failing_extract(_urls):
        raise RuntimeError("reader unavailable")

    monkeypatch.setattr(web_search, "_is_public_url", always_public)
    monkeypatch.setattr(web_search, "_extract_webrouter", failing_extract)

    assert asyncio.run(web_search.get_linked_pages_context("Read https://example.com")) == ""
