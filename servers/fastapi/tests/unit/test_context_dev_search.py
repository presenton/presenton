import asyncio
from unittest.mock import AsyncMock, MagicMock, call

import pytest
from fastapi import HTTPException

from enums.web_search_provider import WebSearchProvider
from utils import web_search
from utils.get_env import use_environment_snapshot
from utils.user_config import get_user_config


@pytest.fixture
def post(monkeypatch):
    monkeypatch.setenv("WEB_SEARCH_PROVIDER", "contextdev")
    monkeypatch.delenv("CONTEXT_DEV_API_KEY", raising=False)
    session = MagicMock()
    session.__aenter__.return_value = session
    monkeypatch.setattr(web_search.aiohttp, "ClientSession", lambda **kw: session)
    return session.post


def response(payload, status=200):
    context = MagicMock()
    context.__aenter__.return_value.status = status
    context.__aenter__.return_value.json = AsyncMock(return_value=payload)
    return context


def test_context_dev_keyless_search_skips_malformed_results_and_maps_snippets(post):
    assert web_search.get_web_search_route() == ("external", WebSearchProvider.CONTEXT_DEV)
    post.return_value = response({"results": [
        None,
        {"title": "", "url": "https://example.com"},
        {"title": "Invalid", "url": "javascript:void(0)"},
        {"title": "Private", "url": "https://user:pass@example.com"},
        {"title": "One &amp; two", "url": "https://example.com/a", "description": "A  report"},
        {"title": "More", "url": "https://example.com/b", "highlights": ["a", None, "b"]},
        {"title": "Third", "url": "https://example.com/c"},
    ]})

    results = asyncio.run(web_search.search_web(
        "Public report https://example.com/?token=secret", max_results=2, objective="unused"
    ))

    post.assert_called_once_with(
        "https://api.context.dev/v1/search", json={"query": "Public report", "limit": 2},
        headers={}, allow_redirects=False,
    )
    assert results == [
        web_search.WebSearchResult("One & two", "https://example.com/a", "A report"),
        web_search.WebSearchResult("More", "https://example.com/b", "a b"),
    ]


def test_context_dev_avoids_search_for_link_only_queries(post):
    assert asyncio.run(web_search.search_web("https://example.com/(page)?token=secret")) == []
    post.assert_not_called()


def test_explicitly_clearing_context_dev_key_restores_anonymous_mode(monkeypatch, tmp_path):
    path = tmp_path / "userConfig.json"
    path.write_text('{"CONTEXT_DEV_API_KEY": ""}')
    monkeypatch.setenv("USER_CONFIG_PATH", str(path))
    monkeypatch.setenv("CONTEXT_DEV_API_KEY", "old-key")
    assert get_user_config().CONTEXT_DEV_API_KEY == ""


def test_context_dev_respects_snapshot_and_limits(post, monkeypatch):
    monkeypatch.setenv("CONTEXT_DEV_API_KEY", "other-key")
    post.return_value = response({"results": None})
    with use_environment_snapshot({"WEB_SEARCH_PROVIDER": "contextdev", "CONTEXT_DEV_API_KEY": " test-key "}):
        assert asyncio.run(web_search.search_web("q" * 600, 20)) == []
    assert post.call_args.kwargs["json"] == {"query": "q" * 500, "limit": 10}
    assert post.call_args.kwargs["headers"] == {"Authorization": "Bearer test-key"}


@pytest.mark.parametrize("status", [302, 401, 429, 503])
def test_context_dev_rejects_redirects_and_errors_without_exposing_body(post, status, caplog):
    post.return_value = response({"detail": "sensitive error"}, status)
    with pytest.raises(HTTPException) as error:
        asyncio.run(web_search.search_web("test"))
    assert error.value.status_code == (502 if status == 302 else status)
    assert "sensitive error" not in str(error.value) + caplog.text
    assert post.call_count == 1


def test_context_dev_reads_markdown_and_keeps_successful_pages(post, monkeypatch):
    monkeypatch.setattr(web_search, "_is_public_url", AsyncMock(return_value=True))
    monkeypatch.setenv("CONTEXT_DEV_API_KEY", "test-key")
    post.side_effect = [
        response({"metadata": {"title": "Report"}, "markdown": {"data": "Fact [1]"}}),
        response({"markdown": {"success": False, "data": "Bad"}}),
        response({}, 503),
    ]
    urls = [f"https://example.com/{i}" for i in range(4)]
    context = asyncio.run(web_search.get_linked_pages_context(
        " ".join(urls), WebSearchProvider.CONTEXT_DEV
    ))
    assert context == web_search.format_linked_pages_context([("Report", "Fact")])
    assert post.call_args_list == [
        call(
            "https://api.context.dev/v1/web/scrape",
            json={"url": url, "formats": {"markdown": True}},
            headers={"Authorization": "Bearer test-key"}, allow_redirects=False,
        )
        for url in urls[:3]
    ]


def test_context_dev_skips_sensitive_links_and_private_hosts(post, monkeypatch):
    monkeypatch.setattr(web_search, "_is_public_url", AsyncMock(side_effect=[True, True, False]))
    content = "https://user:key@example.com/ https://example.com/?token=x http://localhost"
    assert asyncio.run(web_search.get_linked_pages_context(content, WebSearchProvider.CONTEXT_DEV)) == ""
    post.assert_not_called()
