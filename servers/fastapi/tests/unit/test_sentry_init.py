"""Sentry stays opt-in in production and never reaches the network under pytest."""

import asyncio
import json

import aiohttp
import pytest
import sentry_sdk
from sentry_sdk.integrations.aiohttp import AioHttpIntegration
from sentry_sdk.transport import Transport

import api.main as api_main

# Unroutable local address: even if the guard failed, nothing leaves the host.
FAKE_DSN = "http://publickey@127.0.0.1:9/1"


@pytest.fixture
def init_calls(monkeypatch):
    calls: list[dict] = []
    monkeypatch.setattr(sentry_sdk, "init", lambda **kwargs: calls.append(kwargs))
    return calls


@pytest.fixture(autouse=True)
def clear_sentry_env(monkeypatch):
    for name in ("SENTRY_DSN", "SENTRY_TRACES_SAMPLE_RATE", "SENTRY_SEND_DEFAULT_PII"):
        monkeypatch.delenv(name, raising=False)


def test_no_dsn_does_not_init(init_calls):
    api_main._maybe_init_sentry()

    assert init_calls == []


def test_empty_dsn_does_not_init(monkeypatch, init_calls):
    monkeypatch.setenv("SENTRY_DSN", "")

    api_main._maybe_init_sentry()

    assert init_calls == []


def test_configured_dsn_inits_with_defaults(monkeypatch, init_calls):
    monkeypatch.setenv("SENTRY_DSN", FAKE_DSN)

    api_main._maybe_init_sentry()

    assert init_calls == [
        {
            "dsn": FAKE_DSN,
            "send_default_pii": True,
            "traces_sample_rate": 1.0,
            "before_send_transaction": api_main._scrub_serpapi_query,
            "before_breadcrumb": api_main._scrub_serpapi_query,
        }
    ]


def test_configured_dsn_honours_overrides(monkeypatch, init_calls):
    monkeypatch.setenv("SENTRY_DSN", FAKE_DSN)
    monkeypatch.setenv("SENTRY_TRACES_SAMPLE_RATE", "0.25")
    monkeypatch.setenv("SENTRY_SEND_DEFAULT_PII", "false")

    api_main._maybe_init_sentry()

    assert init_calls == [
        {
            "dsn": FAKE_DSN,
            "send_default_pii": False,
            "traces_sample_rate": 0.25,
            "before_send_transaction": api_main._scrub_serpapi_query,
            "before_breadcrumb": api_main._scrub_serpapi_query,
        }
    ]


def test_invalid_sample_rate_falls_back(monkeypatch, init_calls):
    monkeypatch.setenv("SENTRY_DSN", FAKE_DSN)
    monkeypatch.setenv("SENTRY_TRACES_SAMPLE_RATE", "not-a-number")

    api_main._maybe_init_sentry()

    assert init_calls[0]["traces_sample_rate"] == 1.0


def test_configured_dsn_does_not_start_a_client_under_pytest(monkeypatch):
    """The conftest guard keeps the real init from running during tests."""
    monkeypatch.setenv("SENTRY_DSN", FAKE_DSN)

    api_main._maybe_init_sentry()

    assert not sentry_sdk.get_client().is_active()


def test_aiohttp_telemetry_does_not_expose_serpapi_key(monkeypatch, init_calls):
    class LoopbackResolver(aiohttp.ThreadedResolver):
        async def resolve(self, host, *args, **kwargs):
            assert host in {"serpapi.com", "example.test"}
            return await super().resolve("127.0.0.1", *args, **kwargs)

    class RecordingTransport(Transport):
        def capture_envelope(self, envelope):
            envelopes.append(envelope)

    async def respond(reader, writer):
        await reader.readuntil(b"\r\n\r\n")
        writer.write(b"HTTP/1.1 200 OK\r\nContent-Length: 0\r\nConnection: close\r\n\r\n")
        await writer.drain()
        writer.close()
        await writer.wait_closed()

    def capture_search_error():
        try:
            raise RuntimeError("error after the search")
        except RuntimeError as error:
            sentry_sdk.capture_exception(error)

    async def search():
        server = await asyncio.start_server(respond, "127.0.0.1", 0)
        async with server:
            port = server.sockets[0].getsockname()[1]
            connector = aiohttp.TCPConnector(resolver=LoopbackResolver())
            with sentry_sdk.start_transaction(name="web search"):
                async with aiohttp.ClientSession(connector=connector) as session:
                    async with session.get(
                        f"http://serpapi.com:{port}/search.json", params={"api_key": test_key}
                    ) as response:
                        await response.read()
                    async with session.get(
                        f"http://example.test:{port}/search", params={"q": "control"}
                    ) as response:
                        await response.read()
                capture_search_error()

    test_key = "sentinel-serpapi-credential"
    envelopes = []
    monkeypatch.setenv("SENTRY_DSN", FAKE_DSN)
    api_main._maybe_init_sentry()
    [options] = init_calls
    transport = RecordingTransport()
    with sentry_sdk.Client(
        **options,
        transport=transport,
        integrations=[AioHttpIntegration()],
        default_integrations=False,
        auto_enabling_integrations=False,
    ) as client, sentry_sdk.isolation_scope() as scope:
        scope.set_client(client)
        asyncio.run(search())

    [transaction] = [e.get_transaction_event() for e in envelopes if e.get_transaction_event()]
    [event] = [e.get_event() for e in envelopes if e.get_event()]
    assert test_key not in json.dumps(transaction)
    assert test_key not in json.dumps(event)
    [serpapi_span] = [span for span in transaction["spans"] if "serpapi.com" in span["data"]["url"]]
    assert "http.query" not in serpapi_span["data"]
    [other_span] = [span for span in transaction["spans"] if "example.test" in span["data"]["url"]]
    assert other_span["data"]["http.query"] == "q=control"
    assert any(
        "serpapi.com" in crumb["data"].get("url", "")
        for crumb in event["breadcrumbs"]["values"]
    )
