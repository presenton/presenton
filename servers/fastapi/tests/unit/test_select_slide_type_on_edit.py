import asyncio
from types import SimpleNamespace

import pytest

from models.presentation_layout import PresentationLayoutModel, SlideLayoutModel
from utils.llm_calls import select_slide_type_on_edit as module


def _layout() -> PresentationLayoutModel:
    return PresentationLayoutModel(
        name="general",
        slides=[
            SlideLayoutModel(id="a", json_schema={}),
            SlideLayoutModel(id="b", json_schema={}),
        ],
    )


def _select(monkeypatch, returned_index: int, current: str = "b"):
    monkeypatch.setattr(
        module,
        "resolve_configured_llm",
        lambda: SimpleNamespace(client=object(), model="m"),
    )

    async def fake_generate(*_args, **_kwargs):
        return {"index": returned_index}

    monkeypatch.setattr(module, "generate_structured_with_schema_retries", fake_generate)
    slide = SimpleNamespace(layout=current, content={})
    return asyncio.run(
        module.get_slide_layout_from_prompt("edit", _layout(), slide, "")
    )


def test_valid_index_is_used(monkeypatch):
    assert _select(monkeypatch, 0).id == "a"


@pytest.mark.parametrize("bad_index", [-1, 2, 99])
def test_out_of_range_index_keeps_current_layout(monkeypatch, bad_index):
    assert _select(monkeypatch, bad_index, current="a").id == "a"
