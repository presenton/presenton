import codecs
import os
import re
import zipfile
import zlib
from collections.abc import Iterator
from pathlib import Path
from xml.etree import ElementTree


class OfficeDocumentError(Exception):
    pass


class _DamagedDocumentError(OfficeDocumentError):
    pass


_DOCX_EXTENSIONS = {".docx", ".docm"}
_PPTX_EXTENSIONS = {".pptx", ".pptm"}
_XLSX_EXTENSIONS = {".xlsx", ".xlsm"}
_ODF_EXTENSIONS = {".odt", ".odp", ".ods"}
_TEXT_EXTENSIONS = {".csv", ".tsv"}
_UNSUPPORTED_LEGACY_EXTENSIONS = {".doc", ".ppt", ".xls", ".rtf"}
_OOXML_SEPARATORS = {
    "p": "\n",
    "br": "\n",
    "cr": "\n",
    "tab": "\t",
    "noBreakHyphen": "-",
}
_ODF_SEPARATORS = {"s": " ", "tab": "\t", "line-break": "\n"}
_LEGACY_FORMAT_HINTS = {
    ".doc": ("an old Word .doc file", ".docx"),
    ".ppt": ("an old PowerPoint .ppt file", ".pptx"),
    ".xls": ("an old Excel .xls file", ".xlsx"),
    ".rtf": ("an RTF file", ".docx"),
}
_FILE_TYPE_LABELS = {
    ".pdf": "PDF",
    ".docx": "Word document",
    ".docm": "Word document",
    ".pptx": "PowerPoint presentation",
    ".pptm": "PowerPoint presentation",
    ".xlsx": "Excel spreadsheet",
    ".xlsm": "Excel spreadsheet",
    ".odt": "OpenDocument text file",
    ".odp": "OpenDocument presentation",
    ".ods": "OpenDocument spreadsheet",
    ".jpg": "JPEG image",
    ".jpeg": "JPEG image",
    ".png": "PNG image",
    ".gif": "GIF image",
    ".bmp": "BMP image",
    ".tif": "TIFF image",
    ".tiff": "TIFF image",
    ".webp": "WebP image",
}
# Errors that zipfile/ElementTree raise for archives that are damaged or are
# not really OOXML/OpenDocument files. zipfile raises NotImplementedError for
# corrupted version/compression headers.
_DAMAGED_ARCHIVE_ERRORS = (
    zipfile.BadZipFile,
    zlib.error,
    EOFError,
    NotImplementedError,
    ElementTree.ParseError,
)


def unreadable_document_message(file_path: str) -> str:
    """User-facing message for an upload that is damaged or not the type its extension claims."""
    extension = Path(file_path).suffix.lower()
    label = _FILE_TYPE_LABELS.get(extension, f"{extension} file" if extension else "document")
    return (
        f"Couldn't read {os.path.basename(file_path)}: the file is damaged "
        f"or isn't a valid {label}."
    )


def decode_text_bytes(data: bytes) -> str:
    """Decode an uploaded text file: UTF-16 when it has a BOM, else UTF-8, else
    Windows ANSI (cp1252), else UTF-8 with replacement characters. Line endings
    are normalized to ``\n``, as reading in text mode does."""
    if data.startswith((codecs.BOM_UTF16_LE, codecs.BOM_UTF16_BE)):
        text = data.decode("utf-16", errors="replace")
    else:
        try:
            text = data.decode("utf-8-sig")
        except UnicodeDecodeError:
            try:
                text = data.decode("cp1252")
            except UnicodeDecodeError:
                text = data.decode("utf-8", errors="replace")
    return text.replace("\r\n", "\n").replace("\r", "\n")


def _natural_key(value: str) -> list[object]:
    return [
        int(part) if part.isdigit() else part.lower()
        for part in re.split(r"(\d+)", value)
    ]


def _local_name(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def _read_xml(archive: zipfile.ZipFile, member: str) -> ElementTree.Element:
    try:
        return ElementTree.fromstring(archive.read(member))
    except KeyError as exc:
        raise _DamagedDocumentError(f"Missing {member}") from exc


def _outermost(
    element: ElementTree.Element, names: set[str]
) -> Iterator[ElementTree.Element]:
    """Elements called one of `names` that are not inside another such element.
    A paragraph's text already holds the paragraphs nested in it (text boxes,
    footnotes), so visiting those again would repeat them."""
    for child in element:
        if _local_name(child.tag) in names:
            yield child
        else:
            yield from _outermost(child, names)


def _ooxml_text(root: ElementTree.Element) -> str:
    """Text of a paragraph, slide or cell. Runs are joined as stored, since a
    word or number can be split across several of them; only paragraphs,
    breaks and tabs separate text."""
    def visit(element: ElementTree.Element, parts: list[str]) -> None:
        name = _local_name(element.tag)
        if name == "AlternateContent":
            # Word stores the same content twice: Choice (newer markup) and
            # Fallback (plain). Emojis keep their text only in Fallback, and
            # pptx math only in Choice, so use Fallback when Choice has none.
            children = {_local_name(child.tag): child for child in element}
            for key in ("Choice", "Fallback"):
                if key in children:
                    chosen: list[str] = []
                    visit(children[key], chosen)
                    if "".join(chosen).strip():
                        parts.extend(chosen)
                        break
            return
        if name == "t":
            parts.append(element.text or "")
        else:
            parts.append(_OOXML_SEPARATORS.get(name, ""))
        for child in element:
            visit(child, parts)
        if name == "p":
            # Close the paragraph so text after a nested one (text box,
            # footnote) does not run into it.
            parts.append("\n")

    parts: list[str] = []
    visit(root, parts)
    lines = (line.strip() for line in "".join(parts).split("\n"))
    return "\n".join(line for line in lines if line)


def _extract_docx(archive: zipfile.ZipFile) -> str:
    root = _read_xml(archive, "word/document.xml")
    paragraphs: list[str] = []
    for paragraph in _outermost(root, {"p"}):
        text = _ooxml_text(paragraph)
        if text:
            paragraphs.append(text)
    return "\n".join(paragraphs)


def _extract_pptx(archive: zipfile.ZipFile) -> str:
    slide_members = sorted(
        (
            name
            for name in archive.namelist()
            if re.fullmatch(r"ppt/slides/slide\d+\.xml", name)
        ),
        key=_natural_key,
    )
    slides = [_ooxml_text(_read_xml(archive, member)) for member in slide_members]
    return "\n\n".join(slide for slide in slides if slide)


def _extract_shared_strings(archive: zipfile.ZipFile) -> list[str]:
    if "xl/sharedStrings.xml" not in archive.namelist():
        return []
    root = _read_xml(archive, "xl/sharedStrings.xml")
    items = [item for item in root.iter() if _local_name(item.tag) == "si"]
    for item in items:
        # rPh holds the phonetic reading of East Asian text, not cell content.
        for child in [c for c in item if _local_name(c.tag) == "rPh"]:
            item.remove(child)
    return [_ooxml_text(item) for item in items]


def _extract_xlsx(archive: zipfile.ZipFile) -> str:
    shared_strings = _extract_shared_strings(archive)
    sheet_members = sorted(
        (
            name
            for name in archive.namelist()
            if re.fullmatch(r"xl/worksheets/sheet\d+\.xml", name)
        ),
        key=_natural_key,
    )
    sheets: list[str] = []
    for member in sheet_members:
        root = _read_xml(archive, member)
        rows: list[str] = []
        for row in root.iter():
            if _local_name(row.tag) != "row":
                continue
            values: list[str] = []
            for cell in row:
                if _local_name(cell.tag) != "c":
                    continue
                cell_type = cell.attrib.get("t")
                if cell_type == "inlineStr":
                    value = _ooxml_text(cell)
                else:
                    raw_value = next(
                        (
                            (element.text or "").strip()
                            for element in cell
                            if _local_name(element.tag) == "v"
                        ),
                        "",
                    )
                    if cell_type == "s" and raw_value.isdigit():
                        index = int(raw_value)
                        value = (
                            shared_strings[index]
                            if index < len(shared_strings)
                            else raw_value
                        )
                    else:
                        value = raw_value
                if value:
                    values.append(value)
            if values:
                rows.append("\t".join(values))
        if rows:
            sheets.append("\n".join(rows))
    return "\n\n".join(sheets)


def _odf_text(element: ElementTree.Element) -> str:
    name = _local_name(element.tag)
    if name in _ODF_SEPARATORS:
        return _ODF_SEPARATORS[name]
    text = (element.text or "") + "".join(
        _odf_text(child) + (child.tail or "") for child in element
    )
    # A paragraph can be nested in another one (text boxes, footnotes).
    return f"\n{text}\n" if name in {"p", "h"} else text


def _extract_odf(archive: zipfile.ZipFile) -> str:
    root = _read_xml(archive, "content.xml")
    lines = (
        line.strip()
        for element in _outermost(root, {"p", "h"})
        for line in _odf_text(element).split("\n")
    )
    return "\n".join(line for line in lines if line)


def extract_office_document_text(file_path: str) -> str:
    extension = Path(file_path).suffix.lower()
    if extension in _TEXT_EXTENSIONS:
        return decode_text_bytes(Path(file_path).read_bytes())

    if extension in _UNSUPPORTED_LEGACY_EXTENSIONS:
        description, modern_extension = _LEGACY_FORMAT_HINTS[extension]
        raise OfficeDocumentError(
            f"{os.path.basename(file_path)} is {description}, which isn't supported. "
            f"Save it as {modern_extension} (or PDF) and upload it again."
        )

    try:
        with zipfile.ZipFile(file_path) as archive:
            if extension in _DOCX_EXTENSIONS:
                return _extract_docx(archive)
            if extension in _PPTX_EXTENSIONS:
                return _extract_pptx(archive)
            if extension in _XLSX_EXTENSIONS:
                return _extract_xlsx(archive)
            if extension in _ODF_EXTENSIONS:
                return _extract_odf(archive)
    except (_DamagedDocumentError, *_DAMAGED_ARCHIVE_ERRORS) as exc:
        raise OfficeDocumentError(unreadable_document_message(file_path)) from exc

    raise OfficeDocumentError(f"Unsupported office document format: {extension}")
