import copy

import pytest

from services.template_presenter.contract import check_presenter_layout

FONTS = {"Inter"}


def _rect(x, y, w, h):
    return {
        "type": "container",
        "position": {"x": x, "y": y},
        "size": {"width": w, "height": h},
        "fill": {"color": "#EEEEEE", "opacity": 1},
    }


def _text(w=600, h=200, family="Inter"):
    font = {"size": 20, "family": family, "color": "#111111"}
    return {
        "type": "text",
        "position": {"x": 0, "y": 0},
        "size": {"width": w, "height": h},
        "font": font,
        "runs": [{"text": "Hello", "font": dict(font)}],
        "decorative": False,
        "name": "body",
        "min_length": 1,
        "max_length": 20,
    }


def _comp(cid, x, y, elements, description="part"):
    return {"id": cid, "description": description, "position": {"x": x, "y": y}, "elements": elements}


def good_layout():
    placeholder = {
        "type": "image",
        "position": {"x": 0, "y": 0},
        "size": {"width": 288, "height": 512},
        "data": "/static/images/video-placeholder.png",
        "fit": "cover",
        "decorative": True,
        "name": "avatar_video",
        "is_icon": False,
        "video_placeholder": True,
    }
    return {
        "id": "intro_presenter_01",
        "description": "Title with presenter avatar video on the left",
        "components": [
            _comp("background", 0, 0, [_rect(0, 0, 1280, 720)]),
            _comp("backdrop", 84, 92, [_rect(0, 0, 312, 536)]),
            _comp("video_placeholder", 96, 104, [placeholder], "Avatar video placeholder"),
            _comp("text", 520, 104, [_text()]),
        ],
    }


def rules(layout):
    return {i.rule for i in check_presenter_layout(layout, FONTS)}


def slot(layout):
    return layout["components"][2]["elements"][0]


def test_good_layout_passes():
    assert check_presenter_layout(good_layout(), FONTS) == []


def test_two_placeholders():
    layout = good_layout()
    second = copy.deepcopy(layout["components"][2])
    second["id"] = "video_placeholder_2"
    second["position"] = {"x": 900, "y": 104}
    layout["components"].append(second)
    assert rules(layout) == {"placeholder_count"}


def test_no_placeholder():
    layout = good_layout()
    del layout["components"][2]
    assert rules(layout) == {"placeholder_count"}


def test_placeholder_shares_component():
    layout = good_layout()
    layout["components"][2]["elements"].append(_text(w=200, h=50))
    layout["components"][2]["elements"][1]["position"] = {"x": 424, "y": 0}
    assert rules(layout) == {"placeholder_component"}


def test_placeholder_wrong_component_id():
    layout = good_layout()
    layout["components"][2]["id"] = "avatar"
    assert rules(layout) == {"placeholder_component"}


def test_placeholder_not_decorative():
    layout = good_layout()
    slot(layout)["decorative"] = False
    assert rules(layout) == {"placeholder_element"}


def test_aspect():
    layout = good_layout()
    slot(layout)["size"] = {"width": 288, "height": 288}
    assert rules(layout) == {"aspect"}


def test_aspect_tolerance_accepts_listed_sizes():
    for w, h in [(312, 555), (324, 576), (360, 640)]:
        layout = good_layout()
        layout["components"][2]["position"]["y"] = 40
        slot(layout)["size"] = {"width": w, "height": h}
        assert rules(layout) == set()


def test_min_size():
    layout = good_layout()
    slot(layout)["size"] = {"width": 144, "height": 256}
    assert rules(layout) == {"min_size"}


def test_description_phrase():
    layout = good_layout()
    layout["description"] = "Title with video on the left"
    assert rules(layout) == {"description_phrase"}


def test_backdrop_missing():
    layout = good_layout()
    layout["components"].insert(0, layout["components"].pop(2))
    assert rules(layout) == {"backdrop"}


def test_backdrop_must_reach_the_slot():
    layout = good_layout()
    del layout["components"][:2]
    assert rules(layout) == {"backdrop"}


def test_content_overlap():
    layout = good_layout()
    layout["components"][3]["position"] = {"x": 100, "y": 110}
    layout["components"][3]["elements"][0]["size"] = {"width": 250, "height": 200}
    assert rules(layout) == {"content_overlap"}


def test_decorative_overlap_is_fine():
    layout = good_layout()
    layout["components"][3]["position"] = {"x": 100, "y": 110}
    layout["components"][3]["elements"][0]["decorative"] = True
    assert rules(layout) == set()


def test_off_stage():
    layout = good_layout()
    layout["components"][3]["position"] = {"x": 1200, "y": 104}
    layout["components"][3]["elements"][0]["size"] = {"width": 200, "height": 100}
    assert rules(layout) == {"off_stage"}


def test_font():
    layout = good_layout()
    layout["components"][3]["elements"][0]["font"]["family"] = "Comic Sans"
    assert rules(layout) == {"font"}


def test_run_font():
    layout = good_layout()
    layout["components"][3]["elements"][0]["runs"][0]["font"]["family"] = "Comic Sans"
    assert rules(layout) == {"font"}


def test_schema():
    assert rules({"id": "x"}) == {"schema"}


@pytest.mark.parametrize("size", [(0, 0), (0, 512), (288, 0), (-288, 512)])
def test_zero_size_slot_reports_min_size(size):
    layout = good_layout()
    slot(layout)["size"] = {"width": size[0], "height": size[1]}
    assert "min_size" in rules(layout)


# --- derived drafts (the pipeline's derive settings) must pass the contract ---

from services.template_presenter.contract import MIN_SIDE  # noqa: E402
from services.template_presenter.derive import derive_layouts  # noqa: E402


def _photo(w, h):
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


def _photo_layout(lid, w, h):
    return {
        "id": lid,
        "description": "Photo beside a headline",
        "components": [
            _comp("background", 0, 0, [_rect(0, 0, 1280, 720)]),
            _comp("media", 100, 50, [_photo(w, h)]),
            _comp("text", 800, 100, [_text(300, 60)]),
        ],
    }


def test_pipeline_derived_drafts_pass_the_contract():
    for w, h in [(600, 500), (300, 400), (1100, 620)]:
        derived = derive_layouts({"layouts": [_photo_layout("photo_1", w, h)]}, 1, 1, min_width=MIN_SIDE)
        assert len(derived) == 1, (w, h)
        assert check_presenter_layout(derived[0], FONTS) == [], (w, h)


def test_pipeline_derive_skips_photos_too_small_for_the_contract_slot():
    # only a ~180 px wide 9:16 slot fits in this photo: the bundled default takes it, the contract does not
    small = _photo_layout("small_1", 300, 360)
    bundled = derive_layouts({"layouts": [small]}, 1, 1)
    assert {i.rule for i in check_presenter_layout(bundled[0], FONTS)} == {"min_size"}
    assert derive_layouts({"layouts": [small]}, 1, 1, min_width=MIN_SIDE) == []


def test_font_used_by_the_imported_layouts_is_allowed():
    from services.template_presenter.contract import allowed_fonts

    imported = _photo_layout("imported_1", 600, 500)
    imported["components"][2]["elements"][0]["runs"][0]["font"]["family"] = "Arial"
    allowed = allowed_fonts({"Inter": "/inter.ttf"}, [imported])
    assert allowed == {"Inter", "Arial"}
    layout = good_layout()
    layout["components"][3]["elements"][0]["runs"][0]["font"]["family"] = "Arial"
    assert check_presenter_layout(layout, allowed) == []
    assert {i.rule for i in check_presenter_layout(layout, {"Inter"})} == {"font"}


def test_no_known_fonts_skips_the_font_rule():
    layout = good_layout()
    layout["components"][3]["elements"][0]["font"]["family"] = "Calibri"
    assert check_presenter_layout(layout, set()) == []
