import zipfile

import pytest

from services.office_document_service import (
    OfficeDocumentError,
    extract_office_document_text,
)


def _write_zip(path, files):
    with zipfile.ZipFile(path, "w") as archive:
        for name, content in files.items():
            archive.writestr(name, content)


def test_extracts_pptx_slide_text_in_slide_order(tmp_path):
    path = tmp_path / "deck.pptx"
    _write_zip(
        path,
        {
            "ppt/slides/slide10.xml": "<p:sld xmlns:p='p' xmlns:a='a'><a:t>Ten</a:t></p:sld>",
            "ppt/slides/slide2.xml": "<p:sld xmlns:p='p' xmlns:a='a'><a:t>Two</a:t></p:sld>",
            "ppt/slides/slide1.xml": "<p:sld xmlns:p='p' xmlns:a='a'><a:t>One</a:t></p:sld>",
        },
    )

    assert extract_office_document_text(str(path)) == "One\n\nTwo\n\nTen"


def test_extracts_docx_paragraphs(tmp_path):
    path = tmp_path / "document.docx"
    _write_zip(
        path,
        {
            "word/document.xml": (
                "<w:document xmlns:w='w'><w:body>"
                "<w:p><w:r><w:t>Hello</w:t></w:r><w:r><w:t xml:space='preserve'> world</w:t></w:r></w:p>"
                "<w:p><w:r><w:t>Second paragraph</w:t></w:r></w:p>"
                "</w:body></w:document>"
            )
        },
    )

    assert extract_office_document_text(str(path)) == "Hello world\nSecond paragraph"


def test_extracts_cp1252_csv_preserving_accents(tmp_path):
    path = tmp_path / "data.csv"
    path.write_bytes("Presentación,Café\n".encode("cp1252"))

    assert extract_office_document_text(str(path)) == "Presentación,Café\n"


def test_rejects_legacy_binary_office_formats(tmp_path):
    path = tmp_path / "legacy.ppt"
    path.write_bytes(b"legacy")

    with pytest.raises(OfficeDocumentError) as exc:
        extract_office_document_text(str(path))

    assert str(exc.value) == (
        "legacy.ppt is an old PowerPoint .ppt file, which isn't supported. "
        "Save it as .pptx (or PDF) and upload it again."
    )


def test_rejects_legacy_word_doc_in_plain_words(tmp_path):
    path = tmp_path / "legacy.doc"
    path.write_bytes(b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1")

    with pytest.raises(OfficeDocumentError) as exc:
        extract_office_document_text(str(path))

    message = str(exc.value)
    assert "old Word .doc file" in message
    assert "Save it as .docx (or PDF)" in message
    assert "OOXML" not in message


@pytest.mark.parametrize(
    ("name", "content", "label"),
    [
        ("notes.docx", b"not a zip archive", "Word document"),
        ("deck.pptx", b"", "PowerPoint presentation"),
        ("sheet.xlsx", b"PK\x03\x04truncated", "Excel spreadsheet"),
    ],
)
def test_rejects_damaged_office_files_with_file_name(tmp_path, name, content, label):
    path = tmp_path / name
    path.write_bytes(content)

    with pytest.raises(OfficeDocumentError) as exc:
        extract_office_document_text(str(path))

    assert str(exc.value) == (
        f"Couldn't read {name}: the file is damaged or isn't a valid {label}."
    )


def test_rejects_office_archive_missing_main_part(tmp_path):
    path = tmp_path / "empty.docx"
    _write_zip(path, {"docProps/app.xml": "<Properties/>"})

    with pytest.raises(OfficeDocumentError, match="empty.docx: the file is damaged"):
        extract_office_document_text(str(path))


def test_rejects_office_archive_with_malformed_xml(tmp_path):
    path = tmp_path / "bad.docx"
    _write_zip(path, {"word/document.xml": "<w:document><unclosed>"})

    with pytest.raises(OfficeDocumentError, match="bad.docx: the file is damaged"):
        extract_office_document_text(str(path))


def test_damaged_archive_with_unsupported_zip_header_is_reported_as_damaged(
    tmp_path, monkeypatch
):
    path = tmp_path / "odd.xlsx"
    _write_zip(path, {"xl/worksheets/sheet1.xml": "<worksheet/>"})

    def fail_read(*_args, **_kwargs):
        raise NotImplementedError("zip file version 19.9")

    monkeypatch.setattr(zipfile.ZipFile, "read", fail_read)

    with pytest.raises(OfficeDocumentError, match="odd.xlsx: the file is damaged"):
        extract_office_document_text(str(path))


def test_xlsx_keeps_values_in_their_columns_when_cells_are_empty(tmp_path):
    path = tmp_path / "sales.xlsx"
    _write_zip(
        path,
        {
            "xl/worksheets/sheet1.xml": (
                "<worksheet><sheetData>"
                '<row r="1">'
                '<c r="A1" t="inlineStr"><is><t>Region</t></is></c>'
                '<c r="B1" t="inlineStr"><is><t>Q1</t></is></c>'
                '<c r="C1" t="inlineStr"><is><t>Q2</t></is></c>'
                "</row>"
                # B2 is omitted, as writers do for cells that were never filled.
                '<row r="2">'
                '<c r="A2" t="inlineStr"><is><t>North</t></is></c>'
                '<c r="C2"><v>300</v></c>'
                "</row>"
                # A3 and B3 exist (e.g. formatted) but hold no value.
                '<row r="3"><c r="A3" s="1"/><c r="B3" s="1"/><c r="C3"><v>5</v></c></row>'
                '<row r="4"><c r="A4" s="1"/></row>'
                "</sheetData></worksheet>"
            )
        },
    )

    assert extract_office_document_text(str(path)) == (
        "Region\tQ1\tQ2\nNorth\t\t300\n\t\t5"
    )


def test_xlsx_caps_empty_columns_and_keeps_values_under_their_header(tmp_path):
    path = tmp_path / "wide.xlsx"
    _write_zip(
        path,
        {
            "xl/worksheets/sheet1.xml": (
                "<worksheet><sheetData>"
                '<row r="1"><c r="A1"><v>1</v></c><c r="XFD1"><v>2</v></c></row>'
                '<row r="2"><c r="A2"><v>3</v></c><c r="C2"><v>4</v></c>'
                '<c r="XFD2"><v>5</v></c></row>'
                '<row r="3"><c r="XFD3"><v>6</v></c></row>'
                "</sheetData></worksheet>"
            )
        },
    )

    rows = [
        line.split("\t") for line in extract_office_document_text(str(path)).split("\n")
    ]

    # B is empty and D:XFC is shortened to 10 columns, the same in every row.
    gap = [""] * 10
    assert rows == [
        ["1", "", "", *gap, "2"],
        ["3", "", "4", *gap, "5"],
        ["", "", "", *gap, "6"],
    ]


def test_joins_split_runs_without_inserting_spaces(tmp_path):
    runs = "".join(
        f"<r><t>{text}</t></r>" for text in ("Revenue was $1", ",250", " in Q", "3")
    )
    files = {
        "deck.pptx": {"ppt/slides/slide1.xml": f"<sld><p>{runs}</p></sld>"},
        "document.docx": {"word/document.xml": f"<document><p>{runs}</p></document>"},
        "sheet.xlsx": {
            "xl/sharedStrings.xml": f"<sst><si>{runs}</si></sst>",
            "xl/worksheets/sheet1.xml": (
                "<worksheet><row><c t='s'><v>0</v></c>"
                f"<c t='inlineStr'><is>{runs}</is></c></row></worksheet>"
            ),
        },
        "text.odt": {
            "content.xml": (
                "<document><p>Revenue was $1<span>,250</span> in Q<span>3</span></p>"
                "</document>"
            )
        },
    }

    extracted = {}
    for name, content in files.items():
        _write_zip(tmp_path / name, content)
        extracted[name] = extract_office_document_text(str(tmp_path / name))

    line = "Revenue was $1,250 in Q3"
    assert extracted == {
        "deck.pptx": line,
        "document.docx": line,
        "sheet.xlsx": f"{line}\t{line}",
        "text.odt": line,
    }


def test_keeps_words_apart_across_breaks_tabs_and_paragraphs(tmp_path):
    runs = "<r><t>one</t><br/><t>two</t><tab/><t>three</t></r>"
    files = {
        "deck.pptx": {
            "ppt/slides/slide1.xml": f"<sld><p>{runs}</p><p/><p><t>four</t></p></sld>"
        },
        "document.docx": {
            "word/document.xml": f"<document><p>{runs}</p><p><t>four</t></p></document>"
        },
        "text.odt": {
            "content.xml": (
                "<document><p><span>one</span><line-break/>two<tab/>three</p>"
                "<p><span>four</span><s/><span>five</span> <span>six</span></p>"
                "</document>"
            )
        },
    }

    extracted = {}
    for name, content in files.items():
        _write_zip(tmp_path / name, content)
        extracted[name] = extract_office_document_text(str(tmp_path / name))

    assert extracted == {
        "deck.pptx": "one\ntwo\tthree\nfour",
        "document.docx": "one\ntwo\tthree\nfour",
        "text.odt": "one\ntwo\tthree\nfour five six",
    }


def test_ignores_phonetic_guides_in_shared_strings(tmp_path):
    path = tmp_path / "sheet.xlsx"
    _write_zip(
        path,
        {
            "xl/sharedStrings.xml": (
                "<sst><si><t>東京</t><rPh><t>トウキョウ</t></rPh></si></sst>"
            ),
            "xl/worksheets/sheet1.xml": (
                "<worksheet><row><c t='s'><v>0</v></c></row></worksheet>"
            ),
        },
    )

    assert extract_office_document_text(str(path)) == "東京"
