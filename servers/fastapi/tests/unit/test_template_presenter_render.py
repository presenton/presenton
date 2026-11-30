import asyncio
from types import SimpleNamespace

from services.template_presenter import render as render_module
from services.template_presenter.archetypes import placeholder_component
from services.template_presenter.render import render_fonts_payload, render_presenter_candidate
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
    payloads = []

    def fake_payload(fonts):
        payloads.append(fonts)
        return {"css": "@font-face {}"}

    monkeypatch.setattr(render_module, "render_fonts_payload", fake_payload)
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
    assert payloads == [{"Inter": "x"}]
    assert (len(data), w, h, fonts) == (2, 1280, 720, {"css": "@font-face {}"})
    assert _find_placeholder(data[0])["data"] == "/static/images/video-placeholder.png"
    assert _find_placeholder(data[1])["data"] == "/static/images/presenter-silhouette.png"


MERRIWEATHER_URL = "/vendor/fonts/serif/merriweather/Merriweather[opsz,wdth,wght].ttf"


def test_fonts_payload_declares_each_map_family_with_a_local_file():
    payload = render_fonts_payload({"Brand Serif": MERRIWEATHER_URL})

    assert list(payload) == ["css"]
    css = payload["css"]
    assert '@font-face { font-family: "Brand Serif"; src: url("file://' in css
    assert "font-weight: 100 900" in css
    # The file's own names (here "Merriweather Light", not the map key) are declared too.
    assert 'font-family: "Merriweather Light"' in css


def test_fonts_payload_is_empty_when_nothing_resolves():
    assert render_fonts_payload({"Inter": "/vendor/fonts/missing.ttf", "Other": "x"}) == {}
    assert render_fonts_payload({}) == {}


INJECTION = 'x\n"; } body{display:none} @font-face{'


def test_css_string_drops_control_characters():
    from templates.fonts_and_slides_preview import _css_string

    out = _css_string("a\x00b\tc\r\nd\x1fe\x7ff" + INJECTION)
    assert not any(ord(ch) < 0x20 or ord(ch) == 0x7F for ch in out)
    assert out.startswith("abcdef")


def test_fonts_payload_keeps_an_injected_family_inside_one_string():
    css = render_fonts_payload({INJECTION: MERRIWEATHER_URL})["css"]
    rule = next(line for line in css.split("\n") if "display:none" in line)
    assert "\n" not in rule
    # The quote is escaped, so the injected text stays inside the font-family string.
    assert 'font-family: "x\\"; } body{display:none} @font-face{";' in rule
