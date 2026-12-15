import pytest
from pydantic import ValidationError

from constants.presentation import MAX_NUMBER_OF_SLIDES, MAX_OUTLINE_CONTENT_WORDS
from models.presentation_outline_model import PresentationOutlineModel, SlideOutlineModel
from utils.outline_limits import count_outline_words
from utils.outline_utils import (
    _extract_outline_title,
    get_images_for_slides_from_outline,
    get_no_of_toc_required_for_n_outlines,
    get_presentation_outline_model_with_toc,
    get_presentation_title_from_presentation_outline,
)


def test_get_presentation_title_handles_prefixed_page_heading():
    outline = PresentationOutlineModel(
        slides=[SlideOutlineModel(content="## Page 1: Growth/Plan\\Roadmap\nBody")]
    )

    title = get_presentation_title_from_presentation_outline(outline)
    assert title == "GrowthPlanRoadmap"


def test_get_presentation_title_ignores_subtitle_presenter_and_date_lines():
    outline = PresentationOutlineModel(
        slides=[
            SlideOutlineModel(
                content=(
                    "# Quarterly **Business** Review\n"
                    "A data-driven look at growth, churn and NPS.\n"
                    "Presenter: Your Name\nDate: December 14, 2026"
                )
            )
        ]
    )

    assert get_presentation_title_from_presentation_outline(outline) == "Quarterly Business Review"


@pytest.mark.parametrize(
    "content",
    [
        "## Quarterly Review: Regional Bakery Chain  Sales performance, seasonal product results, staffing updates.",
        "# Quarterly Review: Regional Bakery Chain<br>Sales performance and staffing updates.",
        "**Quarterly Review: Regional Bakery Chain**   Sales performance and staffing updates.",
        "## Quarterly Review: Regional Bakery Chain ## Overview Sales grew in every store.",
    ],
)
def test_get_presentation_title_drops_subtitle_after_inline_line_break(content):
    outline = PresentationOutlineModel(slides=[SlideOutlineModel(content=content)])

    assert (
        get_presentation_title_from_presentation_outline(outline)
        == "Quarterly Review: Regional Bakery Chain"
    )


# First outline slides as DeepSeek V4.1 Flash wrote them in a QA run: the
# whole slide on one line, so the heading runs into the body, a table or a
# list (sometimes without even a space between them).
@pytest.mark.parametrize(
    ("content", "expected"),
    [
        (
            "## The Growth of Urban Cycling in European Cities Urban cycling has "
            "moved from niche to mainstream. Over the past decade, more than 1,000 "
            "European cities expanded bike networks.",
            "The Growth of Urban Cycling in European Cities",
        ),
        (
            "## Q4 Performance Against Goals — Quarterly Team Review Q4 2026 | Target "
            "| Actual | Status | |---|---|---| | Quarterly revenue | $4.2M | $4.5M | "
            "Above | | New accounts closed | 38 | 41 | Above |",
            "Q4 Performance Against Goals — Quarterly Team Review Q4 2026",
        ),
        (
            "## Halvorsen Ferry Company: 2026 Annual Summary Report Link to the "
            "following text: Halvorsen Ferry Company operates an all-electric ferry "
            "fleet. In 2026 the company completed 4,812 crossings.",
            "Halvorsen Ferry Company: 2026 Annual Summary Report",
        ),
        (
            "## 1,375 Warehouse Robots Deployed in 2026 That total makes 2026 the "
            "largest deployment year in Kelpie Robotics' history.",
            "1,375 Warehouse Robots Deployed in 2026",
        ),
        (
            "## Monitoring Variable Stars at Osterveld Observatory 2026 Annual Summary "
            "Report Osterveld Observatory The year's observing programme concentrates "
            "on variable stars.",
            "Monitoring Variable Stars at Osterveld Observatory 2026 Annual Summary Report",
        ),
        (
            "## 2026 Annual Summary — Quillfeather Bakery, Osterveld Observatory, "
            "Corrigan Tea House With only 3 slides, this would be too long. Instead "
            "use: ## 2026 Annual Summary",
            "2026 Annual Summary — Quillfeather Bakery, Osterveld Observatory, "
            "Corrigan Tea House",
        ),
        (
            "## 2026 Brewing Volume: 15,930 Pots Steeped Oolong by oolong, Corrigan "
            "Tea House turned leaf into cups across a full year of service.",
            "2026 Brewing Volume: 15,930 Pots Steeped",
        ),
        (
            "Vantor Solar 2026 Annual Summary - Installed 2,604 rooftop solar systems "
            "in 2026 - Delivered clean electricity to homes and businesses - "
            "Established a baseline for regional expansion",
            "Vantor Solar 2026 Annual Summary",
        ),
        (
            "## Quarterly Team ReviewThe team closed the quarter with strong results: "
            "12% revenue growth, 95% customer satisfaction.",
            "Quarterly Team Review",
        ),
        (
            "## Marrowfield Cooperative 2026 Annual SummaryMarrowfield Cooperative is "
            "a farmer-owned grain cooperative. In 2026, it serves 312 member farms.",
            "Marrowfield Cooperative 2026 Annual Summary",
        ),
        (
            "## 2026 Deployment SummaryKelpie Robotics builds warehouse robots for "
            "distribution and fulfillment operations.",
            "2026 Deployment Summary",
        ),
        (
            "## How to Brew Pour-Over CoffeeA clean cup depends on four variables: "
            "dose, grind, water temperature, and pour control.",
            "How to Brew Pour-Over Coffee",
        ),
        (
            "## Corrigan Tea House 2026 Annual Summary 2026 operations centered on "
            "Taiwan oolong and steady brewing volume.",
            "Corrigan Tea House 2026 Annual Summary",
        ),
        (
            "## How to Brew Pour-Over Coffee at Home: Setup and Ratios Before the "
            "first pour, gather a cone dripper, paper filter and scale.",
            "How to Brew Pour-Over Coffee at Home: Setup and Ratios",
        ),
        (
            "## Setup and Ratios Use a 1:16 coffee-to-water ratio: 22 g of "
            "medium-fine grounds to 350 g of water.",
            "Setup and Ratios",
        ),
        (
            "## Quarterly Team Review: Q4 2026 - Delivered customer onboarding "
            "redesign two weeks early. - Reduced support backlog by 18%.",
            "Quarterly Team Review: Q4 2026",
        ),
        (
            "## Pour-Over Essentials: Grind, Ratio, Temperature - Medium-fine grind, "
            "roughly the texture of table salt - Ratio 1:16 - Water at 92–96°C",
            "Pour-Over Essentials: Grind, Ratio, Temperature",
        ),
        (
            "## Quarterly Team Review — Q4 Results Against Targets<table><thead><tr>"
            "<th>Metric</th><th>Target</th></tr></thead></table>",
            "Quarterly Team Review — Q4 Results Against Targets",
        ),
    ],
)
def test_get_presentation_title_keeps_only_heading_of_flattened_first_slide(
    content, expected
):
    outline = PresentationOutlineModel(slides=[SlideOutlineModel(content=content)])

    assert get_presentation_title_from_presentation_outline(outline) == expected


@pytest.mark.parametrize(
    "content",
    [
        "## How to brew pour-over coffee at home\nGood coffee starts with fresh beans.",
        "## Vantor Solar: 2026 Results (North - South Regions)\nBody text.",
        "## Learning JavaScript and PowerPoint Basics",
        "## Big Ideas for the Next Decade",
    ],
)
def test_get_presentation_title_keeps_ordinary_headings_whole(content):
    outline = PresentationOutlineModel(slides=[SlideOutlineModel(content=content)])

    assert (
        get_presentation_title_from_presentation_outline(outline)
        == content.splitlines()[0].removeprefix("## ")
    )


def test_get_presentation_title_keeps_hash_inside_words():
    outline = PresentationOutlineModel(
        slides=[SlideOutlineModel(content="# Learning C# Basics\nIntro")]
    )

    assert get_presentation_title_from_presentation_outline(outline) == "Learning C Basics"


def test_get_presentation_title_uses_first_line_without_heading_and_cuts_on_words():
    long_line = "Renewable energy investment plan " * 6
    outline = PresentationOutlineModel(
        slides=[SlideOutlineModel(content=f"\n{long_line}\nSecond line")]
    )

    title = get_presentation_title_from_presentation_outline(outline)
    assert len(title) <= 100
    assert title.endswith(("plan", "energy", "investment", "Renewable"))
    assert "Second line" not in title


def test_get_presentation_title_for_empty_outline():
    outline = PresentationOutlineModel(slides=[])
    assert get_presentation_title_from_presentation_outline(outline) == "Untitled Presentation"


def test_slide_outline_content_is_trimmed_to_word_limit():
    assert MAX_OUTLINE_CONTENT_WORDS == 100
    content = " ".join(
        f"word{i}" for i in range(MAX_OUTLINE_CONTENT_WORDS + 3)
    )

    slide = SlideOutlineModel(content=content)

    assert count_outline_words(slide.content) == MAX_OUTLINE_CONTENT_WORDS
    assert f"word{MAX_OUTLINE_CONTENT_WORDS - 1}" in slide.content
    assert f"word{MAX_OUTLINE_CONTENT_WORDS}" not in slide.content


def test_presentation_outline_rejects_more_than_max_slides():
    with pytest.raises(ValidationError):
        PresentationOutlineModel(
            slides=[
                SlideOutlineModel(content=f"## Slide {index}")
                for index in range(MAX_NUMBER_OF_SLIDES + 1)
            ]
        )


@pytest.mark.parametrize(
    ("n_outlines", "title_slide", "target_total_slides", "expected"),
    [
        (0, True, None, 0),
        (12, True, None, 2),
        (12, False, None, 2),
        (8, True, 25, 3),
    ],
)
def test_calculate_no_of_toc_required_for_n_outlines(
    n_outlines: int,
    title_slide: bool,
    target_total_slides: int | None,
    expected: int,
):
    assert (
        get_no_of_toc_required_for_n_outlines(
            n_outlines=n_outlines,
            title_slide=title_slide,
            target_total_slides=target_total_slides,
        )
        == expected
    )


def test_get_presentation_outline_model_with_toc_inserts_expected_slide_structure():
    outline = PresentationOutlineModel(
        slides=[
            SlideOutlineModel(content="## Title slide"),
            SlideOutlineModel(content="## Market Overview"),
            SlideOutlineModel(content="## Product Strategy"),
        ]
    )

    with_toc = get_presentation_outline_model_with_toc(
        outline=outline,
        n_toc_slides=1,
        title_slide=True,
    )

    assert len(with_toc.slides) == 4
    toc_content = with_toc.slides[1].content
    assert toc_content.startswith("## Table of Contents")
    assert "Page number: 3, Title: Market Overview" in toc_content
    assert "Page number: 4, Title: Product Strategy" in toc_content


def test_extract_outline_title_uses_heading_then_sentence_then_fallback():
    assert _extract_outline_title("## Heading title\nBody") == "Heading title"
    assert _extract_outline_title("First sentence. Second sentence.") == "First sentence."
    assert _extract_outline_title(" \nline fallback\n") == "line fallback"
    assert _extract_outline_title("") == "Slide"


def test_get_images_for_slides_from_outline_deduplicates_and_filters():
    slides = [
        SlideOutlineModel(
            content=(
                "Image https://cdn.example.com/a.png and duplicate "
                "https://cdn.example.com/a.png and invalid https://example.com/nope.txt"
            )
        ),
        SlideOutlineModel(content="No URL here"),
    ]

    extracted = get_images_for_slides_from_outline(slides)

    assert extracted[0] == ["https://cdn.example.com/a.png"]
    assert extracted[1] == []
