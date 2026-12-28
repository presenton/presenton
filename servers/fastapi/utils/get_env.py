import os
from contextlib import contextmanager
from contextvars import ContextVar
from typing import Mapping


_environment_snapshot: ContextVar[Mapping[str, str] | None] = ContextVar("llm_environment_snapshot", default=None)


@contextmanager
def use_environment_snapshot(values: Mapping[str, str]):
    """Resolve all existing provider getters against one captured configuration."""
    token = _environment_snapshot.set(values)
    try:
        yield
    finally:
        _environment_snapshot.reset(token)


def _getenv(name: str, default=None):
    snapshot = _environment_snapshot.get()
    return snapshot.get(name, default) if snapshot is not None else os.getenv(name, default)
from typing import Literal

from utils.image_config import LEGACY_GPT_IMAGE_PROVIDERS


PresentationGenerationMode = Literal["both", "standard", "smart"]

DEFAULT_PRESENTON_OAUTH_ISSUER = "https://api.presenton.ai"
DEFAULT_PRESENTON_OAUTH_CLIENT_ID = "ptc_presenton_open_source"


def _is_truthy(value: str | None) -> bool:
    if value is None:
        return False
    return value.strip().lower() in {"1", "true", "yes", "on"}


def get_presenton_public_url() -> str | None:
    value = (_getenv("PRESENTON_PUBLIC_URL") or "").strip().rstrip("/")
    if value.startswith(("http://", "https://")):
        return value
    return None


def get_cors_allowed_origins() -> list[str]:
    """Browser origins allowed to call FastAPI across origins.

    Docker and local development are same-origin and need none. Electron sets
    NEXT_PUBLIC_URL to its runtime Next.js origin. CORS_ALLOWED_ORIGINS adds a
    comma-separated list of exact origins. Credentials are allowed for these
    origins, so ``*`` and ``null`` are ignored rather than trusting every site.
    """
    values = [
        _getenv("NEXT_PUBLIC_URL") or "",
        *(_getenv("CORS_ALLOWED_ORIGINS") or "").split(","),
    ]
    origins = (value.strip().rstrip("/") for value in values)
    return list(
        dict.fromkeys(
            origin for origin in origins if origin.startswith(("http://", "https://"))
        )
    )


def get_presentation_generation_mode() -> PresentationGenerationMode:
    """Return the enabled generation mode, matching the web UI's fallback."""
    value = (_getenv("PRESENTATION_GENERATION_MODE") or "").strip().lower()
    if value in {"standard", "smart", "both"}:
        return value
    return "both"


def is_community_enabled() -> bool:
    """Return whether cloud-backed community features are available."""
    value = (_getenv("PRESENTON_COMMUNITY_ENABLED") or "").strip().lower()
    if not value:
        return True
    return value not in {"0", "false", "no", "off"}


def get_database_url_env():
    return _getenv("DATABASE_URL")


def get_app_data_directory_env():
    return _getenv("APP_DATA_DIRECTORY")


def get_fastapi_internal_url_env():
    """Loopback FastAPI origin used by in-container clients (start.js sets it)."""
    return _getenv("FAST_API_INTERNAL_URL")


def get_fastapi_public_base_url() -> str | None:
    """
    Public origin where FastAPI serves /app_data and /static (no trailing slash).

    Uses NEXT_PUBLIC_FAST_API (same value Electron and the export runtime inject for the UI).
    When unset, callers keep path-only URLs for same-origin / reverse-proxy setups (e.g. Docker).
    """
    v = (_getenv("NEXT_PUBLIC_FAST_API") or "").strip().rstrip("/")
    return v or None


def get_temp_directory_env():
    return _getenv("TEMP_DIRECTORY")


def get_user_config_path_env():
    return _getenv("USER_CONFIG_PATH")


def get_disable_auth_env():
    return _getenv("DISABLE_AUTH")


def get_presenton_oauth_issuer() -> str:
    return DEFAULT_PRESENTON_OAUTH_ISSUER


def get_presenton_oauth_client_id() -> str:
    return DEFAULT_PRESENTON_OAUTH_CLIENT_ID


def is_disable_auth_enabled():
    return _is_truthy(get_disable_auth_env())


def is_private_webhooks_allowed():
    """Let every user's webhooks reach the server's own network."""
    return _is_truthy(_getenv("ALLOW_PRIVATE_WEBHOOKS"))


def is_presenton_electron_desktop():
    """True when running inside the Presenton Electron desktop app."""
    return _is_truthy(_getenv("PRESENTON_ELECTRON"))


def get_llm_provider_env():
    return _getenv("LLM")


def get_anthropic_api_key_env():
    return _getenv("ANTHROPIC_API_KEY")


def get_anthropic_model_env():
    return _getenv("ANTHROPIC_MODEL")


def get_ollama_url_env():
    return _getenv("OLLAMA_URL")


def get_custom_llm_url_env():
    return _getenv("CUSTOM_LLM_URL")


def get_deepseek_base_url_env():
    return _getenv("DEEPSEEK_BASE_URL")


def get_deepseek_api_key_env():
    return _getenv("DEEPSEEK_API_KEY")


def get_deepseek_model_env():
    return _getenv("DEEPSEEK_MODEL")


def get_openai_api_key_env():
    return _getenv("OPENAI_API_KEY")


def get_openai_model_env():
    return _getenv("OPENAI_MODEL")


def get_google_api_key_env():
    return _getenv("GOOGLE_API_KEY")


def get_google_model_env():
    return _getenv("GOOGLE_MODEL")


def get_vertex_api_key_env():
    return _getenv("VERTEX_API_KEY")


def get_vertex_model_env():
    return _getenv("VERTEX_MODEL")


def get_vertex_project_env():
    return _getenv("VERTEX_PROJECT")


def get_vertex_location_env():
    return _getenv("VERTEX_LOCATION")


def get_vertex_base_url_env():
    return _getenv("VERTEX_BASE_URL")


def get_azure_openai_api_key_env():
    return _getenv("AZURE_OPENAI_API_KEY")


def get_azure_openai_model_env():
    return _getenv("AZURE_OPENAI_MODEL")


def get_azure_openai_endpoint_env():
    return _getenv("AZURE_OPENAI_ENDPOINT")


def get_azure_openai_base_url_env():
    return _getenv("AZURE_OPENAI_BASE_URL")


def get_azure_openai_api_version_env():
    return _getenv("AZURE_OPENAI_API_VERSION")


def get_azure_openai_deployment_env():
    return _getenv("AZURE_OPENAI_DEPLOYMENT")


def get_bedrock_region_env():
    return _getenv("BEDROCK_REGION")


def get_bedrock_api_key_env():
    return _getenv("BEDROCK_API_KEY")


def get_bedrock_aws_access_key_id_env():
    return _getenv("BEDROCK_AWS_ACCESS_KEY_ID")


def get_bedrock_aws_secret_access_key_env():
    return _getenv("BEDROCK_AWS_SECRET_ACCESS_KEY")


def get_bedrock_aws_session_token_env():
    return _getenv("BEDROCK_AWS_SESSION_TOKEN")


def get_bedrock_profile_name_env():
    return _getenv("BEDROCK_PROFILE_NAME")


def get_bedrock_model_env():
    return _getenv("BEDROCK_MODEL")


def get_openrouter_api_key_env():
    return _getenv("OPENROUTER_API_KEY")


def get_openrouter_model_env():
    return _getenv("OPENROUTER_MODEL")


def get_openrouter_base_url_env():
    return _getenv("OPENROUTER_BASE_URL")


def get_openrouter_provider_order_env():
    return _getenv("OPENROUTER_PROVIDER_ORDER")


def get_openrouter_allow_fallbacks_env():
    return _getenv("OPENROUTER_ALLOW_FALLBACKS")


def get_openrouter_require_parameters_env():
    return _getenv("OPENROUTER_REQUIRE_PARAMETERS")


def get_openrouter_data_collection_env():
    return _getenv("OPENROUTER_DATA_COLLECTION")


def get_openrouter_zdr_env():
    return _getenv("OPENROUTER_ZDR")


def get_fireworks_api_key_env():
    return _getenv("FIREWORKS_API_KEY")


def get_fireworks_model_env():
    return _getenv("FIREWORKS_MODEL")


def get_fireworks_base_url_env():
    return _getenv("FIREWORKS_BASE_URL")


def get_together_api_key_env():
    return _getenv("TOGETHER_API_KEY")


def get_together_model_env():
    return _getenv("TOGETHER_MODEL")


def get_together_base_url_env():
    return _getenv("TOGETHER_BASE_URL")


def get_cerebras_api_key_env():
    return _getenv("CEREBRAS_API_KEY")


def get_cerebras_model_env():
    return _getenv("CEREBRAS_MODEL")


def get_cerebras_base_url_env():
    return _getenv("CEREBRAS_BASE_URL")


def get_litellm_base_url_env():
    return _getenv("LITELLM_BASE_URL")


def get_litellm_api_key_env():
    return _getenv("LITELLM_API_KEY")


def get_litellm_model_env():
    return _getenv("LITELLM_MODEL")


def get_lmstudio_base_url_env():
    return _getenv("LMSTUDIO_BASE_URL")


def get_lmstudio_api_key_env():
    return _getenv("LMSTUDIO_API_KEY")


def get_lmstudio_model_env():
    return _getenv("LMSTUDIO_MODEL")


def get_custom_llm_api_key_env():
    return _getenv("CUSTOM_LLM_API_KEY")


def get_ollama_model_env():
    return _getenv("OLLAMA_MODEL")


def get_custom_model_env():
    return _getenv("CUSTOM_MODEL")


def get_pexels_api_key_env():
    return _getenv("PEXELS_API_KEY")


def get_disable_image_generation_env():
    return _getenv("DISABLE_IMAGE_GENERATION")


def is_parallel_image_generation_enabled() -> bool:
    """Whether image provider requests may run concurrently.

    Parallel generation is the existing behavior, so it remains enabled unless
    ENABLE_PARALLEL_IMAGE_GENERATION is explicitly set to a falsey value.
    """
    return _is_truthy(_getenv("ENABLE_PARALLEL_IMAGE_GENERATION", "true"))


def get_image_provider_env():
    return _getenv("IMAGE_PROVIDER")


def get_pixabay_api_key_env():
    return _getenv("PIXABAY_API_KEY")


def get_disable_thinking_env():
    return _getenv("DISABLE_THINKING")


def get_extended_reasoning_env():
    return _getenv("EXTENDED_REASONING")


def get_llm_generation_profile_env():
    return _getenv("LLM_GENERATION_PROFILE")


def get_llm_max_output_tokens_env():
    return _getenv("LLM_MAX_OUTPUT_TOKENS")


def get_llm_reasoning_mode_env():
    return _getenv("LLM_REASONING_MODE")


def get_llm_reasoning_effort_env():
    return _getenv("LLM_REASONING_EFFORT")


def get_llm_reasoning_budget_tokens_env():
    return _getenv("LLM_REASONING_BUDGET_TOKENS")


def get_web_grounding_env():
    return _getenv("WEB_GROUNDING")


def get_web_search_provider_env():
    return _getenv("WEB_SEARCH_PROVIDER")


def get_web_search_max_results_env():
    return _getenv("WEB_SEARCH_MAX_RESULTS")


def get_searxng_base_url_env():
    return _getenv("SEARXNG_BASE_URL")


def get_tavily_api_key_env():
    return _getenv("TAVILY_API_KEY")


def get_exa_api_key_env():
    return _getenv("EXA_API_KEY")


def get_brave_search_api_key_env():
    return _getenv("BRAVE_SEARCH_API_KEY")


def get_keenable_api_key_env():
    return os.getenv("KEENABLE_API_KEY")


def get_keenable_send_context_env():
    return _getenv("KEENABLE_SEND_CONTEXT")


def get_serper_api_key_env():
    return _getenv("SERPER_API_KEY")


def get_firecrawl_api_key_env():
    return _getenv("FIRECRAWL_API_KEY")


def get_tinyfish_api_key_env():
    return _getenv("TINYFISH_API_KEY")


def get_comfyui_url_env():
    return _getenv("COMFYUI_URL")


def get_comfyui_workflow_env():
    return _getenv("COMFYUI_WORKFLOW")


# GPT Image 2 Quality
def get_gpt_image_2_quality_env():
    quality = _getenv("GPT_IMAGE_2_QUALITY")
    if quality:
        return quality
    if _getenv("IMAGE_PROVIDER") == "dall-e-3":
        return "high" if _getenv("DALL_E_3_QUALITY") == "hd" else "medium"
    return None


# Shared GPT Image 2.5 Flare / Sunburst quality
def get_gpt_image_2_5_quality_env():
    quality = _getenv("GPT_IMAGE_2_5_QUALITY")
    if quality:
        return quality
    if _getenv("IMAGE_PROVIDER") in LEGACY_GPT_IMAGE_PROVIDERS:
        return _getenv("GPT_IMAGE_1_5_QUALITY") or "medium"
    return None


# Codex OAuth
def get_codex_access_token_env():
    return _getenv("CODEX_ACCESS_TOKEN")


def get_codex_refresh_token_env():
    return _getenv("CODEX_REFRESH_TOKEN")


def get_codex_token_expires_env():
    return _getenv("CODEX_TOKEN_EXPIRES")


def get_codex_account_id_env():
    return _getenv("CODEX_ACCOUNT_ID")


def get_codex_username_env():
    return _getenv("CODEX_USERNAME")


def get_codex_email_env():
    return _getenv("CODEX_EMAIL")


def get_codex_is_pro_env():
    return _getenv("CODEX_IS_PRO")


def get_codex_model_env():
    return _getenv("CODEX_MODEL")


def get_migrate_database_on_startup_env():
    return _getenv("MIGRATE_DATABASE_ON_STARTUP", "true")


def get_sentry_dsn_env():
    return _getenv("SENTRY_DSN")


def get_sentry_traces_sample_rate_env():
    return _getenv("SENTRY_TRACES_SAMPLE_RATE")


def get_sentry_send_default_pii_env():
    return _getenv("SENTRY_SEND_DEFAULT_PII")


# Open WebUI Image Provider
def get_open_webui_image_url_env():
    return _getenv("OPEN_WEBUI_IMAGE_URL")


def get_open_webui_image_api_key_env():
    return _getenv("OPEN_WEBUI_IMAGE_API_KEY")


# OpenAI Compatible Image Provider
def get_openai_compat_image_base_url_env():
    return _getenv("OPENAI_COMPAT_IMAGE_BASE_URL")


def get_openai_compat_image_api_key_env():
    return _getenv("OPENAI_COMPAT_IMAGE_API_KEY")


def get_openai_compat_image_model_env():
    return _getenv("OPENAI_COMPAT_IMAGE_MODEL")


def get_openai_compat_image_size_env():
    return _getenv("OPENAI_COMPAT_IMAGE_SIZE")
