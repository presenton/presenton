import json
import logging

import pytest

from models.user_config import UserConfig
from utils import user_config as user_config_module
from utils.user_config import get_user_config

LOGGER_NAME = user_config_module.LOGGER.name


@pytest.fixture(autouse=True)
def reset_load_error_cache(monkeypatch):
    monkeypatch.setattr(user_config_module, "_last_load_error", None)


def write_config_file(tmp_path, data: dict) -> str:
    config_path = tmp_path / "userConfig.json"
    config_path.write_text(json.dumps(data), encoding="utf-8")
    return str(config_path)


def warning_records(caplog) -> list[logging.LogRecord]:
    return [
        record
        for record in caplog.records
        if record.name == LOGGER_NAME and record.levelno == logging.WARNING
    ]


def test_model_coerces_numeric_string_field():
    config = UserConfig(WEB_SEARCH_MAX_RESULTS=8)

    assert config.WEB_SEARCH_MAX_RESULTS == "8"


def test_loader_coerces_numeric_value_from_config_file(monkeypatch, tmp_path):
    monkeypatch.setenv("APP_DATA_DIRECTORY", str(tmp_path))
    monkeypatch.setenv(
        "USER_CONFIG_PATH",
        write_config_file(tmp_path, {"LLM": "openai", "WEB_SEARCH_MAX_RESULTS": 8}),
    )

    config = get_user_config()

    assert config.WEB_SEARCH_MAX_RESULTS == "8"
    # The rest of the file keeps loading instead of being discarded.
    assert config.LLM == "openai"


def test_string_values_load_unchanged(monkeypatch, tmp_path, caplog):
    monkeypatch.setenv("APP_DATA_DIRECTORY", str(tmp_path))
    monkeypatch.setenv(
        "USER_CONFIG_PATH",
        write_config_file(
            tmp_path, {"LLM": "openai", "WEB_SEARCH_MAX_RESULTS": "6"}
        ),
    )

    with caplog.at_level(logging.WARNING, logger=LOGGER_NAME):
        config = get_user_config()

    assert config.LLM == "openai"
    assert config.WEB_SEARCH_MAX_RESULTS == "6"
    assert warning_records(caplog) == []


def test_invalid_config_logs_warning_and_uses_env(monkeypatch, tmp_path, caplog):
    monkeypatch.setenv("APP_DATA_DIRECTORY", str(tmp_path))
    monkeypatch.setenv(
        "USER_CONFIG_PATH",
        write_config_file(
            tmp_path,
            {"LLM": "openai", "WEB_GROUNDING": "not-a-boolean"},
        ),
    )
    # The loader must ignore the whole invalid file and fall back to env defaults.
    monkeypatch.delenv("LLM", raising=False)
    monkeypatch.setenv("WEB_SEARCH_MAX_RESULTS", "3")

    with caplog.at_level(logging.WARNING, logger=LOGGER_NAME):
        config = get_user_config()

    assert config.LLM is None
    assert config.WEB_GROUNDING is False
    assert config.WEB_SEARCH_MAX_RESULTS == "3"
    assert isinstance(config, UserConfig)

    warnings = warning_records(caplog)
    assert len(warnings) == 1
    assert "user config" in warnings[0].getMessage()
    assert warnings[0].exc_info is not None


def test_repeated_invalid_config_warns_only_once(monkeypatch, tmp_path, caplog):
    monkeypatch.setenv("APP_DATA_DIRECTORY", str(tmp_path))
    monkeypatch.setenv(
        "USER_CONFIG_PATH",
        write_config_file(tmp_path, {"WEB_GROUNDING": "not-a-boolean"}),
    )
    monkeypatch.delenv("LLM", raising=False)

    with caplog.at_level(logging.WARNING, logger=LOGGER_NAME):
        first = get_user_config()
        second = get_user_config()

    # Both requests still get a usable config, but only the first one warns:
    # the middleware reloads the file on every request.
    assert isinstance(first, UserConfig)
    assert isinstance(second, UserConfig)
    assert first.WEB_GROUNDING is False
    assert second.WEB_GROUNDING is False
    warnings = warning_records(caplog)
    assert len(warnings) == 1
    assert warnings[0].exc_info is not None


def test_success_clears_cache_and_new_failure_warns_again(
    monkeypatch, tmp_path, caplog
):
    monkeypatch.setenv("APP_DATA_DIRECTORY", str(tmp_path))
    monkeypatch.setenv(
        "USER_CONFIG_PATH",
        write_config_file(tmp_path, {"WEB_GROUNDING": "not-a-boolean"}),
    )

    with caplog.at_level(logging.WARNING, logger=LOGGER_NAME):
        get_user_config()
        get_user_config()
        assert len(warning_records(caplog)) == 1

        # Fixing the file loads successfully and clears the deduplication cache.
        monkeypatch.setenv(
            "USER_CONFIG_PATH",
            write_config_file(
                tmp_path, {"LLM": "openai", "WEB_SEARCH_MAX_RESULTS": 8}
            ),
        )
        fixed = get_user_config()
        assert fixed.LLM == "openai"
        assert fixed.WEB_SEARCH_MAX_RESULTS == "8"
        assert len(warning_records(caplog)) == 1

        # A later, distinct failure is not suppressed by the stale cache entry.
        monkeypatch.setenv(
            "USER_CONFIG_PATH",
            write_config_file(tmp_path, {"WEB_GROUNDING": "still-not-a-boolean"}),
        )
        get_user_config()
        get_user_config()
        warnings = warning_records(caplog)
        assert len(warnings) == 2
        assert all(record.exc_info is not None for record in warnings)
