import json
from types import SimpleNamespace

from llmai.shared import ImageContentPart

from services.template_presenter.models import PresenterBrief
from services.template_presenter.reviewer import review_presenter_layout

BRIEF = PresenterBrief(
    archetype="title",
    style_source_layout_id="plain",
    slot_side="left",
    content_outline="headline and subtitle",
)


class FakeClient:
    def __init__(self, reply):
        self.reply = reply
        self.calls = []

    def generate(self, **kw):
        self.calls.append(kw)
        return SimpleNamespace(content=json.dumps(self.reply))


def _paths(tmp_path, count):
    out = []
    for i in range(count):
        path = tmp_path / f"i{i}.png"
        path.write_bytes(bytes([i]))
        out.append(str(path))
    return out


def test_reviewer_sends_both_renders_and_references(tmp_path):
    paths = _paths(tmp_path, 7)
    client = FakeClient({"passed": True, "issues": []})
    verdict = review_presenter_layout(BRIEF, paths[0], paths[1], paths[2:], client=client, model="m")
    assert verdict.passed is True
    user = client.calls[0]["messages"][1]
    images = [p for p in user.content if isinstance(p, ImageContentPart)]
    assert len(images) == 2 + 3
    assert [img.data for img in images] == [bytes([i]) for i in range(5)]


def test_reviewer_rubric_in_prompt(tmp_path):
    paths = _paths(tmp_path, 2)
    client = FakeClient({"passed": True, "issues": []})
    review_presenter_layout(BRIEF, paths[0], paths[1], [], client=client, model="m")
    prompt = client.calls[0]["messages"][0].content
    for kind in ("style", "empty_state", "face_covered", "overflow", "legibility", "brief"):
        assert kind in prompt
    assert "top 60%" in prompt


def test_reviewer_prompt_makes_slot_side_authoritative(tmp_path):
    paths = _paths(tmp_path, 2)
    client = FakeClient({"passed": True, "issues": []})
    review_presenter_layout(BRIEF, paths[0], paths[1], [], client=client, model="m")
    prompt = client.calls[0]["messages"][0].content
    assert "slot_side is authoritative" in prompt
    assert "ignore any side wording in the outline" in prompt


def test_reviewer_prompt_allows_designed_backdrops_and_minor_differences(tmp_path):
    paths = _paths(tmp_path, 2)
    client = FakeClient({"passed": True, "issues": []})
    review_presenter_layout(BRIEF, paths[0], paths[1], [], client=client, model="m")
    prompt = client.calls[0]["messages"][0].content
    # (a) offset backdrop is intended, not overflow
    assert "offset behind the slot" in prompt and "is an intended design, not overflow" in prompt
    # (b) tinted / framed / solid backdrop is a designed empty state
    assert "tinted, framed or solid accent panel behind the slot counts as a designed empty state" in prompt
    # (c) typography by family class only when plainly different
    assert "only when the rendered fonts plainly differ" in prompt
    # (d) only clear, user-visible problems
    assert "Fail only for clear, user-visible problems" in prompt


def test_reviewer_fail_without_issues_is_normalized(tmp_path):
    paths = _paths(tmp_path, 2)
    client = FakeClient({"passed": False, "issues": []})
    verdict = review_presenter_layout(BRIEF, paths[0], paths[1], [], client=client, model="m")
    assert verdict.passed is False
    assert len(verdict.issues) == 1
    assert verdict.issues[0].kind == "brief"
    assert "unspecified" in verdict.issues[0].detail
