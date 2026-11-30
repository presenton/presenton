import pytest

from services.pptx_import.presenter_slots import (
    add_presenter_slot,
    fallback_presenter_slides,
    normalize_presenter_slides,
    spread_presenter_slides,
)
from services.slide_video_service import (
    PRESENTER_SLOT_ASPECT,
    PRESENTER_SPOTS,
    default_placeholder_box,
    find_video_placeholder_box,
    presenter_spot_boxes,
    presenter_spot_coverage,
)


@pytest.mark.parametrize(
    "s,n,expected",
    [
        (12, 3, [0, 6, 11]),
        (10, 3, [0, 5, 9]),
        (6, 3, [0, 3, 5]),
        (5, 1, [0]),
        (3, 9, [0, 1, 2]),
        (1, 2, [0]),
        (4, 0, []),
        (0, 3, []),
    ],
)
def test_spread(s, n, expected):
    assert spread_presenter_slides(s, n) == expected


@pytest.mark.parametrize(
    "s,expected",
    [(1, [0]), (2, [0, 1]), (12, [0, 4, 8, 11]), (9, [0, 4, 8]), (5, [0, 4])],
)
def test_fallback(s, expected):
    assert fallback_presenter_slides(s) == expected


def test_normalize_forces_ends_and_drops_bad():
    assert normalize_presenter_slides([3, 99, -1, 3, "x"], 6) == [0, 3, 5]


def test_slot_without_a_spot_is_bottom_right_portrait_on_an_empty_slide():
    ui = add_presenter_slot({"id": "s", "components": [], "elements": []})
    box = find_video_placeholder_box(ui)
    assert box == default_placeholder_box(*PRESENTER_SLOT_ASPECT)
    assert box.size.height > box.size.width


def test_existing_slot_is_kept_as_a_copy():
    ui = add_presenter_slot({"id": "s", "components": [], "elements": []})
    again = add_presenter_slot(ui)
    assert again == ui and again is not ui


def test_slot_component_sits_where_its_placeholder_is():
    # The editor sizes a component's frame from its children, starting at the
    # component origin: an element offset from it gets a wrong selection box.
    ui = add_presenter_slot({"id": "s", "components": [], "elements": []})
    box = find_video_placeholder_box(ui)
    (component,) = ui["components"]
    assert component["position"] == {"x": box.position.x, "y": box.position.y}
    assert component["elements"][0]["position"] == {"x": 0, "y": 0}


def _text(x, y, w, h):
    return {"type": "text", "position": {"x": x, "y": y}, "size": {"width": w, "height": h}}


def test_spots_are_portrait_slots_inside_the_stage():
    boxes = presenter_spot_boxes()
    assert tuple(boxes) == PRESENTER_SPOTS
    slot = default_placeholder_box(*PRESENTER_SLOT_ASPECT)
    for box in boxes.values():
        assert box.size == slot.size
        assert 0 <= box.position.x and box.position.x + box.size.width <= 1280
        assert 0 <= box.position.y and box.position.y + box.size.height <= 720
    assert boxes["bottom_right"] == slot


def test_spot_coverage_is_the_share_of_the_slot_content_covers():
    ui = {"elements": [_text(900, 300, 380, 420)], "components": []}
    coverage = presenter_spot_coverage(ui)
    assert coverage["bottom_right"] == 1.0
    assert coverage["top_left"] == 0.0 and coverage["middle_left"] == 0.0
    assert 0 < coverage["middle_right"] < 1


def test_slot_goes_to_the_chosen_spot():
    ui = add_presenter_slot({"elements": [], "components": []}, "middle_left")
    assert find_video_placeholder_box(ui) == presenter_spot_boxes()["middle_left"]


def test_slot_without_a_valid_spot_takes_the_quietest_corner():
    ui = {"elements": [_text(700, 300, 580, 420)], "components": []}
    for spot in (None, "centre"):
        placed = add_presenter_slot(ui, spot)
        assert find_video_placeholder_box(placed) == presenter_spot_boxes()["bottom_left"]


def _imported_slide():
    # As the PowerPoint converter marks them: every element decorative, with a
    # full-slide background picture behind the content.
    background = {
        "type": "image", "decorative": True,
        "position": {"x": 0, "y": 0}, "size": {"width": 1280, "height": 720},
    }
    body = {**_text(700, 300, 580, 420), "decorative": True}
    return {"elements": [background, body], "components": []}


def test_imported_slide_coverage_counts_decorative_content_but_not_the_background():
    ui = _imported_slide()
    assert set(presenter_spot_coverage(ui).values()) == {0.0}
    coverage = presenter_spot_coverage(ui, include_decorative=True)
    assert coverage["bottom_right"] == 1.0 and coverage["top_left"] == 0.0


def test_imported_slide_fallback_corner_avoids_its_content():
    placed = add_presenter_slot(_imported_slide())
    assert find_video_placeholder_box(placed) == presenter_spot_boxes()["bottom_left"]
