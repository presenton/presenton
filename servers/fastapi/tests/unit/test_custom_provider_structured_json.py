import asyncio

from llmai.shared import (
    JSONSchemaResponse,
    ResponseStreamContentChunk,
    SystemMessage,
    UserMessage,
)

from services.configured_llm import ResolvedLLM
from utils.llm_calls import generate_presentation_structure as structure_module
from utils.llm_utils import generate_structured_with_schema_retries
from models.presentation_layout import PresentationLayoutModel, SlideLayoutModel
from models.presentation_outline_model import PresentationOutlineModel, SlideOutlineModel


SCHEMA = {
    "type": "object",
    "properties": {"result": {"type": "string"}},
    "required": ["result"],
    "additionalProperties": False,
}


class CustomProviderClient:
    def __init__(self, response: str):
        self.calls = []
        self.response = response
        self._presenton_environment = {"LLM": "custom"}

    def generate(self, **kwargs):
        self.calls.append(kwargs)

        def events():
            yield ResponseStreamContentChunk(chunk=self.response)

        return events()


class OtherProviderClient:
    def __init__(self):
        self.calls = []
        self._presenton_environment = {"LLM": "openai"}

    def generate(self, **kwargs):
        self.calls.append(kwargs)

        def events():
            yield ResponseStreamContentChunk(chunk='{"result": "ok"}')

        return events()


def test_custom_provider_requests_structured_json_through_prompt(monkeypatch):
    monkeypatch.setenv("LLM", "custom")
    client = CustomProviderClient('```json\n{"result": "ok"}\n```')
    response_format = JSONSchemaResponse(
        name="response",
        json_schema=SCHEMA,
        strict=False,
    )

    result = asyncio.run(
        generate_structured_with_schema_retries(
            client,
            "test-model",
            messages=[
                SystemMessage(content="Base system prompt"),
                UserMessage(content="Generate the response"),
            ],
            response_format=response_format,
            json_schema=SCHEMA,
            validate_schema=True,
        )
    )

    assert result == {"result": "ok"}
    assert len(client.calls) == 1
    assert "response_format" not in client.calls[0]
    system_prompt = client.calls[0]["messages"][0].content
    assert system_prompt.startswith("Base system prompt")
    assert "Output format:" in system_prompt
    assert '"result"' in system_prompt
    assert "no Markdown code fences" in system_prompt


def test_other_providers_keep_json_schema_response_format(monkeypatch):
    monkeypatch.setenv("LLM", "openai")
    client = OtherProviderClient()
    response_format = JSONSchemaResponse(
        name="response",
        json_schema=SCHEMA,
        strict=False,
    )

    result = asyncio.run(
        generate_structured_with_schema_retries(
            client,
            "test-model",
            messages=[
                SystemMessage(content="Base system prompt"),
                UserMessage(content="Generate the response"),
            ],
            response_format=response_format,
            json_schema=SCHEMA,
            validate_schema=True,
        )
    )

    assert result == {"result": "ok"}
    assert client.calls[0]["response_format"] is response_format
    assert client.calls[0]["messages"][0].content == "Base system prompt"


def test_custom_provider_extracts_json_after_prose(monkeypatch):
    monkeypatch.setenv("LLM", "custom")
    client = CustomProviderClient(
        'Here is the JSON response:\n{"result": "ok"}\nThanks!'
    )

    result = asyncio.run(
        generate_structured_with_schema_retries(
            client,
            "test-model",
            messages=[SystemMessage(content="Base system prompt")],
            response_format=JSONSchemaResponse(
                name="response",
                json_schema=SCHEMA,
                strict=False,
            ),
            json_schema=SCHEMA,
            validate_schema=True,
        )
    )

    assert result == {"result": "ok"}


def test_custom_provider_generates_presentation_structure_from_fenced_json(
    monkeypatch,
):
    monkeypatch.setenv("LLM", "custom")
    client = CustomProviderClient('```json\n{"slides": [0, 1]}\n```')
    monkeypatch.setattr(
        structure_module,
        "resolve_configured_llm",
        lambda: ResolvedLLM(client, "test-model", None, None, {}),
    )
    layout = PresentationLayoutModel(
        name="test",
        slides=[
            SlideLayoutModel(
                id="title",
                json_schema={"type": "object", "properties": {}},
            ),
            SlideLayoutModel(
                id="content",
                json_schema={"type": "object", "properties": {}},
            ),
        ],
    )
    outline = PresentationOutlineModel(
        slides=[
            SlideOutlineModel(content="Slide one"),
            SlideOutlineModel(content="Slide two"),
        ]
    )

    structure = asyncio.run(
        structure_module.generate_presentation_structure(
            presentation_outline=outline,
            presentation_layout=layout,
        )
    )

    assert structure.slides == [0, 1]
    assert "response_format" not in client.calls[0]

