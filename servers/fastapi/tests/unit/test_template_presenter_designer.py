import json
from types import SimpleNamespace

import pytest

from services.template_presenter.designer import design_presenter_layout
from services.template_presenter.models import ContractIssue, PresenterBrief, ReviewIssue
from services.template_presenter.style import TemplateStyle
from templates.v2.models.layouts import SlideLayout, SlideLayouts

STYLE = TemplateStyle("#FFFFFF", "#112233", "#FFFFFF", "#EEEEEE", {"name": "Inter"}, {"name": "Inter"}, 40, 18)


def _layout_dict(id_, marker):
    return {
        "id": id_,
        "description": f"{id_} layout {marker}",
        "components": [
            {
                "id": "c",
                "description": "c",
                "position": {"x": 0, "y": 0},
                "elements": [
                    {
                        "type": "text",
                        "data": "x",
                        "position": {"x": 0, "y": 0},
                        "size": {"width": 400, "height": 80},
                        "decorative": False,
                        "name": "t",
                        "runs": [{"text": "x", "font": {"name": "Inter", "size": 20}}],
                        "min_length": 1,
                        "max_length": 40,
                    }
                ],
            }
        ],
    }


LAYOUTS = SlideLayouts.model_validate(
    {"layouts": [_layout_dict("plain", "PLAIN_MARK"), _layout_dict("other", "OTHER_MARK")]}
)


class FakeClient:
    def __init__(self, result):
        self.result = result
        self.calls = []

    def generate(self, **kw):
        self.calls.append(kw)
        return SimpleNamespace(content=json.dumps(self.result), tool_calls=[])


def _brief(**kw):
    base = dict(
        archetype="content",
        style_source_layout_id="plain",
        slot_side="right",
        content_outline="headline and three bullets",
    )
    return PresenterBrief(**{**base, **kw})


def _run(client, brief=None, **kw):
    return design_presenter_layout(
        brief or _brief(), LAYOUTS, None, STYLE, {"Inter": "/f.ttf"}, client=client, model="m", **kw
    )


def _texts(call):
    system, user = call["messages"][0], call["messages"][1]
    return system.content, user.content


def test_designer_prompt_embeds_contract_and_source():
    client = FakeClient(_layout_dict("new_layout", "NEW"))
    layout = _run(client)
    assert isinstance(layout, SlideLayout)
    system, user = _texts(client.calls[0])
    for word in ("video_placeholder", "presenter avatar video", "9:16", "backdrop"):
        assert word in system
    assert "PLAIN_MARK" in user and "OTHER_MARK" not in user
    assert "right" in user and "headline and three bullets" in user


def test_fix_round_includes_previous_and_issues():
    client = FakeClient(_layout_dict("new_layout", "NEW"))
    previous = SlideLayout.model_validate(_layout_dict("prev_layout", "PREV_MARK"))
    issues = [ContractIssue(rule="r", detail="slot too small"), ReviewIssue(kind="overflow", detail="title spills")]
    _run(client, previous=previous, issues=issues)
    _, user = _texts(client.calls[0])
    assert "PREV_MARK" in user
    assert "slot too small" in user and "title spills" in user
    assert "Keep everything" in user


def test_designer_prompt_makes_slot_side_authoritative():
    client = FakeClient(_layout_dict("new_layout", "NEW"))
    _run(client, _brief(slot_side="left", content_outline="slot on the right, bullets on the left"))
    system, user = _texts(client.calls[0])
    assert "slot_side is authoritative" in system
    assert "ignore any side wording in the outline" in system
    assert "on the left side" in user


def test_designer_prompt_keeps_the_source_background_and_chrome():
    client = FakeClient(_layout_dict("new_layout", "NEW"))
    _run(client)
    system, _ = _texts(client.calls[0])
    assert "copy the style source layout's background and decorative chrome components verbatim" in system
    assert "Never drop them" in system


def test_designer_offers_preview_tool():
    client = FakeClient(_layout_dict("new_layout", "NEW"))
    _run(client)
    assert [t.name for t in client.calls[0]["tools"]] == ["previewSlide"]


def test_preview_tool_gets_the_font_face_payload(monkeypatch):
    from services.template_presenter import designer as designer_module

    seen = []

    def fake_payload(fonts):
        seen.append(fonts)
        return {"css": "@font-face { font-family: \"Inter\"; }"}

    monkeypatch.setattr(designer_module, "render_fonts_payload", fake_payload)
    client = FakeClient(_layout_dict("new_layout", "NEW"))
    _run(client)
    assert seen == [{"Inter": "/f.ttf"}]
    assert client.calls[0]["tools"][0]._fonts == {"css": "@font-face { font-family: \"Inter\"; }"}


def test_derive_source_is_included():
    client = FakeClient(_layout_dict("new_layout", "NEW"))
    _run(client, _brief(derive_from_layout_id="other"))
    _, user = _texts(client.calls[0])
    assert "OTHER_MARK" in user


def _listed_fonts(user):
    context = json.loads(user.split("reusable components):\n", 1)[1].split("\n\n", 1)[0])
    return context["template"]["fonts"]


def test_prompt_lists_the_allowed_fonts_not_only_those_with_files():
    client = FakeClient(_layout_dict("new_layout", "NEW"))
    _run(client, allowed_fonts={"Inter", "Arial"})
    _, user = _texts(client.calls[0])
    assert _listed_fonts(user) == ["Arial", "Inter"]


def test_prompt_lists_the_font_files_without_an_allowed_set():
    client = FakeClient(_layout_dict("new_layout", "NEW"))
    _run(client)
    _, user = _texts(client.calls[0])
    assert _listed_fonts(user) == ["Inter"]


def test_designer_on_anthropic_sends_no_response_schema_and_asks_for_json_only():
    client = FakeClient(_layout_dict("new_layout", "NEW"))
    layout = design_presenter_layout(
        _brief(), LAYOUTS, None, STYLE, {"Inter": "/f.ttf"}, client=client, model="anthropic/claude-haiku-5.5"
    )
    assert layout.id == "new_layout"
    assert len(client.calls) == 1
    assert "response_format" not in client.calls[0]
    _, user = _texts(client.calls[0])
    assert "ONLY one JSON object" in user
    assert "video_placeholder" in client.calls[0]["messages"][0].content


def test_designer_on_other_models_sends_the_response_schema():
    client = FakeClient(_layout_dict("new_layout", "NEW"))
    _run(client)
    assert "response_format" in client.calls[0]
    _, user = _texts(client.calls[0])
    assert "ONLY one JSON object" not in user


class GrammarTooLargeOnceClient(FakeClient):
    def generate(self, **kw):
        self.calls.append(kw)
        if "response_format" in kw:
            try:
                raise ValueError("400: Provider returned error")
            except ValueError:
                raise RuntimeError("provider call failed") from RuntimeError(
                    "invalid_request_error: The compiled grammar is too large, which would cause performance issues."
                )
        return SimpleNamespace(content=json.dumps(self.result), tool_calls=[])


def test_designer_retries_once_without_schema_when_grammar_is_too_large():
    client = GrammarTooLargeOnceClient(_layout_dict("new_layout", "NEW"))
    layout = design_presenter_layout(
        _brief(), LAYOUTS, None, STYLE, {"Inter": "/f.ttf"}, client=client, model="openai/gpt-x"
    )
    assert layout.id == "new_layout"
    assert len(client.calls) == 2
    assert "response_format" in client.calls[0]
    assert "response_format" not in client.calls[1]
    _, user = _texts(client.calls[1])
    assert "ONLY one JSON object" in user


def test_designer_does_not_retry_other_errors_without_schema():
    class FailingClient(FakeClient):
        def generate(self, **kw):
            self.calls.append(kw)
            raise RuntimeError("500: upstream down")

    client = FailingClient(None)

    with pytest.raises(RuntimeError, match="upstream down"):
        design_presenter_layout(
            _brief(), LAYOUTS, None, STYLE, {"Inter": "/f.ttf"}, client=client, model="openai/gpt-x"
        )
    assert all("response_format" in call for call in client.calls)
