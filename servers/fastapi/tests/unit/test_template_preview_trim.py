import logging
import re
import zipfile

import pytest
from fastapi import HTTPException
from pptx import Presentation

from templates.fonts_and_slides_preview import (
    MAX_TEMPLATE_PREVIEW_SLIDES,
    _trim_pptx_to_max_slides,
)

LOGGER = logging.getLogger(__name__)
PRESENTATION_PART = "ppt/presentation.xml"
PRESENTATION_RELS_PART = "ppt/_rels/presentation.xml.rels"
CONTENT_TYPES_PART = "[Content_Types].xml"
RELATIONSHIPS_NS = "http://schemas.openxmlformats.org/package/2006/relationships"
CONTENT_TYPES_NS = "http://schemas.openxmlformats.org/package/2006/content-types"


def _write_slide_deck(pptx_path, slide_count):
    presentation = Presentation()
    blank_layout = presentation.slide_layouts[6]
    for _ in range(slide_count):
        presentation.slides.add_slide(blank_layout)
    presentation.save(str(pptx_path))
    return pptx_path


def _read_part(pptx_path, part_name):
    with zipfile.ZipFile(pptx_path) as archive:
        return archive.read(part_name)


def _part_names(pptx_path):
    with zipfile.ZipFile(pptx_path) as archive:
        return set(archive.namelist())


def _trim(pptx_path, temp_dir, max_slides):
    return _trim_pptx_to_max_slides(
        str(pptx_path), max_slides, str(temp_dir), LOGGER
    )


def test_trim_keeps_opc_namespace_prefixes_and_drops_extra_slides(tmp_path):
    source_path = _write_slide_deck(tmp_path / "deck.pptx", 53)
    trimmed_path = _trim(source_path, tmp_path, MAX_TEMPLATE_PREVIEW_SLIDES)

    assert trimmed_path != str(source_path)

    presentation_xml = _read_part(trimmed_path, PRESENTATION_PART)
    assert presentation_xml.startswith(b"<?xml version=")
    assert b"standalone='yes'" in presentation_xml.split(b"?>")[0]
    slide_id_entries = re.findall(rb"<p:sldId[\s/>]", presentation_xml)
    assert len(slide_id_entries) == MAX_TEMPLATE_PREVIEW_SLIDES
    assert (
        b'xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main"'
        in presentation_xml
    )
    assert b"ns0:" not in presentation_xml

    presentation_rels = _read_part(trimmed_path, PRESENTATION_RELS_PART)
    assert presentation_rels.startswith(b"<?xml version=")
    assert f'xmlns="{RELATIONSHIPS_NS}"'.encode() in presentation_rels
    assert b"ns0:" not in presentation_rels
    slide_relationships = re.findall(
        rb'<Relationship [^>]*Type="[^"]*/slide"[^>]*/>', presentation_rels
    )
    assert len(slide_relationships) == MAX_TEMPLATE_PREVIEW_SLIDES

    content_types = _read_part(trimmed_path, CONTENT_TYPES_PART)
    assert content_types.startswith(b"<?xml version=")
    assert f'xmlns="{CONTENT_TYPES_NS}"'.encode() in content_types
    assert b"ns0:" not in content_types
    assert b'PartName="/ppt/slides/slide51.xml"' not in content_types

    names = _part_names(trimmed_path)
    assert "ppt/slides/slide50.xml" in names
    assert "ppt/slides/slide51.xml" not in names
    assert "ppt/slides/slide53.xml" not in names
    assert "ppt/slides/_rels/slide51.xml.rels" not in names
    assert "ppt/slides/_rels/slide53.xml.rels" not in names

    assert _read_part(trimmed_path, "ppt/slides/slide1.xml") == _read_part(
        source_path, "ppt/slides/slide1.xml"
    )
    assert len(Presentation(str(trimmed_path)).slides) == MAX_TEMPLATE_PREVIEW_SLIDES


@pytest.mark.parametrize("slide_count", [1, MAX_TEMPLATE_PREVIEW_SLIDES])
def test_trim_returns_original_path_when_within_cap(tmp_path, slide_count):
    source_path = _write_slide_deck(tmp_path / "deck.pptx", slide_count)

    assert _trim(source_path, tmp_path, MAX_TEMPLATE_PREVIEW_SLIDES) == str(source_path)


@pytest.mark.parametrize(
    ("broken_part", "broken_content"),
    [
        (PRESENTATION_PART, b"<p:presentation"),
        (PRESENTATION_RELS_PART, b"<Relationships"),
    ],
)
def test_trim_raises_bad_request_for_unparsable_parts(
    tmp_path, broken_part, broken_content
):
    parts = {
        PRESENTATION_PART: b'<p:presentation xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main"/>',
        PRESENTATION_RELS_PART: b"<Relationships/>",
        broken_part: broken_content,
    }
    source_path = tmp_path / "broken.pptx"
    with zipfile.ZipFile(source_path, "w") as archive:
        archive.writestr(CONTENT_TYPES_PART, "<Types/>")
        for part_name, part_content in parts.items():
            archive.writestr(part_name, part_content)

    with pytest.raises(HTTPException) as exc:
        _trim(source_path, tmp_path, MAX_TEMPLATE_PREVIEW_SLIDES)

    assert exc.value.status_code == 400
