import asyncio

import pytest
from fastapi import HTTPException
from llmai.shared import OpenAIApiType, OpenAIClientConfig

from constants.llm import DEFAULT_OPENDESIGN_GO_MODEL, OPENDESIGN_GO_URL
from enums.llm_provider import LLMProvider
from utils.llm_config import get_llm_config
from utils.llm_provider import get_llm_provider, get_model, is_opendesign_go_selected
from utils.model_availability import check_llm_and_image_provider_api_or_model_availability


def test_opendesign_go_provider_defaults(monkeypatch):
    monkeypatch.setenv("LLM", "opendesign_go")
    monkeypatch.setenv("OPENDESIGN_GO_API_KEY", "test-key")
    monkeypatch.delenv("OPENDESIGN_GO_BASE_URL", raising=False)
    monkeypatch.delenv("OPENDESIGN_GO_MODEL", raising=False)

    assert get_llm_provider() == LLMProvider.OPENDESIGN_GO
    assert is_opendesign_go_selected() is True
    assert get_model() == DEFAULT_OPENDESIGN_GO_MODEL

    config = get_llm_config()
    assert isinstance(config, OpenAIClientConfig)
    assert config.api_key == "test-key"
    assert config.base_url == OPENDESIGN_GO_URL
    assert config.api_type == OpenAIApiType.COMPLETIONS


def test_opendesign_go_provider_custom_base_url_and_model(monkeypatch):
    monkeypatch.setenv("LLM", "opendesign_go")
    monkeypatch.setenv("OPENDESIGN_GO_API_KEY", "test-key")
    monkeypatch.setenv("OPENDESIGN_GO_BASE_URL", "https://proxy.example.com")
    monkeypatch.setenv("OPENDESIGN_GO_MODEL", "custom-model")

    assert get_model() == "custom-model"
    config = get_llm_config()
    assert isinstance(config, OpenAIClientConfig)
    assert config.base_url == "https://proxy.example.com/v1"


def test_opendesign_go_provider_requires_api_key(monkeypatch):
    monkeypatch.setenv("LLM", "opendesign_go")
    monkeypatch.delenv("OPENDESIGN_GO_API_KEY", raising=False)

    with pytest.raises(HTTPException) as exc_info:
        get_llm_config()
    assert exc_info.value.status_code == 400
    assert "OpenDesign Go API Key" in exc_info.value.detail


def test_opendesign_go_model_availability_validation(monkeypatch):
    monkeypatch.setenv("LLM", "opendesign_go")
    monkeypatch.setenv("DISABLE_IMAGE_GENERATION", "true")
    monkeypatch.setenv("OPENDESIGN_GO_API_KEY", "test-key")
    monkeypatch.delenv("OPENDESIGN_GO_MODEL", raising=False)

    with pytest.raises(Exception, match="OPENDESIGN_GO_MODEL must be provided"):
        asyncio.run(check_llm_and_image_provider_api_or_model_availability())

    monkeypatch.setenv("OPENDESIGN_GO_MODEL", DEFAULT_OPENDESIGN_GO_MODEL)
    asyncio.run(check_llm_and_image_provider_api_or_model_availability())
