import asyncio
from types import SimpleNamespace

from services.template_presenter import render as render_module
from services.template_presenter.archetypes import placeholder_component
from services.template_presenter.render import render_presenter_candidate
from templates.v2.models.layouts import SlideLayout


def _find_placeholder(components):
    found = []

    def walk(v):
        if isinstance(v, list):
            for i in v:
                walk(i)
        elif isinstance(v, dict):
            if v.get("video_placeholder"):
                found.append(v)
            for i in v.values():
                walk(i)

    walk(components)
    assert len(found) == 1
    return found[0]


def test_render_candidate_renders_empty_and_silhouette(monkeypatch):
    calls = []

    async def fake(data, width, height, fonts=None):
        calls.append((data, width, height, fonts))
        return SimpleNamespace(paths=["/tmp/a.png", "/tmp/b.png"])

    monkeypatch.setattr(render_module.EXPORT_TASK_SERVICE, "render_jsons_to_images", fake)
    layout = SlideLayout.model_validate(
        {
            "id": "t",
            "description": "presenter avatar video",
            "components": [placeholder_component(100, 50)],
        }
    )
    paths = asyncio.run(render_presenter_candidate(layout, {"Inter": "x"}))

    assert paths == ("/tmp/a.png", "/tmp/b.png")
    assert len(calls) == 1
    data, w, h, fonts = calls[0]
    assert (len(data), w, h, fonts) == (2, 1280, 720, {"Inter": "x"})
    assert _find_placeholder(data[0])["data"] == "/static/images/video-placeholder.png"
    assert _find_placeholder(data[1])["data"] == "/static/images/presenter-silhouette.png"
