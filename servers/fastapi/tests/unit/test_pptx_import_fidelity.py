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
    assert shrunk["font"]["line_height"] == pytest.approx(1.2 * 0.9)  # CSS em, then the 10% reduction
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


# ---- Paragraphs, bullets and containers ----------------------------------------------------


def _paragraph(text_frame, first: bool):
    return text_frame.paragraphs[0] if first else text_frame.add_paragraph()


def _ppr(paragraph, **attrs):
    p_pr = paragraph._p.get_or_add_pPr()
    for key, value in attrs.items():
        p_pr.set(key, str(value))
    return p_pr


@pytest.fixture
def para_deck(tmp_path):
    prs = Presentation()
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    shapes = slide.shapes

    box = shapes.add_textbox(px(100), px(100), px(400), px(200))
    box.name = "Para 1"
    frame = box.text_frame
    intro = _paragraph(frame, True)
    intro.add_run().text = "Intro"
    _ppr(intro, algn="l")
    centred = _paragraph(frame, False)
    p_pr = _ppr(centred, algn="ctr")
    spc = etree.SubElement(p_pr, f"{A}spcBef")
    etree.SubElement(spc, f"{A}spcPts", val="1200")
    centred.add_run().text = "Centred"
    etree.SubElement(centred._p, f"{A}br")
    tail = etree.SubElement(centred._p, f"{A}r")
    etree.SubElement(tail, f"{A}t").text = "soft"

    bullets = shapes.add_textbox(px(100), px(350), px(400), px(150))
    bullets.name = "Bullets 2"
    frame = bullets.text_frame
    for index, text in enumerate(["first", "second"]):
        paragraph = _paragraph(frame, index == 0)
        p_pr = _ppr(paragraph, marL=342900, indent=-342900)
        etree.SubElement(p_pr, f"{A}buFont", typeface="Wingdings")
        etree.SubElement(p_pr, f"{A}buChar", char="q")
        paragraph.add_run().text = text
    numbered = _paragraph(frame, False)
    p_pr = _ppr(numbered)
    etree.SubElement(p_pr, f"{A}buAutoNum", type="alphaLcParenR", startAt="2")
    numbered.add_run().text = "third"

    card = shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, px(600), px(100), px(200), px(100))
    card.name = "Card 3"
    card.text_frame.text = "Card"
    card.text_frame._txBody.bodyPr.set("anchor", "ctr")

    path = tmp_path / "para.pptx"
    prs.save(str(path))
    return str(path)


def test_paragraph_alignment_spacing_and_soft_breaks(para_deck):
    [para] = improve(para_deck, text("Para 1", 100, 100, 400, 200, ["Intro\nCentred\nsoft"]))
    assert "".join(r["text"] for r in para["runs"]) == "Intro\nCentred\nsoft"
    assert para["paragraphs"] == [
        {"alignment": "left"},
        {"alignment": "center", "space_before": 16.0},
        {"continues": True},
    ]


def test_bullets_replace_the_converter_prefix(para_deck):
    element = text("Bullets 2", 100, 350, 400, 150, ["q first\nq second\na) third"])
    [bullets] = improve(para_deck, element)
    assert "".join(r["text"] for r in bullets["runs"]) == "first\nsecond\nthird"
    first, second, third = bullets["paragraphs"]
    assert first["bullet"] == {"char": "❑"}
    assert first["indent"] == 36.0 and first["first_line"] == -36.0
    assert second == first
    assert third["bullet"] == {"number": "alpha-lower-period", "start_at": 2}


def test_text_that_does_not_line_up_is_left_alone(para_deck):
    element = text("Para 1", 100, 100, 400, 200, ["Something else entirely"])
    [para] = improve(para_deck, element)
    assert "paragraphs" not in para
    assert para["runs"][0]["text"] == "Something else entirely"


def test_plain_paragraphs_are_not_stored(deck):
    [label] = improve(deck, text("Box 3", 400, 100, 200, 80, ["Label"]))
    assert "paragraphs" not in label


def test_rectangle_with_its_text_becomes_one_container(para_deck):
    elements = improve(
        para_deck,
        fill_vector(600, 100, 200, 100),
        text("Card 3", 600, 100, 200, 100, ["Card"]),
    )
    assert len(elements) == 1
    card = elements[0]
    assert card["type"] == "container"
    assert card["position"] == {"x": 600.0, "y": 100.0}
    assert card["size"] == {"width": 200.0, "height": 100.0}
    assert card["padding"] == {"top": 4.8, "right": 9.6, "bottom": 4.8, "left": 9.6}
    assert card["alignment"]["vertical"] == "middle"
    assert card["border_radius"]["tl"] == pytest.approx(16.67, abs=0.01)
    assert card["fill"] == {"color": "#4472C4"}
    child = card["child"]
    assert child["type"] == "text" and child["name"] == "Card 3"
    assert "position" not in child
    # The content box: the export renderer needs a size to wrap the text.
    assert child["size"] == {"width": 180.8, "height": 90.4}
    assert child["alignment"]["vertical"] == "middle"


def test_shape_and_text_that_are_not_adjacent_stay_separate(para_deck):
    elements = improve(
        para_deck,
        fill_vector(600, 100, 200, 100),
        fill_vector(10, 10, 30, 30),
        text("Card 3", 600, 100, 200, 100, ["Card"]),
    )
    assert [e["type"] for e in elements] == ["vector", "vector", "text"]


def test_arrows_keep_shape_and_text_separate(deck):
    elements = improve(deck, fill_vector(100, 100, 40, 60), text("Down Arrow 1", 100, 100, 40, 60, ["x"]))
    assert [e["type"] for e in elements] == ["vector", "text"]


def test_fit_scales_paragraph_lengths_but_not_bullet_size():
    from services.pptx_import.fit import fit_slide_to_stage

    element = text("T", 0, 0, 100, 50, ["a"])
    element["paragraphs"] = [{"indent": 20, "first_line": -20, "space_before": 10, "space_after": 4,
                              "bullet": {"char": "•", "size": 0.8}}]
    [_, fitted] = fit_slide_to_stage([element], 2560, 1440)
    assert fitted["paragraphs"][0] == {"indent": 10.0, "first_line": -10.0, "space_before": 5.0,
                                       "space_after": 2.0, "bullet": {"char": "•", "size": 0.8}}


def test_presenter_corner_sees_merged_card_text():
    from services.slide_video_service import content_element_boxes

    card = {"type": "container", "position": {"x": 1000, "y": 560}, "size": {"width": 240, "height": 120},
            "child": {"type": "text", "runs": [{"text": "Card"}], "decorative": True,
                      "size": {"width": 220, "height": 110}}}
    ui = {"components": [{"id": "all", "position": {"x": 0, "y": 0}, "elements": [card]}]}
    [(_, box)] = content_element_boxes(ui, include_decorative=True)
    assert (box.position.x, box.position.y, box.size.width) == (1000, 560, 220)


# ---- Leading empty paragraphs, line spacing, inherited placeholder positions -----------------


@pytest.fixture
def spaced_deck(tmp_path):
    prs = Presentation()
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    box = slide.shapes.add_textbox(px(100), px(100), px(400), px(300))
    box.name = "Spaced 1"
    frame = box.text_frame
    for index in range(2):  # empty lines that leave room for a picture above the text
        _paragraph(frame, index == 0)
    first = _paragraph(frame, False)
    first.add_run().text = "Under the picture"
    path = tmp_path / "spaced.pptx"
    prs.save(str(path))
    return str(path)


def test_leading_empty_paragraphs_the_converter_drops_come_back(spaced_deck):
    element = text("Spaced 1", 100, 100, 400, 300, ["Under the picture"])
    element["alignment"] = {"horizontal": "justify"}
    element["runs"][0]["font"] = {"size": 24, "family": "Century Gothic"}
    [spaced] = improve(spaced_deck, element)
    assert "".join(r["text"] for r in spaced["runs"]) == "\n\nUnder the picture"
    # The empty lines keep the text's own size: the element font alone would be 18.
    assert spaced["runs"][0]["font"] == {"size": 24, "family": "Century Gothic"}
    assert len(spaced["paragraphs"]) == 3


def test_line_spacing_becomes_a_css_line_height(para_deck):
    # PowerPoint's spcPct is a share of single spacing (about 1.2 em); CSS line-height is in em.
    shared = {"size": 18, "line_height": 0.95}
    element = text("Para 1", 100, 100, 400, 200, ["Intro\nCentred\nsoft"])
    element["font"]["line_height"] = 0.85
    element["runs"][0]["font"] = shared
    unmatched = text("Not in the deck", 0, 0, 50, 50, ["x"])
    unmatched["font"]["line_height"] = 1.5
    para, other = improve(para_deck, element, unmatched)
    assert para["font"]["line_height"] == pytest.approx(1.02)
    # Runs split into lines share a font dict: each is converted once.
    assert [r["font"]["line_height"] for r in para["runs"]] == [pytest.approx(1.14)] * len(para["runs"])
    assert other["font"]["line_height"] == pytest.approx(1.8)
    assert "line_height" not in other["runs"][0]["font"]


def test_placeholder_without_its_own_position_gets_the_inherited_one(tmp_path):
    from services.pptx_import.fidelity import with_placeholder_positions

    prs = Presentation()
    slide = prs.slides.add_slide(prs.slide_layouts[1])  # Title and Content
    title, body = slide.placeholders[0], slide.placeholders[1]
    title.text_frame.text = "Title"
    body.text_frame.text = "Body text"
    for shape in (title, body):
        assert shape._element.spPr.find(f"{A}xfrm") is None
    source = tmp_path / "ph.pptx"
    prs.save(str(source))

    target = tmp_path / "ph-positioned.pptx"
    assert with_placeholder_positions(str(source), str(target)) is True
    patched = Presentation(str(target)).slides[0]
    layout_body = prs.slide_layouts[1].placeholders[1]
    body_xfrm = patched.placeholders[1]._element.spPr.find(f"{A}xfrm")
    assert body_xfrm is not None
    assert (patched.placeholders[1].left, patched.placeholders[1].top) == (layout_body.left, layout_body.top)
    assert (patched.placeholders[1].width, patched.placeholders[1].height) == (layout_body.width, layout_body.height)
    assert patched.placeholders[1].text_frame.text == "Body text"


def test_picture_placeholder_without_its_own_position_gets_the_inherited_one(tmp_path):
    from PIL import Image

    from services.pptx_import.fidelity import with_placeholder_positions

    image = tmp_path / "photo.png"
    Image.new("RGB", (40, 30), "red").save(image)
    prs = Presentation()
    layout = prs.slide_layouts[8]  # Picture with Caption
    slide = prs.slides.add_slide(layout)
    picture = slide.placeholders[1].insert_picture(str(image))
    assert picture._element.spPr.find(f"{A}xfrm") is None
    source = tmp_path / "pic.pptx"
    prs.save(str(source))

    target = tmp_path / "pic-positioned.pptx"
    assert with_placeholder_positions(str(source), str(target)) is True
    patched = Presentation(str(target)).slides[0].placeholders[1]
    assert patched._element.spPr.find(f"{A}xfrm") is not None
    layout_picture = layout.placeholders[1]
    assert (patched.left, patched.top, patched.width, patched.height) == (
        layout_picture.left,
        layout_picture.top,
        layout_picture.width,
        layout_picture.height,
    )


def test_deck_without_unpositioned_placeholders_is_not_copied(deck, tmp_path):
    from services.pptx_import.fidelity import with_placeholder_positions

    target = tmp_path / "copy.pptx"
    assert with_placeholder_positions(deck, str(target)) is False
    assert not target.exists()


def test_import_falls_back_to_the_original_when_the_positioned_copy_fails(tmp_path, monkeypatch):
    import asyncio

    from services.pptx_import import service

    prs = Presentation()
    slide = prs.slides.add_slide(prs.slide_layouts[1])
    slide.placeholders[1].text_frame.text = "Body text"
    source = tmp_path / "ph.pptx"
    prs.save(str(source))
    converted = []

    async def fake_convert(path):
        converted.append(path)
        if path != str(source):
            raise RuntimeError("converter rejected the copy")
        return [{"id": "slide_1"}]

    monkeypatch.setattr(service, "_converted_layouts", fake_convert)
    layouts = asyncio.run(service._converted_layouts_with_placeholders(str(source)))
    assert layouts == [{"id": "slide_1"}]
    assert converted[-1] == str(source) and len(converted) == 2
    assert sorted(p.name for p in tmp_path.iterdir()) == ["ph.pptx"]


def test_element_font_size_does_not_hold_up_smaller_lines(deck):
    # In HTML the element font size is every line's minimum height (the strut): a 52 px title
    # with 26 px wrapped lines would space those lines 52 px apart.
    element = text("Box 3", 400, 100, 200, 80, [])
    element["font"] = {"size": 52, "color": "#000000"}
    element["runs"] = [
        {"text": "Big", "font": {"size": 52}},
        {"text": "\n", "font": {}},
        {"text": "small wrapped text", "font": {"size": 26, "bold": True}},
    ]
    [fixed] = improve(deck, element)
    assert fixed["font"]["size"] == 26
    assert [r["font"].get("size") for r in fixed["runs"]] == [52, None, 26]


def test_element_font_size_stays_when_a_run_relies_on_it(deck):
    element = text("Box 3", 400, 100, 200, 80, [])
    element["font"] = {"size": 52, "color": "#000000"}
    element["runs"] = [{"text": "Big", "font": {"size": 52}}, {"text": " default", "font": {}}]
    [fixed] = improve(deck, element)
    assert fixed["font"]["size"] == 52
