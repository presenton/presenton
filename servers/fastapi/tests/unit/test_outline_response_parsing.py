import asyncio
import json
import tempfile
import uuid
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import pytest
from fastapi import HTTPException
from llmai.shared import (
    ResponseStreamCompletionChunk,
    ResponseStreamThinkingChunk,
)

from api.v1.ppt.endpoints import outlines as outlines_endpoint
from services.configured_llm import ResolvedLLM
from tests.mocks.llm import content_event
from utils.llm_calls import generate_presentation_outlines as outline_module
from utils.outline_parsing import (
    OutlineParseError,
    parse_outline_response,
    parse_presentation_outline,
)

MARKDOWN_OUTLINE = """儿童贫血的识别与规范管理

## 儿童贫血概述

儿童贫血是儿童常见的健康问题。

## 常见病因

缺铁性贫血、溶血性贫血等。
"""


def _collect_async_chunks(generator):
    async def _collect():
        return [chunk async for chunk in generator]

    return asyncio.run(_collect())


def _outline_resolution():
    client = SimpleNamespace(_presenton_environment={})
    return ResolvedLLM(client, "fake-model", None, None, {}), "unavailable", None, "auto"


def _run_outline_generation(events, n_slides=1):
    async def fake_stream_generate_events(_client, **_kwargs):
        for event in events:
            yield event

    with patch.object(
        outline_module, "_resolve_outline_request", return_value=_outline_resolution()
    ), patch.object(
        outline_module, "get_generate_kwargs", side_effect=lambda **kwargs: kwargs
    ), patch.object(
        outline_module,
        "stream_generate_events",
        side_effect=fake_stream_generate_events,
    ):
        return _collect_async_chunks(
            outline_module.generate_ppt_outline(
                content="儿童贫血",
                n_slides=n_slides,
                language="简体中文",
            )
        )


def test_valid_json_outline_parses_unchanged():
    text = json.dumps(
        {"slides": [{"content": "## Intro\nBody"}]}, ensure_ascii=False
    )

    assert parse_outline_response(text) == {
        "slides": [{"content": "## Intro\nBody"}]
    }
    outline = parse_presentation_outline(text)
    assert [slide.content for slide in outline.slides] == ["## Intro\nBody"]


def test_markdown_fenced_json_outline_parses():
    text = (
        "Here is the outline:\n"
        "```json\n"
        '{"slides": [{"content": "## 概述\\n内容"}]}\n'
        "```\n"
    )

    outline = parse_presentation_outline(text)

    assert [slide.content for slide in outline.slides] == ["## 概述\n内容"]


def test_plain_markdown_outline_is_converted_to_slides():
    outline = parse_presentation_outline(MARKDOWN_OUTLINE)

    assert [slide.content for slide in outline.slides] == [
        "## 儿童贫血概述\n\n儿童贫血是儿童常见的健康问题。",
        "## 常见病因\n\n缺铁性贫血、溶血性贫血等。",
    ]
    # The standalone presentation title is not turned into an extra slide.
    assert len(outline.slides) == 2
    assert all("识别与规范管理" not in slide.content for slide in outline.slides)


def test_markdown_table_is_preserved():
    text = """## 发病率

| 年龄 | 发病率 |
| --- | --- |
| 6-12 月 | 30% |
| 1-2 岁 | 15% |

## 结论

补充铁剂。
"""

    outline = parse_presentation_outline(text)

    assert (
        "| 年龄 | 发病率 |\n| --- | --- |\n| 6-12 月 | 30% |\n| 1-2 岁 | 15% |"
        in outline.slides[0].content
    )
    assert outline.slides[1].content.startswith("## 结论")


def test_heading_inside_code_block_does_not_split_slide():
    text = """## 示例代码

```markdown
## 这不是幻灯片标题
```

### 三级标题保留

- 列表项一
- 列表项二
"""

    outline = parse_presentation_outline(text)

    assert len(outline.slides) == 1
    content = outline.slides[0].content
    assert "## 这不是幻灯片标题" in content
    assert "### 三级标题保留" in content
    assert "- 列表项一" in content


def test_reasoning_content_is_not_part_of_final_outline():
    events = [
        ResponseStreamThinkingChunk(chunk="内部推理：不应出现在大纲里"),
        content_event('{"slides": [{"content": "## 正文\\n内容"}]}'),
        ResponseStreamCompletionChunk(
            content={"slides": [{"content": "## 正文\n内容"}]},
            finish_reason="stop",
        ),
    ]

    chunks = _run_outline_generation(events)
    text = "".join(chunks)

    assert "内部推理" not in text
    assert parse_presentation_outline(text).slides[0].content == "## 正文\n内容"


def test_streamed_content_chunks_are_concatenated():
    events = [
        content_event('{"slides": ['),
        content_event('{"content": "## 概述\\n'),
        content_event('第一页内容"}'),
        content_event("]}"),
    ]

    chunks = _run_outline_generation(events)

    assert "".join(chunks) == (
        '{"slides": [{"content": "## 概述\\n第一页内容"}]}'
    )
    outline = parse_presentation_outline("".join(chunks))
    assert outline.slides[0].content == "## 概述\n第一页内容"


def test_finish_reason_length_is_not_treated_as_success():
    events = [
        content_event('{"slides": [{"content": "## 概述\\n被截断'),
        ResponseStreamCompletionChunk(content=None, finish_reason="length"),
    ]

    chunks = _run_outline_generation(events)

    assert isinstance(chunks[-1], HTTPException)
    assert chunks[-1].status_code == 422
    assert "output-token limit" in str(chunks[-1].detail)


def test_finish_reason_stop_still_succeeds():
    events = [
        content_event('{"slides": [{"content": "## 概述\\n内容"}]}'),
        ResponseStreamCompletionChunk(content=None, finish_reason="stop"),
    ]

    chunks = _run_outline_generation(events)

    assert all(isinstance(chunk, str) for chunk in chunks)
    assert parse_presentation_outline("".join(chunks)).slides[0].content == (
        "## 概述\n内容"
    )


def test_eight_slide_markdown_outline_yields_eight_slides():
    text = "\n\n".join(
        f"## 第{index}页\n第{index}页内容" for index in range(1, 9)
    )

    outline = parse_presentation_outline(text)

    assert len(outline.slides) == 8
    assert outline.slides[0].content == "## 第1页\n第1页内容"
    assert outline.slides[-1].content == "## 第8页\n第8页内容"


def test_invalid_response_fails_clearly():
    with pytest.raises(OutlineParseError):
        parse_presentation_outline("这不是大纲，也没有二级标题。")
    with pytest.raises(OutlineParseError):
        parse_presentation_outline('{"foo": "bar"}')
    with pytest.raises(OutlineParseError):
        parse_presentation_outline('{"slides": "not a list"}')
    assert parse_outline_response("plain text without structure") is None


def test_json_schema_provider_behaviour_is_unchanged():
    text = '{"slides": [{"content": "## Intro\\n- A\\n- B"}]}'
    captured = {}

    async def fake_stream_generate_events(_client, **kwargs):
        captured.update(kwargs)
        yield content_event(text)

    with patch.object(
        outline_module, "_resolve_outline_request", return_value=_outline_resolution()
    ), patch.object(
        outline_module, "get_generate_kwargs", side_effect=lambda **kwargs: kwargs
    ), patch.object(
        outline_module,
        "stream_generate_events",
        side_effect=fake_stream_generate_events,
    ):
        chunks = _collect_async_chunks(
            outline_module.generate_ppt_outline(
                content="Intro",
                n_slides=1,
                language="English",
            )
        )

    assert "".join(chunks) == text
    assert captured["response_format"].type == "json_schema"
    assert captured["response_format"].strict is False
    assert parse_presentation_outline(text).model_dump() == {
        "slides": [{"content": "## Intro\n- A\n- B"}]
    }


def test_reformat_retry_only_restructures_existing_content():
    captured = {}

    async def fake_stream_generate_events(_client, **kwargs):
        captured.update(kwargs)
        yield content_event('{"slides": [{"content": "## 概述\\n内容"}]}')

    with patch.object(
        outline_module, "_resolve_outline_request", return_value=_outline_resolution()
    ), patch.object(
        outline_module, "get_generate_kwargs", side_effect=lambda **kwargs: kwargs
    ), patch.object(
        outline_module,
        "stream_generate_events",
        side_effect=fake_stream_generate_events,
    ):
        text = asyncio.run(
            outline_module.reformat_outline_response(
                "## 概述\n内容", n_slides=1
            )
        )

    assert text == '{"slides": [{"content": "## 概述\\n内容"}]}'
    assert "Only restructure" in str(captured["messages"][0].content)
    assert "Number of slides: 1" in str(captured["messages"][1].content)
    assert "## 概述\n内容" in str(captured["messages"][1].content)


class _FakePresentation:
    def __init__(self, n_slides=8):
        self.id = uuid.uuid4()
        self.web_search = False
        self.file_paths = []
        self.n_slides = n_slides
        self.include_table_of_contents = False
        self.include_title_slide = False
        self.content = "儿童贫血"
        self.language = "简体中文"
        self.tone = "default"
        self.verbosity = "default"
        self.instructions = None
        self.outlines = None
        self.title = None

    def model_dump(self, mode="json"):
        return {
            "id": str(self.id),
            "title": self.title,
            "outlines": self.outlines,
        }


class _FakeSession:
    def __init__(self, presentation):
        self.presentation = presentation
        self.added = []
        self.commits = 0

    async def get(self, _model, _id):
        return self.presentation

    def add(self, obj):
        self.added.append(obj)

    async def commit(self):
        self.commits += 1

    async def rollback(self):
        return None


class _FakeRequest:
    async def is_disconnected(self):
        return False


def _run_outline_endpoint(stream_chunks, *, retry_text=None, n_slides=8):
    presentation = _FakePresentation(n_slides=n_slides)
    session = _FakeSession(presentation)
    request = _FakeRequest()

    async def fake_generate_ppt_outline(*_args, **_kwargs):
        for chunk in stream_chunks:
            yield chunk

    async def _collect():
        with patch.object(
            outlines_endpoint,
            "get_web_search_route",
            return_value=("unavailable", None),
        ), patch.object(
            outlines_endpoint,
            "get_selected_web_search_provider",
            return_value=SimpleNamespace(value="none"),
        ), patch.object(
            outlines_endpoint.TEMP_FILE_SERVICE,
            "create_temp_dir",
            return_value=tempfile.gettempdir(),
        ), patch.object(
            outlines_endpoint.MEM0_PRESENTATION_MEMORY_SERVICE,
            "store_generation_context",
            new=AsyncMock(),
        ), patch.object(
            outlines_endpoint.MEM0_PRESENTATION_MEMORY_SERVICE,
            "store_generated_outlines",
            new=AsyncMock(),
        ), patch.object(
            outlines_endpoint,
            "generate_ppt_outline",
            side_effect=fake_generate_ppt_outline,
        ), patch.object(
            outlines_endpoint,
            "reformat_outline_response",
            new=AsyncMock(return_value=retry_text),
        ):
            response = await outlines_endpoint.stream_outlines(
                presentation.id, request, session
            )
            body = [chunk async for chunk in response.body_iterator]
            return body, presentation, session

    return asyncio.run(_collect())


def test_stream_endpoint_accepts_markdown_outline_with_eight_slides():
    markdown = "\n\n".join(
        f"## 第{index}页\n第{index}页内容" for index in range(1, 9)
    )

    body_chunks, presentation, session = _run_outline_endpoint(
        [markdown], n_slides=8
    )
    body = "".join(body_chunks)

    assert '"type": "complete"' in body
    assert '"type": "error"' not in body
    assert len(presentation.outlines["slides"]) == 8
    assert session.commits == 1


def test_stream_endpoint_retries_format_fix_once_for_unusable_response():
    retry_text = json.dumps(
        {
            "slides": [
                {"content": f"## 第{index}页\n第{index}页内容"}
                for index in range(1, 9)
            ]
        },
        ensure_ascii=False,
    )

    body_chunks, presentation, _ = _run_outline_endpoint(
        ["no headings at all"], retry_text=retry_text, n_slides=8
    )
    body = "".join(body_chunks)

    assert '"type": "complete"' in body
    assert len(presentation.outlines["slides"]) == 8


def test_stream_endpoint_returns_error_when_parse_and_retry_fail():
    body_chunks, presentation, session = _run_outline_endpoint(
        ["still not an outline"], retry_text=None, n_slides=8
    )
    body = "".join(body_chunks)

    assert '"type": "error"' in body
    assert "provider_invalid_response" in body
    assert presentation.outlines is None
    assert session.commits == 0


def test_stream_endpoint_reports_truncated_outline_as_error():
    body_chunks, presentation, session = _run_outline_endpoint(
        [
            HTTPException(
                status_code=422,
                detail="The model reached its output-token limit before completing the presentation outline.",
            )
        ],
        n_slides=8,
    )
    body = "".join(body_chunks)

    assert '"type": "error"' in body
    assert "output-token limit" in body
    assert presentation.outlines is None
    assert session.commits == 0


def test_smart_generation_path_is_independent_of_standard_outline_parser():
    import inspect

    from utils.llm_calls import generate_smart_presentation

    assert "outline_parsing" not in inspect.getsource(generate_smart_presentation)
