from enum import Enum


class LLMProvider(Enum):
    OLLAMA = "ollama"
    DEEPSEEK = "deepseek"
    OPENAI = "openai"
    GOOGLE = "google"
    VERTEX = "vertex"
    AZURE = "azure"
    BEDROCK = "bedrock"
    OPENROUTER = "openrouter"
    FIREWORKS = "fireworks"
    TOGETHER = "together"
    CEREBRAS = "cerebras"
    OPENDESIGN_GO = "opendesign_go"
    ANTHROPIC = "anthropic"
    LITELLM = "litellm"
    LMSTUDIO = "lmstudio"
    CUSTOM = "custom"
    CODEX = "codex"
