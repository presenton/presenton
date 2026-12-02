"""PowerPoint features the pptx-to-json converter drops, restored from the PPTX XML."""

import copy

import pytest
from lxml import etree
from pptx import Presentation
from pptx.enum.shapes import MSO_CONNECTOR, MSO_SHAPE
from pptx.util import Emu

from services.pptx_import.fidelity import improve_imported_layouts
from templates.v2.models.layouts import RawSlideLayouts

# The default python-pptx deck is 9144000 EMU wide: with a 960 px canvas, 1 px = 9525 EMU.
WIDTH = 960
A = "{http://schemas.openxmlformats.org/drawingml/2006/main}"


def px(value: float) -> int:
    return Emu(int(value * 9525))


def rect_points(x, y, w, h):
    return [{"x": x, "y": y}, {"x": x + w, "y": y}, {"x": x + w, "y": y + h}, {"x": x, "y": y + h}]


def fill_vector(x, y, w, h, **extra):
    """What the converter emits for a filled shape it does not know: a plain rectangle."""
    return {"type": "vector", "shape": "polygon", "points": rect_points(x, y, w, h), "closed": True,
            "fill": {"color": "#4472C4"}, **extra}


def text(name, x, y, w, h, runs, **extra):
    return {"type": "text", "name": name, "position": {"x": x, "y": y}, "size": {"width": w, "height": h},
            "font": {"size": 18, "color": "#000000"}, "runs": [{"text": t, "font": {"size": 18}} for t in runs],
            "decorative": True, "min_length": 1, "max_length": 50, **extra}


def line(name, points, **extra):
    return {"type": "vector", "name": name, "points": points, "closed": False,
            "stroke": {"color": "#000000", "width": 1}, **extra}


def _ln(shape):
    sp_pr = shape._element.spPr
    ln = sp_pr.find(f"{A}ln")
    if ln is None:
        ln = etree.SubElement(sp_pr, f"{A}ln")
    return ln


def _remove_ln(shape):
    ln = shape._element.spPr.find(f"{A}ln")
    if ln is not None:
        shape._element.spPr.remove(ln)


@pytest.fixture
def deck(tmp_path):
    prs = Presentation()
    slide = prs.slides.add_slide(prs.slide_layouts[6])  # blank
    shapes = slide.shapes

    arrow = shapes.add_shape(MSO_SHAPE.DOWN_ARROW, px(100), px(100), px(40), px(60))
    arrow.name = "Down Arrow 1"
    rounded = shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, px(200), px(100), px(120), px(60))
    rounded.name = "Rounded 2"
    boxed = shapes.add_shape(MSO_SHAPE.RECTANGLE, px(400), px(100), px(200), px(80))
    boxed.name = "Box 3"
    boxed.text_frame.text = "Label"
    _remove_ln(boxed)

    connector = shapes.add_connector(MSO_CONNECTOR.STRAIGHT, px(100), px(300), px(300), px(320))
    connector.name = "Arrow 4"
    etree.SubElement(_ln(connector), f"{A}tailEnd", type="triangle")
    flipped = shapes.add_connector(MSO_CONNECTOR.STRAIGHT, px(500), px(300), px(400), px(320))
    flipped.name = "Arrow 5"
    etree.SubElement(_ln(flipped), f"{A}tailEnd", type="triangle")
    elbow = shapes.add_connector(MSO_CONNECTOR.ELBOW, px(100), px(400), px(300), px(500))
    elbow.name = "Elbow 6"

    symbols = shapes.add_textbox(px(100), px(550), px(400), px(40))
    symbols.name = "Symbols 7"
    paragraph = symbols.text_frame.paragraphs[0]
    paragraph.add_run().text = "Go "
    wing = paragraph.add_run()
    wing.text = " next"
    etree.SubElement(wing._r.get_or_add_rPr(), f"{A}sym", typeface="Wingdings")

    shrunk = shapes.add_textbox(px(600), px(400), px(200), px(100))
    shrunk.name = "Shrunk 8"
    shrunk.text_frame.text = "Long text"
    body_pr = shrunk.text_frame._txBody.bodyPr
    for child in list(body_pr):
        body_pr.remove(child)
    etree.SubElement(body_pr, f"{A}normAutofit", fontScale="80000", lnSpcReduction="10000")

    anchored = shapes.add_shape(MSO_SHAPE.RECTANGLE, px(600), px(550), px(300), px(80))
    anchored.name = "Anchored 9"
    anchored.text_frame.text = "Short"
    anchored.text_frame._txBody.bodyPr.set("anchor", "b")

    path = tmp_path / "deck.pptx"
    prs.save(str(path))
    return str(path)


def layout(*elements, slide_id="slide_1"):
    return [{"id": slide_id, "name": slide_id, "description": "", "elements": list(elements)}]


def improve(deck, *elements, slide_id="slide_1"):
    layouts = layout(*elements, slide_id=slide_id)
    out = improve_imported_layouts(deck, copy.deepcopy(layouts), WIDTH)
    RawSlideLayouts.model_validate({"layouts": out})
    return out[0]["elements"]


def by_name(elements, name):
    return next(e for e in elements if e.get("name") == name)


def bounds(points):
    xs, ys = [p["x"] for p in points], [p["y"] for p in points]
    return min(xs), min(ys), max(xs), max(ys)


def test_down_arrow_gets_its_outline_inside_the_same_box(deck):
    [arrow] = improve(deck, fill_vector(100, 100, 40, 60))
    assert len(arrow["points"]) == 7
    assert bounds(arrow["points"]) == pytest.approx((100, 100, 140, 160), abs=0.01)
    assert {"x": 120.0, "y": 160.0} in arrow["points"]  # the tip, bottom centre


def test_rounded_rectangle_keeps_four_points_and_gets_corner_radii(deck):
    [rounded] = improve(deck, fill_vector(200, 100, 120, 60))
    assert rounded["points"] == rect_points(200, 100, 120, 60)
    assert rounded["corner_radii"] == [pytest.approx(10.0, abs=0.01)] * 4  # 16667 of 60 px


def test_rectangle_is_left_rectangular(deck):
    [box] = improve(deck, fill_vector(400, 100, 200, 80))
    assert box["points"] == rect_points(400, 100, 200, 80)
    assert "corner_radii" not in box


def test_theme_outline_is_added_when_the_shape_only_has_a_style(deck):
    [arrow] = improve(deck, fill_vector(100, 100, 40, 60))
    assert arrow["stroke"]["width"] > 0
    assert arrow["stroke"]["color"].startswith("#")


def test_vector_without_a_matching_shape_is_unchanged(deck):
    element = fill_vector(10, 10, 30, 30)
    assert improve(deck, element) == [element]


def test_shape_text_takes_the_style_font_colour(deck):
    elements = improve(deck, text("Box 3", 400, 100, 200, 80, ["Label"]))
    label = by_name(elements, "Box 3")
    assert label["font"]["color"] == "#FFFFFF"  # fontRef lt1 of the default theme
    assert label["runs"][0]["font"]["color"] == "#FFFFFF"


def test_default_insets_shrink_a_text_box_the_size_of_its_shape(deck):
    label = improve(deck, text("Box 3", 400, 100, 200, 80, ["Label"]))[0]
    assert label["position"] == {"x": 409.6, "y": 104.8}
    assert label["size"] == {"width": 180.8, "height": 70.4}


def test_insets_already_applied_by_the_converter_are_not_applied_again(deck):
    label = improve(deck, text("Box 3", 409.6, 104.8, 180.8, 70.4, ["Label"]))[0]
    assert label["position"] == {"x": 409.6, "y": 104.8}
    assert label["size"] == {"width": 180.8, "height": 70.4}


def test_arrowhead_becomes_the_end_marker(deck):
    [arrow] = improve(deck, line("Arrow 4", [{"x": 100, "y": 300}, {"x": 300, "y": 320}]))
    assert arrow["end_marker"] == "triangle"
    assert "start_marker" not in arrow


def test_arrowhead_follows_the_converter_point_order(deck):
    # Drawn right to left (flipH): the converter starts at the right end.
    [flipped] = improve(deck, line("Arrow 5", [{"x": 500, "y": 300}, {"x": 400, "y": 320}]))
    assert flipped["end_marker"] == "triangle"
    [reversed_] = improve(deck, line("Arrow 5", [{"x": 400, "y": 320}, {"x": 500, "y": 300}]))
    assert reversed_["start_marker"] == "triangle"
    assert "end_marker" not in reversed_


def test_converter_arrowheads_are_kept(deck):
    stroke_marker = {"color": "#000000", "width": 1, "end_marker": {"type": "triangle"}}
    [arrow] = improve(deck, line("Arrow 4", [{"x": 100, "y": 300}, {"x": 300, "y": 320}], stroke=stroke_marker))
    assert "end_marker" not in arrow and "start_marker" not in arrow
    assert arrow["stroke"]["end_marker"] == {"type": "triangle"}


def test_elbow_connector_gets_its_bend(deck):
    [elbow] = improve(deck, line("Elbow 6", [{"x": 100, "y": 400}, {"x": 300, "y": 500}]))
    assert elbow["points"] == [
        {"x": 100.0, "y": 400.0}, {"x": 200.0, "y": 400.0}, {"x": 200.0, "y": 500.0}, {"x": 300.0, "y": 500.0},
    ]


def test_elbow_with_other_ends_is_left_alone(deck):
    element = line("Elbow 6", [{"x": 0, "y": 0}, {"x": 50, "y": 50}])
    [elbow] = improve(deck, element)
    assert elbow["points"] == element["points"]


def test_wingdings_characters_become_unicode(deck):
    elements = improve(deck, text("Symbols 7", 100, 550, 400, 40, ["Go ", " next"]))
    assert [r["text"] for r in elements[0]["runs"]] == ["Go ", "→ next"]


def test_stored_autofit_shrink_scales_the_text(deck):
    element = text("Shrunk 8", 600, 400, 200, 100, ["Long text"])
    element["font"]["line_height"] = 1.0
    [shrunk] = improve(deck, element)
    assert shrunk["font"]["size"] == pytest.approx(14.4)
    assert shrunk["runs"][0]["font"]["size"] == pytest.approx(14.4)
    assert shrunk["font"]["line_height"] == pytest.approx(0.9)
    assert "vertical" not in (shrunk.get("alignment") or {})


def test_bottom_anchor_is_applied_when_the_text_fits(deck):
    [short] = improve(deck, text("Anchored 9", 600, 550, 300, 80, ["Short"]))
    assert short["alignment"]["vertical"] == "bottom"


def test_bottom_anchor_is_skipped_when_the_text_may_overflow(deck):
    long_text = "A rather long sentence that wraps onto many lines " * 4
    [long] = improve(deck, text("Anchored 9", 600, 550, 300, 80, [long_text]))
    assert "vertical" not in (long.get("alignment") or {})


def test_converter_vertical_alignment_is_kept(deck):
    element = text("Anchored 9", 600, 550, 300, 80, ["Short"], alignment={"vertical": "top"})
    assert improve(deck, element)[0]["alignment"] == {"vertical": "top"}


def test_matching_uses_the_converter_canvas_width(deck):
    # The app gives a 4:3 deck a 1280 x 960 canvas (`_preview_dimensions_from_pptx`).
    from templates.fonts_and_slides_preview import _preview_dimensions_from_pptx

    width, _ = _preview_dimensions_from_pptx(deck)
    k = width / WIDTH
    layouts = layout(fill_vector(100 * k, 100 * k, 40 * k, 60 * k), text("Box 3", 400 * k, 100 * k, 200 * k, 80 * k, ["Label"]))
    arrow, label = improve_imported_layouts(deck, layouts, width)[0]["elements"]
    assert len(arrow["points"]) == 7
    assert label["position"] == {"x": pytest.approx(409.6 * k, abs=0.01), "y": pytest.approx(104.8 * k, abs=0.01)}


def test_unknown_slide_and_unreadable_file_leave_layouts_unchanged(deck, tmp_path):
    layouts = layout(fill_vector(100, 100, 40, 60), slide_id="slide_9")
    assert improve_imported_layouts(deck, copy.deepcopy(layouts), WIDTH) == layouts
    broken = tmp_path / "broken.pptx"
    broken.write_bytes(b"not a zip")
    assert improve_imported_layouts(str(broken), copy.deepcopy(layouts), WIDTH) == layouts


def test_input_layouts_are_not_mutated(deck):
    layouts = layout(fill_vector(100, 100, 40, 60), text("Box 3", 400, 100, 200, 80, ["Label"]))
    original = copy.deepcopy(layouts)
    improve_imported_layouts(deck, layouts, WIDTH)
    assert layouts == original
