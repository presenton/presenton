import asyncio
import json
from unittest.mock import MagicMock, patch

import pytest
from fastapi import HTTPException
from PIL import Image

from api.v1.ppt.endpoints.files import decompose_files
from services.document_conversion_service import (
    DocumentConversionError,
    DocumentConversionService,
)
from services.documents_loader import (
    DocumentsLoader,
    _unwrap_liteparse_json_line_if_stored,
    clean_extracted_document_text,
)
from services.liteparse_service import LiteParseError
from services.temp_file_service import TEMP_FILE_SERVICE

# Same bytes as the QA fixture qa-assist/fixtures/docs/corrupt.pdf: a PDF
# header followed by text, with no objects, xref or trailer.
CORRUPT_PDF_BYTES = b"%PDF-1.4\nthis is not really a pdf\n"


def test_unwrap_liteparse_json_line_extracts_text_field():
    inner_text = "Title\n\nBody with \"quotes\""
    payload = json.dumps({"ok": True, "filePath": "/tmp/test.pdf", "text": inner_text})

    assert _unwrap_liteparse_json_line_if_stored(payload) == inner_text
    assert _unwrap_liteparse_json_line_if_stored(f"  {payload}") == inner_text


def test_unwrap_liteparse_json_line_leaves_non_json_text():
    plain_text = "Not JSON, should stay as-is."
    assert _unwrap_liteparse_json_line_if_stored(plain_text) == plain_text


def test_clean_extracted_document_text_handles_malformed_json_body():
    malformed = (
        '{"ok": true, "filePath": "/tmp/test.pdf", "text": '
        '"hello\\nworld\\u0021 and trailing'
    )
    cleaned = clean_extracted_document_text(malformed)
    assert cleaned == "hello\nworld! and trailing"


def test_clean_extracted_document_text_unwraps_nested_liteparse_payloads():
    nested = json.dumps(
        {
            "ok": True,
            "filePath": "/tmp/outer.pdf",
            "text": json.dumps(
                {"ok": True, "filePath": "/tmp/inner.pdf", "text": "final body"}
            ),
        }
    )
    assert clean_extracted_document_text(nested) == "final body"


def test_load_pdf_requires_temp_dir_when_images_are_requested():
    loader = DocumentsLoader(file_paths=[])

    with pytest.raises(HTTPException) as exc:
        asyncio.run(
            loader.load_pdf(
                file_path="/tmp/fake.pdf",
                load_text=False,
                load_images=True,
                temp_dir=None,
            )
        )

    assert exc.value.status_code == 400
    assert "temp_dir is required" in exc.value.detail


def test_load_text_decodes_cp1252_file(tmp_path, monkeypatch):
    text_file = _managed_upload(
        tmp_path, monkeypatch, "notes.txt", "Presentación\nCafé con ñ".encode("cp1252")
    )
    loader = DocumentsLoader(file_paths=[text_file])

    assert asyncio.run(loader.load_text(text_file)) == "Presentación\nCafé con ñ"


def test_load_text_strips_utf8_bom(tmp_path, monkeypatch):
    text_file = _managed_upload(
        tmp_path,
        monkeypatch,
        "notes.txt",
        b"\xef\xbb\xbf" + "Presentación".encode(),
    )
    loader = DocumentsLoader(file_paths=[text_file])

    assert asyncio.run(loader.load_text(text_file)) == "Presentación"


def test_load_text_decodes_utf16_file_with_bom(tmp_path, monkeypatch):
    text_file = _managed_upload(
        tmp_path, monkeypatch, "notes.txt", "Presentación\r\nCafé".encode("utf-16")
    )
    loader = DocumentsLoader(file_paths=[text_file])

    assert asyncio.run(loader.load_text(text_file)) == "Presentación\nCafé"


def test_load_documents_reads_cp1252_text_file(tmp_path, monkeypatch):
    text_file = _managed_upload(
        tmp_path, monkeypatch, "notes.txt", "Presentación".encode("cp1252")
    )
    loader = DocumentsLoader(file_paths=[text_file])

    asyncio.run(loader.load_documents())

    assert loader.documents == ["Presentación"]


def test_convert_image_to_png_writes_png_file(tmp_path):
    source_path = tmp_path / "upload.jpg"
    output_dir = tmp_path / "converted"
    Image.new("RGB", (8, 8), "white").save(source_path, format="JPEG")

    converted_path = DocumentConversionService().convert_image_to_png(
        str(source_path),
        str(output_dir),
    )

    assert converted_path.endswith(".png")
    with Image.open(converted_path) as image:
        assert image.format == "PNG"
        assert image.mode == "RGB"


@patch("services.documents_loader.DocumentsLoader._parse_with_liteparse")
@patch("services.documents_loader.DocumentConversionService.convert_image_to_png")
def test_load_image_converts_to_png_before_ocr(mock_convert, mock_parse):
    mock_convert.return_value = "/tmp/converted.png"
    mock_parse.return_value = "image text"
    loader = DocumentsLoader(file_paths=[])

    result = loader.load_image("/tmp/upload.webp", "/tmp/conversions")

    assert result == "image text"
    mock_convert.assert_called_once_with(
        "/tmp/upload.webp",
        "/tmp/conversions",
        timeout_seconds=DocumentsLoader.DECOMPOSE_TIMEOUT_SECONDS,
    )
    mock_parse.assert_called_once_with("/tmp/converted.png", dpi=300)


@patch("services.documents_loader.DocumentsLoader.load_office_document")
def test_load_documents_parses_office_files_without_liteparse(
    mock_extract, tmp_path, monkeypatch
):
    managed_dir = tmp_path / "presenton-temp"
    managed_dir.mkdir()
    monkeypatch.setattr(TEMP_FILE_SERVICE, "base_dir", str(managed_dir))
    upload_dir = TEMP_FILE_SERVICE.create_temp_dir("upload-case")
    office_file = TEMP_FILE_SERVICE.create_temp_file("deck.pptx", b"pptx", upload_dir)
    mock_extract.return_value = "slide text"
    loader = DocumentsLoader(file_paths=[office_file])

    asyncio.run(loader.load_documents())

    assert loader.documents == ["slide text"]
    mock_extract.assert_called_once_with(office_file)


def _make_mock_page(text: str) -> MagicMock:
    page = MagicMock()
    page.extract_text.return_value = text
    return page


@patch("services.documents_loader.pdfplumber.open")
def test_is_scanned_pdf_returns_true_for_empty_pages(mock_open):
    mock_pdf = MagicMock()
    mock_pdf.pages = [_make_mock_page(""), _make_mock_page("")]
    mock_open.return_value.__enter__ = MagicMock(return_value=mock_pdf)
    mock_open.return_value.__exit__ = MagicMock(return_value=False)

    assert DocumentsLoader._is_scanned_pdf("/tmp/scanned.pdf") is True


@patch("services.documents_loader.pdfplumber.open")
def test_is_scanned_pdf_returns_false_for_text_pages(mock_open):
    mock_pdf = MagicMock()
    mock_pdf.pages = [
        _make_mock_page("Chapter 1: Introduction to calculus"),
        _make_mock_page("This chapter covers derivatives and integrals"),
    ]
    mock_open.return_value.__enter__ = MagicMock(return_value=mock_pdf)
    mock_open.return_value.__exit__ = MagicMock(return_value=False)

    assert DocumentsLoader._is_scanned_pdf("/tmp/text.pdf") is False


@patch("services.documents_loader.pdfplumber.open")
def test_is_scanned_pdf_threshold_edge_case(mock_open):
    mock_pdf = MagicMock()
    mock_pdf.pages = [_make_mock_page("x" * 49)]
    mock_open.return_value.__enter__ = MagicMock(return_value=mock_pdf)
    mock_open.return_value.__exit__ = MagicMock(return_value=False)

    assert DocumentsLoader._is_scanned_pdf("/tmp/edge.pdf", threshold=50) is True


@patch("services.documents_loader.pdfplumber.open")
def test_is_scanned_pdf_handles_exception_gracefully(mock_open):
    mock_open.side_effect = Exception("corrupt file")

    assert DocumentsLoader._is_scanned_pdf("/tmp/corrupt.pdf") is False


def _managed_upload(tmp_path, monkeypatch, name: str, content: bytes) -> str:
    managed_dir = tmp_path / "presenton-temp"
    managed_dir.mkdir(exist_ok=True)
    monkeypatch.setattr(TEMP_FILE_SERVICE, "base_dir", str(managed_dir))
    upload_dir = TEMP_FILE_SERVICE.create_temp_dir("upload-case")
    return TEMP_FILE_SERVICE.create_temp_file(name, content, upload_dir)


def _valid_pdf_bytes(tmp_path) -> bytes:
    pdf_path = tmp_path / "valid-source.pdf"
    Image.new("RGB", (16, 16), "white").save(pdf_path, format="PDF")
    return pdf_path.read_bytes()


def _loader_without_fallback(file_path: str) -> DocumentsLoader:
    loader = DocumentsLoader(file_paths=[file_path])
    loader.document_service = None
    return loader


@patch("services.documents_loader.LiteParseService.parse_to_markdown")
def test_corrupt_pdf_is_rejected_as_bad_input(mock_parse, tmp_path, monkeypatch):
    mock_parse.side_effect = LiteParseError(
        "Error: Invalid PDF structure.; returncode=1"
    )
    pdf_file = _managed_upload(tmp_path, monkeypatch, "corrupt.pdf", CORRUPT_PDF_BYTES)
    loader = _loader_without_fallback(pdf_file)

    with pytest.raises(HTTPException) as exc:
        asyncio.run(loader.load_documents())

    assert exc.value.status_code == 400
    assert "corrupt.pdf" in exc.value.detail
    assert "damaged or isn't a valid PDF" in exc.value.detail


@patch("services.documents_loader.LiteParseService.parse_to_markdown")
def test_liteparse_failure_on_valid_pdf_stays_a_server_error(
    mock_parse, tmp_path, monkeypatch
):
    mock_parse.side_effect = LiteParseError("Node.js runtime is unavailable")
    pdf_file = _managed_upload(
        tmp_path, monkeypatch, "report.pdf", _valid_pdf_bytes(tmp_path)
    )
    loader = _loader_without_fallback(pdf_file)

    with pytest.raises(HTTPException) as exc:
        asyncio.run(loader.load_documents())

    assert exc.value.status_code == 500


@patch("services.documents_loader.LiteParseService.parse_to_markdown")
def test_decompose_endpoint_returns_400_for_corrupt_pdf(
    mock_parse, tmp_path, monkeypatch
):
    mock_parse.side_effect = LiteParseError("Invalid PDF structure.")
    monkeypatch.setattr("services.documents_loader.DocumentServiceCls", None)
    pdf_file = _managed_upload(tmp_path, monkeypatch, "corrupt.pdf", CORRUPT_PDF_BYTES)

    with pytest.raises(HTTPException) as exc:
        asyncio.run(decompose_files(file_paths=[pdf_file], language=None))

    assert exc.value.status_code == 400
    assert "corrupt.pdf" in exc.value.detail


def test_corrupt_office_document_is_rejected_as_bad_input(tmp_path, monkeypatch):
    docx_file = _managed_upload(
        tmp_path, monkeypatch, "broken.docx", b"PK\x03\x04 truncated archive"
    )
    loader = DocumentsLoader(file_paths=[docx_file])

    with pytest.raises(HTTPException) as exc:
        asyncio.run(loader.load_documents())

    assert exc.value.status_code == 400
    assert "broken.docx" in exc.value.detail
    assert "isn't a valid Word document" in exc.value.detail


def test_corrupt_image_is_rejected_as_bad_input(tmp_path, monkeypatch):
    image_file = _managed_upload(
        tmp_path, monkeypatch, "photo.png", b"\x89PNG\r\n\x1a\n not an image"
    )
    loader = DocumentsLoader(file_paths=[image_file])

    with pytest.raises(HTTPException) as exc:
        asyncio.run(loader.load_documents(str(tmp_path / "conversions")))

    assert exc.value.status_code == 400
    assert "photo.png" in exc.value.detail
    assert "isn't a valid PNG image" in exc.value.detail


@patch("services.documents_loader.DocumentConversionService.convert_image_to_png")
def test_image_conversion_failure_on_valid_image_is_not_blamed_on_the_file(
    mock_convert, tmp_path
):
    image_path = tmp_path / "photo.png"
    Image.new("RGB", (8, 8), "white").save(image_path, format="PNG")
    mock_convert.side_effect = DocumentConversionError("disk full")
    loader = DocumentsLoader(file_paths=[])

    with pytest.raises(DocumentConversionError):
        loader.load_image(str(image_path), str(tmp_path / "conversions"))
