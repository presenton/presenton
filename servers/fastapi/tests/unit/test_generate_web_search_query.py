import asyncio

from llmai.shared import ResponseStreamCompletionChunk

from utils.llm_calls.generate_web_search_query import (
    generate_web_search_query,
    generate_web_search_query_with_objective,
)


class FakeClient:
    def __init__(self, content):
        self.content = content
        self.calls = []

    def generate(self, **kwargs):
        self.calls.append(kwargs)
        return iter([ResponseStreamCompletionChunk(content=self.content)])


def test_generate_web_search_query_returns_normalized_query(monkeypatch):
    monkeypatch.setenv("LLM", "ollama")
    client = FakeClient({"query": "  latest   Nepal economy statistics 2026  "})

    query = asyncio.run(
        generate_web_search_query(
            client,
            "fake-model",
            "Create a presentation about Nepal's economy",
            "Use current statistics",
        )
    )

    assert query == "latest Nepal economy statistics 2026"
    assert client.calls[0]["response_format"].name == "web_search_query"
    assert "TODAY'S DATE:" in str(client.calls[0]["messages"][1].content)


def test_generate_web_search_query_returns_none_for_invalid_empty_result(monkeypatch):
    monkeypatch.setenv("LLM", "ollama")
    client = FakeClient({"query": None})

    query = asyncio.run(
        generate_web_search_query(
            client,
            "fake-model",
            "A complete supplied factual report",
        )
    )

    assert query is None


def test_generate_web_search_query_keeps_query_only_schema_and_prompt(monkeypatch):
    monkeypatch.setenv("LLM", "ollama")
    client = FakeClient({"query": "nepal economy", "objective": "ignored"})

    query = asyncio.run(generate_web_search_query(client, "fake-model", "Nepal"))

    assert query == "nepal economy"
    call = client.calls[0]
    assert "objective" not in str(call["messages"][0].content).lower()
    assert "objective" not in call["response_format"].json_schema["properties"]


def test_generate_web_search_query_with_objective_returns_both(monkeypatch):
    monkeypatch.setenv("LLM", "ollama")
    client = FakeClient(
        {"query": "nepal economy 2026", "objective": "  Recent   GDP figures.  "}
    )

    query, objective = asyncio.run(
        generate_web_search_query_with_objective(client, "fake-model", "Nepal")
    )

    assert (query, objective) == ("nepal economy 2026", "Recent GDP figures.")
    call = client.calls[0]
    assert "public, task-relevant" in str(call["messages"][0].content)
    assert call["response_format"].json_schema["properties"]["objective"]["maxLength"] == 1000
    assert call["response_format"].json_schema["required"] == ["query"]


def test_generate_web_search_query_with_objective_objective_is_optional(monkeypatch):
    monkeypatch.setenv("LLM", "ollama")
    client = FakeClient({"query": "nepal economy", "objective": 5})

    assert asyncio.run(
        generate_web_search_query_with_objective(client, "fake-model", "Nepal")
    ) == ("nepal economy", None)
