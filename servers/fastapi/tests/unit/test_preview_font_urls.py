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
    _preview_inline_font_face_coverage,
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


def test_electron_mode_serves_app_data_fonts_by_http_url(
    monkeypatch, tmp_path, caplog
):
    monkeypatch.setenv("APP_DATA_DIRECTORY", str(tmp_path))
    monkeypatch.setenv("FAST_API_INTERNAL_URL", "http://127.0.0.1:8000")
    monkeypatch.setenv("NEXT_PUBLIC_URL", "http://127.0.0.1:40001")

    fonts_dir = tmp_path / "fonts"
    fonts_dir.mkdir()
    font_path = fonts_dir / "Huge.ttf"
    font_path.write_bytes(b"\0" * (PREVIEW_INLINE_FONT_MAX_BYTES + 1))
    _patch_font_details(monkeypatch, family_name="Huge")

    with caplog.at_level(logging.WARNING):
        css = _font_face_css_for_local_fonts([str(font_path)])

    assert 'url("http://127.0.0.1:8000/app_data/fonts/Huge.ttf")' in css
    assert "data:" not in css
    assert not any("inline limit" in record.getMessage() for record in caplog.records)


def test_template_font_css_serves_shared_template_fonts_by_http_url(
    monkeypatch, tmp_path
):
    monkeypatch.setenv("APP_DATA_DIRECTORY", str(tmp_path))
    monkeypatch.setenv("FAST_API_INTERNAL_URL", "http://127.0.0.1:8000")

    template_fonts = tmp_path / "templates" / "general" / "static"
    template_fonts.mkdir(parents=True)
    font_path = template_fonts / "Inter.ttf"
    font_path.write_bytes(b"font")
    _patch_font_details(monkeypatch, family_name="Inter")

    css = _font_face_css_for_local_fonts([str(font_path)])

    assert (
        'url("http://127.0.0.1:8000/app_data/templates/general/static/Inter.ttf")'
        in css
    )


def test_owner_scoped_app_data_font_is_not_served_by_http_url(monkeypatch, tmp_path):
    app_data = tmp_path / "app_data"
    uploads = app_data / "uploads" / "users" / "owner"
    uploads.mkdir(parents=True)
    font_path = uploads / "Deck.ttf"
    font_path.write_bytes(b"font")
    monkeypatch.setenv("APP_DATA_DIRECTORY", str(app_data))
    monkeypatch.setenv("FAST_API_INTERNAL_URL", "http://127.0.0.1:8000")
    _patch_font_details(monkeypatch, family_name="Deck")

    css = _font_face_css_for_local_fonts([str(font_path)])

    assert "http://127.0.0.1:8000/app_data" not in css
    assert f'url("{font_path.resolve().as_uri()}")' in css


def test_local_font_css_uses_configured_internal_base_url(monkeypatch, tmp_path):
    monkeypatch.setenv("APP_DATA_DIRECTORY", str(tmp_path))
    monkeypatch.setenv("FAST_API_INTERNAL_URL", "http://127.0.0.1:5005/")

    fonts_dir = tmp_path / "fonts"
    fonts_dir.mkdir()
    font_path = fonts_dir / "Deck.otf"
    font_path.write_bytes(b"font")
    _patch_font_details(monkeypatch, family_name="Deck")

    css = _font_face_css_for_local_fonts([str(font_path)])

    assert 'url("http://127.0.0.1:5005/app_data/fonts/Deck.otf")' in css
    assert "file:" not in css


def test_local_font_css_falls_back_to_loopback_fastapi_url(monkeypatch, tmp_path):
    monkeypatch.setenv("APP_DATA_DIRECTORY", str(tmp_path))
    monkeypatch.delenv("FAST_API_INTERNAL_URL", raising=False)

    fonts_dir = tmp_path / "fonts"
    fonts_dir.mkdir()
    font_path = fonts_dir / "Deck.otf"
    font_path.write_bytes(b"font")
    _patch_font_details(monkeypatch, family_name="Deck")

    css = _font_face_css_for_local_fonts([str(font_path)])

    assert 'url("http://127.0.0.1:8000/app_data/fonts/Deck.otf")' in css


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

    url_css, covered_font_faces, inline_fonts = _preview_font_css_and_inline_fonts(
        {"Khand": "/app_data/fonts/Khand-Regular.ttf"}
    )

    assert 'url("http://127.0.0.1:8000/app_data/fonts/Khand-Regular.ttf")' in url_css
    assert "file:" not in url_css
    assert "data:" not in url_css
    assert inline_fonts == {}
    assert ("khand", 400, "normal") in covered_font_faces

    local_css = _font_face_css_for_local_fonts([str(font_path)], covered_font_faces)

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
        (
            url_css,
            covered_font_faces,
            inline_fonts,
        ) = _preview_font_css_and_inline_fonts({"Big": font_url})

    assert 'url("http://127.0.0.1:8000/app_data/fonts/big.otf")' in url_css
    assert "data:" not in url_css
    assert inline_fonts == {}
    assert ("big", 400, "normal") in covered_font_faces
    assert not any("inline limit" in record.getMessage() for record in caplog.records)


def test_external_font_url_is_left_untouched():
    assert (
        _preview_http_url_for_app_data_url("https://fonts.gstatic.com/s/x/x.woff2")
        is None
    )


@pytest.mark.parametrize(
    "family,expected",
    [
        ("Arial", {("arial", 400, "normal")}),
        (
            "Arial Bold",
            {("arial bold", None, "normal"), ("arial", 700, "normal")},
        ),
        (
            "Arial Bold Italic",
            {
                ("arial bold italic", None, "italic"),
                ("arial", 700, "italic"),
                ("arial bold", None, "italic"),
            },
        ),
    ],
)
def test_inline_preview_font_face_coverage(family, expected):
    assert _preview_inline_font_face_coverage(family) == expected


def test_inline_preview_font_coverage_keeps_other_variants(monkeypatch, tmp_path):
    monkeypatch.delenv("APP_DATA_DIRECTORY", raising=False)
    regular_font = tmp_path / "Arial.ttf"
    bold_font = tmp_path / "Arial Bold.ttf"
    for font_file in (regular_font, bold_font):
        font_file.write_bytes(b"font")
    monkeypatch.setattr(
        fonts_and_slides_preview,
        "resolve_app_path_to_filesystem",
        lambda url: str(regular_font) if url == "/vendor/fonts/arial.ttf" else None,
    )

    def fake_get_font_details(path):
        bold = "Bold" in os.path.basename(str(path))
        return FontDetail(
            file=str(path),
            size_bytes=os.path.getsize(path),
            family_name="Arial",
            full_name="Arial Bold" if bold else "Arial",
            subfamily_name="Bold" if bold else "Regular",
            postscript_name=None,
            weight_class=700 if bold else 400,
        )

    monkeypatch.setattr(
        fonts_and_slides_preview, "get_font_details", fake_get_font_details
    )

    _, covered_font_faces, inline_fonts = _preview_font_css_and_inline_fonts(
        {"Arial": "/vendor/fonts/arial.ttf"}
    )

    assert inline_fonts == {"Arial": "/vendor/fonts/arial.ttf"}
    local_css = _font_face_css_for_local_fonts(
        [str(regular_font), str(bold_font)], covered_font_faces
    )
    assert 'font-family: "Arial";' in local_css
    assert "font-weight: 700;" in local_css
    assert "font-weight: 400;" not in local_css


def test_app_data_http_url_follows_symlinked_font_root(monkeypatch, tmp_path):
    app_data = tmp_path / "app_data"
    app_data.mkdir()
    volume = tmp_path / "fonts-volume"
    volume.mkdir()
    (app_data / "fonts").symlink_to(volume, target_is_directory=True)
    font_path = volume / "Deck.otf"
    font_path.write_bytes(b"font")
    monkeypatch.setenv("APP_DATA_DIRECTORY", str(app_data))
    monkeypatch.setenv("FAST_API_INTERNAL_URL", "http://127.0.0.1:8000")
    _patch_font_details(monkeypatch, family_name="Deck")

    for path in (app_data / "fonts" / "Deck.otf", font_path):
        css = _font_face_css_for_local_fonts([str(path)])
        assert 'url("http://127.0.0.1:8000/app_data/fonts/Deck.otf")' in css


@pytest.mark.parametrize(
    "font_url",
    [
        "/app_data/fonts/Deck.otf",
        "http://127.0.0.1:8000/app_data/fonts/Deck.otf",
        "/app_data/templates/general/static/Inter.ttf",
        "https://presenton.example/app_data/templates/general/static/Inter.ttf",
    ],
)
def test_shared_app_data_font_urls_are_served_by_internal_url(
    monkeypatch, font_url
):
    monkeypatch.setenv("FAST_API_INTERNAL_URL", "http://127.0.0.1:8000")
    tail = font_url.split("/app_data/", 1)[1]

    assert _preview_http_url_for_app_data_url(font_url) == (
        f"http://127.0.0.1:8000/app_data/{tail}"
    )


@pytest.mark.parametrize(
    "font_url",
    [
        "/app_data/Deck.otf",
        "/app_data/uploads/Deck.otf",
        "/app_data/images/Deck.otf",
        "/app_data/templates/general/static/thumbnail.png",
        "/app_data/fonts/../uploads/Deck.otf",
        "/app_data/fonts/%252e%252e/uploads/Deck.otf",
        "http://127.0.0.1:8000/app_data/uploads/Deck.otf",
    ],
)
def test_only_shared_font_roots_are_served_by_internal_url(font_url):
    assert _preview_http_url_for_app_data_url(font_url) is None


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
        url_css, _covered_font_faces, inline_fonts = (
            _preview_font_css_and_inline_fonts({"Big": "/static/vendor/fonts/Big.ttf"})
        )

    assert url_css == ""
    assert inline_fonts == {}
    assert any("inline limit" in record.getMessage() for record in caplog.records)
