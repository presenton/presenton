"""Generate the two template-source PPTX fixtures used by the template-plain and
template-fonts flows (qa-assist/flows/template-*.md).

Run from the repo root:
    uv run --project servers/fastapi python qa-assist/fixtures/make_template_pptx.py
"""

from pathlib import Path

from pptx import Presentation
from pptx.util import Inches, Pt

OUT = Path(__file__).parent

SLIDES = [
    ("Quarterly Review", "Team performance and highlights"),
    ("Key Metrics", "Revenue, retention, satisfaction"),
    ("Next Steps", "Priorities for the coming quarter"),
]


def build(path: Path, font: str) -> None:
    prs = Presentation()
    prs.slide_width, prs.slide_height = Inches(13.333), Inches(7.5)
    blank = prs.slide_layouts[6]
    for title, body in SLIDES:
        slide = prs.slides.add_slide(blank)
        for text, top, size in [(title, 1.0, 40), (body, 2.6, 22)]:
            box = slide.shapes.add_textbox(Inches(0.8), Inches(top), Inches(11.5), Inches(1.4))
            run = box.text_frame.paragraphs[0].add_run()
            run.text, run.font.size, run.font.name = text, Pt(size), font
    prs.save(path)


build(OUT / "template-plain.pptx", "Arial")
build(OUT / "template-custom-font.pptx", "Patrick Hand")
print("ok")
