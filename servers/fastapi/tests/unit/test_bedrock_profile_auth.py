import asyncio

import pytest
from fastapi import HTTPException

from utils.llm_config import get_llm_config
from utils.model_availability import check_llm_and_image_provider_api_or_model_availability

BEDROCK_ENV = (
    "BEDROCK_API_KEY",
    "BEDROCK_AWS_ACCESS_KEY_ID",
    "BEDROCK_AWS_SECRET_ACCESS_KEY",
    "BEDROCK_AWS_SESSION_TOKEN",
    "BEDROCK_PROFILE_NAME",
)


@pytest.fixture
def bedrock_env(monkeypatch):
    for name in BEDROCK_ENV:
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("LLM", "bedrock")
    monkeypatch.setenv("BEDROCK_MODEL", "test-model")
    monkeypatch.setenv("BEDROCK_REGION", "us-east-1")
    monkeypatch.setenv("DISABLE_IMAGE_GENERATION", "true")
    return monkeypatch


def test_llm_config_accepts_profile_name_alone(bedrock_env):
    bedrock_env.setenv("BEDROCK_PROFILE_NAME", "work")
    assert get_llm_config().profile_name == "work"


def test_llm_config_still_rejects_missing_auth(bedrock_env):
    with pytest.raises(HTTPException):
        get_llm_config()


def test_llm_config_still_rejects_half_access_key(bedrock_env):
    bedrock_env.setenv("BEDROCK_AWS_ACCESS_KEY_ID", "AKIA")
    with pytest.raises(HTTPException):
        get_llm_config()


def test_availability_accepts_profile_name_alone(bedrock_env):
    bedrock_env.setenv("BEDROCK_PROFILE_NAME", "work")
    asyncio.run(check_llm_and_image_provider_api_or_model_availability())


def test_availability_still_rejects_missing_auth(bedrock_env):
    with pytest.raises(Exception, match="BEDROCK"):
        asyncio.run(check_llm_and_image_provider_api_or_model_availability())
