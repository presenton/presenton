"""Sentry stays opt-in in production and never reaches the network under pytest."""

import pytest
import sentry_sdk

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
        {"dsn": FAKE_DSN, "send_default_pii": True, "traces_sample_rate": 1.0}
    ]


def test_configured_dsn_honours_overrides(monkeypatch, init_calls):
    monkeypatch.setenv("SENTRY_DSN", FAKE_DSN)
    monkeypatch.setenv("SENTRY_TRACES_SAMPLE_RATE", "0.25")
    monkeypatch.setenv("SENTRY_SEND_DEFAULT_PII", "false")

    api_main._maybe_init_sentry()

    assert init_calls == [
        {"dsn": FAKE_DSN, "send_default_pii": False, "traces_sample_rate": 0.25}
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
