"""Template preview fonts must not be base64 encoded slide after slide."""

import logging
import os

import pytest

from templates import fonts_and_slides_preview
from templates.fonts_and_slides_preview import (
    PREVIEW_INLINE_FONT_MAX_BYTES,
    _font_face_css_for_local_fonts,
    _preview_font_css_and_inline_fonts,
    _preview_http_url_for_app_data_url,
)
from templates.pptx_font_utils import FontDetail


def _patch_font_details(monkeypatch, *, family_name, full_name=None, **details):
    def fake_get_font_details(path):
        return FontDetail(
            file=str(path),
            size_bytes=os.path.getsize(path),
            family_name=family_name,
            full_name=full_name,
            subfamily_name=details.get("subfamily_name", "Regular"),
            postscript_name=details.get("postscript_name"),
            weight_class=details.get("weight_class", 400),
        )

    monkeypatch.setattr(
        fonts_and_slides_preview, "get_font_details", fake_get_font_details
    )


def test_local_font_css_serves_app_data_fonts_by_http_url(monkeypatch, tmp_path):
    monkeypatch.setenv("APP_DATA_DIRECTORY", str(tmp_path))
    monkeypatch.setenv("FAST_API_INTERNAL_URL", "http://127.0.0.1:8000")

    fonts_dir = tmp_path / "fonts"
    fonts_dir.mkdir()
    font_path = fonts_dir / "Deck-Regular.otf"
    font_path.write_bytes(b"font")
    _patch_font_details(monkeypatch, family_name="Deck", full_name="Deck Regular")

    css = _font_face_css_for_local_fonts([str(font_path)])

    assert 'url("http://127.0.0.1:8000/app_data/fonts/Deck-Regular.otf")' in css
    assert "file:" not in css
    assert "data:" not in css


def test_local_font_css_uses_configured_internal_base_url(monkeypatch, tmp_path):
    monkeypatch.setenv("APP_DATA_DIRECTORY", str(tmp_path))
    monkeypatch.setenv("FAST_API_INTERNAL_URL", "http://127.0.0.1:5005/")

    font_path = tmp_path / "Deck.otf"
    font_path.write_bytes(b"font")
    _patch_font_details(monkeypatch, family_name="Deck")

    css = _font_face_css_for_local_fonts([str(font_path)])

    assert 'url("http://127.0.0.1:5005/app_data/Deck.otf")' in css
    assert "file:" not in css


def test_local_font_css_falls_back_to_loopback_fastapi_url(monkeypatch, tmp_path):
    monkeypatch.setenv("APP_DATA_DIRECTORY", str(tmp_path))
    monkeypatch.delenv("FAST_API_INTERNAL_URL", raising=False)

    font_path = tmp_path / "Deck.otf"
    font_path.write_bytes(b"font")
    _patch_font_details(monkeypatch, family_name="Deck")

    css = _font_face_css_for_local_fonts([str(font_path)])

    assert 'url("http://127.0.0.1:8000/app_data/Deck.otf")' in css


def test_oversized_font_without_http_url_is_skipped(monkeypatch, tmp_path, caplog):
    monkeypatch.delenv("APP_DATA_DIRECTORY", raising=False)
    monkeypatch.delenv("FAST_API_INTERNAL_URL", raising=False)

    font_path = tmp_path / "Huge.ttf"
    font_path.write_bytes(b"\0" * (PREVIEW_INLINE_FONT_MAX_BYTES + 1))
    _patch_font_details(monkeypatch, family_name="Huge")

    with caplog.at_level(logging.WARNING):
        css = _font_face_css_for_local_fonts([str(font_path)])

    assert css == ""
    assert "data:" not in css
    assert "file:" not in css
    assert any(
        "Huge.ttf" in record.getMessage() and "inline limit" in record.getMessage()
        for record in caplog.records
    )


def test_preview_font_url_css_covers_local_duplicate(monkeypatch, tmp_path):
    monkeypatch.setenv("APP_DATA_DIRECTORY", str(tmp_path))
    monkeypatch.delenv("FAST_API_INTERNAL_URL", raising=False)

    fonts_dir = tmp_path / "fonts"
    fonts_dir.mkdir()
    font_path = fonts_dir / "Khand-Regular.ttf"
    font_path.write_bytes(b"font")
    _patch_font_details(
        monkeypatch,
        family_name="Khand",
        full_name="Khand",
        postscript_name="Khand-Regular",
    )
    monkeypatch.setattr(
        fonts_and_slides_preview,
        "resolve_app_path_to_filesystem",
        lambda url: str(font_path) if url.startswith("/app_data/fonts/") else None,
    )

    url_css, covered_families, inline_fonts = _preview_font_css_and_inline_fonts(
        {"Khand": "/app_data/fonts/Khand-Regular.ttf"}
    )

    assert 'url("http://127.0.0.1:8000/app_data/fonts/Khand-Regular.ttf")' in url_css
    assert "file:" not in url_css
    assert "data:" not in url_css
    assert inline_fonts == {}
    assert "khand" in covered_families

    local_css = _font_face_css_for_local_fonts([str(font_path)], covered_families)

    assert local_css == ""


def test_app_data_http_url_rejects_sibling_directory(monkeypatch, tmp_path):
    app_data = tmp_path / "app_data"
    app_data.mkdir()
    sibling = tmp_path / "app_data-other"
    sibling.mkdir()
    font_path = sibling / "Leak.ttf"
    font_path.write_bytes(b"font")
    monkeypatch.setenv("APP_DATA_DIRECTORY", str(app_data))
    _patch_font_details(monkeypatch, family_name="Leak")

    css = _font_face_css_for_local_fonts([str(font_path)])

    assert "http://127.0.0.1:8000/app_data" not in css
    assert f'url("{font_path.resolve().as_uri()}")' in css


@pytest.mark.parametrize(
    "font_url",
    [
        "http://panel:5001/app_data/fonts/big.otf",
        "https://presenton.example/app_data/fonts/big.otf",
    ],
)
def test_absolute_app_data_font_url_is_served_from_internal_url(
    monkeypatch, tmp_path, caplog, font_url
):
    monkeypatch.setenv("APP_DATA_DIRECTORY", str(tmp_path))
    monkeypatch.setenv("FAST_API_INTERNAL_URL", "http://127.0.0.1:8000")
    fonts_dir = tmp_path / "fonts"
    fonts_dir.mkdir()
    big_font = fonts_dir / "big.otf"
    big_font.write_bytes(b"\0" * (PREVIEW_INLINE_FONT_MAX_BYTES + 1))

    with caplog.at_level(logging.WARNING):
        url_css, covered_families, inline_fonts = _preview_font_css_and_inline_fonts(
            {"Big": font_url}
        )

    assert 'url("http://127.0.0.1:8000/app_data/fonts/big.otf")' in url_css
    assert "data:" not in url_css
    assert inline_fonts == {}
    assert "big" in covered_families
    assert not any("inline limit" in record.getMessage() for record in caplog.records)


def test_external_font_url_is_left_untouched():
    assert (
        _preview_http_url_for_app_data_url("https://fonts.gstatic.com/s/x/x.woff2")
        is None
    )


def test_inline_font_url_is_left_untouched():
    assert _preview_http_url_for_app_data_url("data:font/ttf;base64,AAAA") is None
    assert _preview_http_url_for_app_data_url("blob:https://panel/1234") is None


def test_small_temp_font_without_http_mapping_still_uses_inline_source(
    monkeypatch, tmp_path
):
    monkeypatch.delenv("APP_DATA_DIRECTORY", raising=False)

    temp_dir = tmp_path / "template-uploads"
    temp_dir.mkdir()
    font_path = temp_dir / "Temp.ttf"
    font_path.write_bytes(b"font")
    _patch_font_details(monkeypatch, family_name="Temp")

    css = _font_face_css_for_local_fonts([str(font_path)])

    assert f'url("{font_path.resolve().as_uri()}")' in css
    assert 'font-family: "Temp";' in css
    assert "data:" not in css


def test_oversized_preview_font_url_is_not_inlined(monkeypatch, tmp_path, caplog):
    monkeypatch.delenv("APP_DATA_DIRECTORY", raising=False)

    font_path = tmp_path / "Big.ttf"
    font_path.write_bytes(b"\0" * (PREVIEW_INLINE_FONT_MAX_BYTES + 1))
    monkeypatch.setattr(
        fonts_and_slides_preview,
        "resolve_app_path_to_filesystem",
        lambda _url: str(font_path),
    )

    with caplog.at_level(logging.WARNING):
        url_css, _covered_families, inline_fonts = _preview_font_css_and_inline_fonts(
            {"Big": "/static/vendor/fonts/Big.ttf"}
        )

    assert url_css == ""
    assert inline_fonts == {}
    assert any("inline limit" in record.getMessage() for record in caplog.records)
