import pytest

from constants.llm import DEFAULT_BEDROCK_MODEL, DEFAULT_CEREBRAS_MODEL, DEFAULT_VERTEX_MODEL
from utils.llm_provider import get_model

# Models the providers have already retired; requests naming them fail.
RETIRED_VERTEX_MODELS = {
    "gemini-2.5-flash",  # retired on Vertex AI 2026-10-20
}
RETIRED_BEDROCK_MODELS = {
    "us.anthropic.claude-3-5-haiku-20241022-v1:0",  # EOL on Bedrock 2026-06-19
    "anthropic.claude-3-5-haiku-20241022-v1:0",
}
RETIRED_CEREBRAS_MODELS = {
    "llama-3.3-70b",  # no longer served by the Cerebras API (2026-12)
}


def test_default_vertex_model_is_not_retired():
    assert DEFAULT_VERTEX_MODEL not in RETIRED_VERTEX_MODELS


def test_default_bedrock_model_is_not_retired():
    assert DEFAULT_BEDROCK_MODEL not in RETIRED_BEDROCK_MODELS


def test_default_cerebras_model_is_not_retired():
    assert DEFAULT_CEREBRAS_MODEL not in RETIRED_CEREBRAS_MODELS


@pytest.mark.parametrize(
    ("provider", "model_env", "default", "retired"),
    [
        ("vertex", "VERTEX_MODEL", DEFAULT_VERTEX_MODEL, RETIRED_VERTEX_MODELS),
        ("bedrock", "BEDROCK_MODEL", DEFAULT_BEDROCK_MODEL, RETIRED_BEDROCK_MODELS),
        ("cerebras", "CEREBRAS_MODEL", DEFAULT_CEREBRAS_MODEL, RETIRED_CEREBRAS_MODELS),
    ],
)
def test_get_model_without_model_env_uses_a_current_default(
    monkeypatch, provider, model_env, default, retired
):
    monkeypatch.setenv("LLM", provider)
    monkeypatch.delenv(model_env, raising=False)

    assert get_model() == default
    assert get_model() not in retired


@pytest.mark.parametrize(
    ("provider", "model_env", "override"),
    [
        ("vertex", "VERTEX_MODEL", "gemini-custom-model"),
        ("bedrock", "BEDROCK_MODEL", "eu.anthropic.claude-haiku-4-5-20251001-v1:0"),
    ],
)
def test_get_model_prefers_model_env(monkeypatch, provider, model_env, override):
    monkeypatch.setenv("LLM", provider)
    monkeypatch.setenv(model_env, override)

    assert get_model() == override
