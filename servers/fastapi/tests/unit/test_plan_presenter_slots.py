import asyncio
import json
from unittest.mock import AsyncMock, patch

from services.slide_video_service import PRESENTER_SPOTS
from tests.unit.test_templates_v2_anthropic_schema import _violations
from utils.llm_calls import plan_presenter_slots as module

MODULE = "utils.llm_calls.plan_presenter_slots"


def _text(x, y, w, h, words="Title"):
    return {
        "type": "text",
        "position": {"x": x, "y": y},
        "size": {"width": w, "height": h},
        "runs": [{"text": words}],
    }


def _slides(count):
    return [
        {
            "text": f"slide {i}",
            "note": "",
            "ui": {"elements": [_text(40, 40, 800, 120, f"Heading {i}")], "components": []},
        }
        for i in range(count)
    ]


def _run(count, indexes=None):
    return asyncio.run(
        module.plan_presenter_slots(_slides(count), deck_title="Deck", indexes=indexes)
    )


def _patched(structured):
    return (
        patch(f"{MODULE}.get_client"),
        patch(f"{MODULE}.get_llm_config"),
        patch(f"{MODULE}.get_model"),
        patch(f"{MODULE}.generate_structured_with_schema_retries", structured),
    )


def _reply(*pairs):
    return {"slides": [{"index": i, "spot": spot} for i, spot in pairs]}


def _prompt(structured):
    messages = structured.await_args.kwargs["messages"]
    return messages[0].content, messages[1].content


def test_llm_picks_slides_and_spots():
    structured = AsyncMock(
        return_value=_reply((0, "top_left"), (5, "middle_right"), (40, "top_left"))
    )
    a, b, c, d = _patched(structured)
    with a, b, c, d:
        # The last slide is always added; it has no spot from the AI.
        assert _run(10) == {0: "top_left", 5: "middle_right", 9: None}


def test_unknown_spot_is_dropped():
    structured = AsyncMock(return_value=_reply((0, "centre"), (9, "bottom_left")))
    a, b, c, d = _patched(structured)
    with a, b, c, d:
        assert _run(10) == {0: None, 9: "bottom_left"}


def test_prompt_shows_layout_and_spot_coverage():
    structured = AsyncMock(return_value=_reply((0, "bottom_right")))
    a, b, c, d = _patched(structured)
    with a, b, c, d:
        _run(4)
    system, user = _prompt(structured)
    for spot in PRESENTER_SPOTS:
        assert spot in system and spot in user
    assert "Heading 2" in user and "x=40 y=40 w=800 h=120" in user
    assert "top_left: 31%" in user


def test_prompt_reads_imported_decorative_content():
    structured = AsyncMock(return_value=_reply((0, "bottom_right")))
    slides = _slides(3)
    for slide in slides:
        slide["ui"]["elements"][0]["decorative"] = True
    a, b, c, d = _patched(structured)
    with a, b, c, d:
        asyncio.run(module.plan_presenter_slots(slides, deck_title="Deck"))
    assert '"Heading 1"' in _prompt(structured)[1]
    assert "top_left: 31%" in _prompt(structured)[1]


def test_fixed_slides_only_get_spots():
    structured = AsyncMock(
        return_value=_reply((0, "top_right"), (1, "top_left"), (6, "bottom_left"))
    )
    a, b, c, d = _patched(structured)
    with a, b, c, d:
        assert _run(12, indexes=[0, 6, 11]) == {0: "top_right", 6: "bottom_left", 11: None}
    system, user = _prompt(structured)
    assert "index: 6" in user and "index: 1\n" not in user
    assert "already been chosen" in system


def test_no_fixed_slides_skips_the_llm():
    structured = AsyncMock()
    a, b, c, d = _patched(structured)
    with a, b, c, d:
        assert _run(5, indexes=[]) == {}
    structured.assert_not_awaited()


def test_tiny_decks_still_get_spots_from_the_llm():
    structured = AsyncMock(return_value=_reply((0, "top_left"), (1, "bottom_left")))
    a, b, c, d = _patched(structured)
    with a, b, c, d:
        assert _run(2) == {0: "top_left", 1: "bottom_left"}
    assert "already been chosen" in _prompt(structured)[0]


def test_llm_failure_falls_back():
    structured = AsyncMock(side_effect=RuntimeError("boom"))
    a, b, c, d = _patched(structured)
    with a, b, c, d:
        assert _run(12) == {0: None, 4: None, 8: None, 11: None}
        assert _run(12, indexes=[0, 6, 11]) == {0: None, 6: None, 11: None}


def test_missing_llm_config_falls_back():
    structured = AsyncMock()
    with patch(f"{MODULE}.get_llm_config", side_effect=ValueError("no config")), patch(
        f"{MODULE}.generate_structured_with_schema_retries", structured
    ):
        assert _run(12) == {0: None, 4: None, 8: None, 11: None}
    structured.assert_not_awaited()


def test_schema_is_claude_compatible():
    schema = module.presenter_plan_schema()
    assert _violations(schema) == []
    for keyword in ("minItems", "maxItems", "minimum", "maximum"):
        assert keyword not in json.dumps(schema)
    spot = schema["properties"]["slides"]["items"]["properties"]["spot"]
    assert spot == {"type": "string", "enum": list(PRESENTER_SPOTS)}


def test_llm_call_that_never_returns_falls_back(monkeypatch):
    async def never_returns(*args, **kwargs):
        await asyncio.sleep(60)

    monkeypatch.setattr(module, "PRESENTER_PLAN_TIMEOUT_SECONDS", 0.01)
    a, b, c, d = _patched(never_returns)
    with a, b, c, d:
        assert _run(12) == {0: None, 4: None, 8: None, 11: None}


def test_llm_picking_too_many_slides_falls_back_keeping_spots():
    structured = AsyncMock(return_value=_reply(*((i, "top_left") for i in range(10))))
    a, b, c, d = _patched(structured)
    with a, b, c, d:
        assert _run(10) == {0: "top_left", 4: "top_left", 8: "top_left", 9: "top_left"}


def test_llm_picking_up_to_half_is_kept():
    structured = AsyncMock(
        return_value=_reply(*((i, "bottom_right") for i in (0, 2, 4, 6, 9)))
    )
    a, b, c, d = _patched(structured)
    with a, b, c, d:
        assert list(_run(10)) == [0, 2, 4, 6, 9]
