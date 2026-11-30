import json
from types import SimpleNamespace

import pytest
from llmai.shared import ImageContentPart

from services.template_presenter.planner import plan_presenter_layouts
from services.template_presenter.style import TemplateStyle
from templates.v2.models.layouts import SlideLayouts

STYLE = TemplateStyle("#FFFFFF", "#112233", "#FFFFFF", "#EEEEEE", {"name": "Inter"}, {"name": "Inter"}, 40, 18)


def _text(text="x"):
    return {
        "type": "text",
        "data": text,
        "position": {"x": 0, "y": 0},
        "size": {"width": 400, "height": 80},
        "decorative": False,
        "name": "t",
        "runs": [{"text": text, "font": {"name": "Inter", "size": 20}}],
        "min_length": 1,
        "max_length": 40,
    }


def _photo(w=600, h=500):
    return {
        "type": "image",
        "data": "/static/images/replaceable_template_image.png",
        "fit": "cover",
        "position": {"x": 0, "y": 0},
        "size": {"width": w, "height": h},
        "decorative": False,
        "name": "photo",
        "is_icon": False,
    }


def _layouts():
    def layout(id_, elements):
        return {
            "id": id_,
            "description": id_,
            "components": [{"id": "c", "description": "c", "position": {"x": 0, "y": 0}, "elements": elements}],
        }

    return SlideLayouts.model_validate(
        {
            "layouts": [
                layout("plain", [_text()]),
                layout("photo", [_text(), _photo()]),
                # A content photo, but only a ~180 px 9:16 slot fits in it: below the contract's 200.
                layout("small_photo", [_photo(300, 360)]),
            ]
        }
    )


def _brief(i=0, **kw):
    base = {
        "archetype": "content",
        "style_source_layout_id": "plain",
        "slot_side": "left",
        "content_outline": f"outline {i}",
    }
    return {**base, **kw}


class FakeClient:
    """Answers with `briefs`, or with each list of `answers` in turn (the last one repeats)."""

    def __init__(self, briefs=None, answers=None):
        self.answers = answers or [briefs]
        self.calls = []

    def generate(self, **kw):
        briefs = self.answers[min(len(self.calls), len(self.answers) - 1)]
        self.calls.append(kw)
        return SimpleNamespace(content=json.dumps({"briefs": briefs}))


def _plan(client, count=3, paths=()):
    return plan_presenter_layouts(_layouts(), list(paths), STYLE, count, client=client, model="m")


def test_planner_returns_exactly_count_briefs():
    briefs = _plan(FakeClient([_brief(i) for i in range(5)]), count=3)
    assert [b.content_outline for b in briefs] == ["outline 0", "outline 1", "outline 2"]
    with pytest.raises(ValueError):
        _plan(FakeClient([_brief(i) for i in range(2)]), count=3)


def test_planner_drops_unknown_source_ids():
    client = FakeClient(
        [
            _brief(0, style_source_layout_id="ghost"),
            _brief(1, derive_from_layout_id="plain"),
            _brief(2, derive_from_layout_id="photo"),
            _brief(3, derive_from_layout_id="ghost"),
        ]
    )
    briefs = _plan(client, count=4)
    assert briefs[0].style_source_layout_id == "plain"
    assert briefs[1].derive_from_layout_id is None
    assert briefs[2].derive_from_layout_id == "photo"
    assert briefs[3].derive_from_layout_id is None


def test_planner_sends_at_most_six_images(tmp_path):
    paths = []
    for i in range(20):
        path = tmp_path / f"s{i}.png"
        path.write_bytes(bytes([i]))
        paths.append(str(path))
    client = FakeClient([_brief(i) for i in range(3)])
    _plan(client, paths=paths)
    user = client.calls[0]["messages"][1]
    images = [p for p in user.content if isinstance(p, ImageContentPart)]
    assert len(images) == 6
    assert images[0].data == bytes([0]) and images[-1].data == bytes([19])


def test_planner_prompt_requires_core_archetypes():
    client = FakeClient([_brief(i) for i in range(3)])
    _plan(client)
    prompt = client.calls[0]["messages"][0].content
    for word in ("title", "content", "section", "closing", "vary"):
        assert word in prompt


def test_planner_prompt_keeps_the_slot_side_out_of_the_outline():
    client = FakeClient([_brief(i) for i in range(3)])
    _plan(client)
    prompt = client.calls[0]["messages"][0].content
    assert "slot_side is the only place that states the slot side" in prompt
    assert "never say left, right or center" in prompt


def test_planner_only_derives_from_photos_with_room_for_a_contract_slot():
    client = FakeClient([_brief(0, derive_from_layout_id="small_photo"), _brief(1, derive_from_layout_id="photo"), _brief(2)])
    briefs = _plan(client)
    assert briefs[0].derive_from_layout_id is None
    assert briefs[1].derive_from_layout_id == "photo"
    context = json.loads(client.calls[0]["messages"][1].content[0].split("Template context:\n", 1)[1].split("\n\n", 1)[0])
    flags = {l["id"]: l["has_large_photo"] for l in context["layouts"]}
    assert flags == {"plain": False, "photo": True, "small_photo": False}


def test_planner_retries_a_short_list():
    client = FakeClient(answers=[[_brief(i) for i in range(2)], [_brief(i) for i in range(3)]])
    briefs = _plan(client, count=3)
    assert len(briefs) == 3
    assert len(client.calls) == 2
