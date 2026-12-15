"""Generate qa-assist/fixtures/docs/*: one file per supported input format, each with a unique marker.

Run: uv run --project servers/fastapi python qa-assist/fixtures/make_document_fixtures.py
Needs only deps already in servers/fastapi (python-pptx, pillow). Writes OOXML by hand for
docx/xlsx so we don't add python-docx/openpyxl just for fixtures.
"""
import zipfile
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont
from pptx import Presentation
from pptx.util import Inches, Pt

OUT = Path(__file__).parent / "docs"
OUT.mkdir(exist_ok=True)

# Fixed zip timestamps keep the hand-written docx/xlsx byte-stable across runs.
ZIP_DATE = (2026, 1, 1, 0, 0, 0)

# marker, topic sentence, fact. Keep in sync with qa-assist/fixtures/README.md.
DOCS = {
    "txt":  ("Halvorsen Ferry Company", "operates a fleet of electric ferries", "ran 4812 crossings last year"),
    "csv":  ("Quillfeather Bakery", "sells sourdough in three cities", "had revenue of 91250 dollars"),
    "docx": ("Marrowfield Cooperative", "is a farmer owned grain cooperative", "has 312 member farms"),
    "xlsx": ("Tarnbrook Cycles", "builds cargo bicycles", "shipped 7640 bikes"),
    "pptx": ("Osterveld Observatory", "studies variable stars", "logged 2290 observing hours"),
    "pdf":  ("Kelpie Robotics", "makes warehouse robots", "deployed 1375 robots"),
    "scan": ("Brindlewood Library", "lends tools as well as books", "lent 5408 tools"),
    "png":  ("Vantor Solar", "installs rooftop solar panels", "installed 2604 systems"),
    "jpg":  ("Corrigan Tea House", "imports oolong from Taiwan", "brewed 15930 pots"),
}


def lines(key: str) -> list[str]:
    marker, topic, fact = DOCS[key]
    return [f"{marker} annual summary", f"{marker} {topic}.", f"In 2026 the company {fact}.",
            "Goals for next year: expand to two new regions and hire ten people."]


def write_txt():
    (OUT / "halvorsen.txt").write_text("\n".join(lines("txt")) + "\n", encoding="utf-8")


def write_csv():
    marker, topic, fact = DOCS["csv"]
    rows = ["company,city,loaves_sold,revenue_usd",
            f"{marker},Portland,10200,41000", f"{marker},Tacoma,8800,30250", f"{marker},Eugene,5100,20000",
            f"note,\"{marker} {topic}; in 2026 it {fact}\",,"]
    (OUT / "quillfeather.csv").write_text("\n".join(rows) + "\n", encoding="utf-8")


def _zip(path: Path, members: dict[str, str]):
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        for name, data in members.items():
            z.writestr(zipfile.ZipInfo(name, ZIP_DATE), data, zipfile.ZIP_DEFLATED)


def write_docx():
    paras = "".join(f"<w:p><w:r><w:t>{t}</w:t></w:r></w:p>" for t in lines("docx"))
    _zip(OUT / "marrowfield.docx", {
        "[Content_Types].xml": '<?xml version="1.0" encoding="UTF-8"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/><Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/></Types>',
        "_rels/.rels": '<?xml version="1.0" encoding="UTF-8"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/></Relationships>',
        "word/document.xml": f'<?xml version="1.0" encoding="UTF-8"?><w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body>{paras}</w:body></w:document>',
    })


def write_xlsx():
    marker, topic, fact = DOCS["xlsx"]
    rows = [("Company", "Year", "Bikes shipped")] + [(marker, str(y), str(n)) for y, n in [(2024, 5900), (2025, 6800), (2026, 7640)]]
    rows.append(("Note", f"{marker} {topic}.", f"In 2026 the company {fact}."))
    cells = lambda r, i: "".join(
        f'<c r="{chr(65 + j)}{i}" t="inlineStr"><is><t>{v}</t></is></c>' for j, v in enumerate(r))
    sheet = "".join(f'<row r="{i}">{cells(r, i)}</row>' for i, r in enumerate(rows, start=1))
    _zip(OUT / "tarnbrook.xlsx", {
        "[Content_Types].xml": '<?xml version="1.0" encoding="UTF-8"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/><Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/><Override PartName="/xl/worksheets/sheet1.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/></Types>',
        "_rels/.rels": '<?xml version="1.0" encoding="UTF-8"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/></Relationships>',
        "xl/workbook.xml": '<?xml version="1.0" encoding="UTF-8"?><workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"><sheets><sheet name="Shipments" sheetId="1" r:id="rId1"/></sheets></workbook>',
        "xl/_rels/workbook.xml.rels": '<?xml version="1.0" encoding="UTF-8"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet1.xml"/></Relationships>',
        "xl/worksheets/sheet1.xml": f'<?xml version="1.0" encoding="UTF-8"?><worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><sheetData>{sheet}</sheetData></worksheet>',
    })


def write_pptx():
    prs = Presentation()
    for text in lines("pptx")[:3]:
        slide = prs.slides.add_slide(prs.slide_layouts[6])
        box = slide.shapes.add_textbox(Inches(0.5), Inches(1), Inches(9), Inches(2))
        run = box.text_frame.paragraphs[0].add_run()
        run.text, run.font.size = text, Pt(28)
    prs.save(OUT / "osterveld.pptx")


def write_text_pdf():
    """Minimal one-page PDF with a real text layer (Helvetica), xref computed by hand."""
    esc = lambda s: s.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
    body = "BT /F1 16 Tf 72 720 Td 24 TL " + " ".join(f"({esc(t)}) Tj T*" for t in lines("pdf")) + " ET"
    objs = [
        "<< /Type /Catalog /Pages 2 0 R >>",
        "<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        "<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>",
        "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
        f"<< /Length {len(body)} >>\nstream\n{body}\nendstream",
    ]
    out, offsets = b"%PDF-1.4\n", []
    for i, o in enumerate(objs, start=1):
        offsets.append(len(out))
        out += f"{i} 0 obj\n{o}\nendobj\n".encode("latin-1")
    xref = len(out)
    out += f"xref\n0 {len(objs) + 1}\n0000000000 65535 f \n".encode()
    out += b"".join(f"{off:010d} 00000 n \n".encode() for off in offsets)
    out += f"trailer\n<< /Size {len(objs) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode()
    (OUT / "kelpie-text.pdf").write_bytes(out)


FONT_SIZE = 44  # raise (e.g. 56) if OCR misreads a marker; never loosen the test matcher


def _text_image(key: str) -> Image.Image:
    img = Image.new("RGB", (1600, 900), "white")
    draw = ImageDraw.Draw(img)
    try:
        font = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", FONT_SIZE)
    except OSError:
        font = ImageFont.load_default(size=FONT_SIZE)
    for i, t in enumerate(lines(key)):
        draw.text((80, 120 + i * int(FONT_SIZE * 2.5)), t, fill="black", font=font)
    return img


def write_images():
    _text_image("png").save(OUT / "vantor.png")
    _text_image("jpg").save(OUT / "corrigan.jpg", quality=90)
    # Image-only PDF: no text layer, so pdfplumber finds <50 chars and the OCR path runs.
    _text_image("scan").save(OUT / "brindlewood-scanned.pdf", "PDF", resolution=150)


def write_bad():
    (OUT / "legacy.doc").write_bytes(b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1" + b"\x00" * 504)  # OLE header
    (OUT / "corrupt.pdf").write_bytes(b"%PDF-1.4\nthis is not really a pdf\n")


for fn in (write_txt, write_csv, write_docx, write_xlsx, write_pptx, write_text_pdf, write_images, write_bad):
    fn()
print("ok", len(list(OUT.iterdir())), sorted(p.name for p in OUT.iterdir()))
