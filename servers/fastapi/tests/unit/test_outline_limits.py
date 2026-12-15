from models.presentation_outline_model import PresentationOutlineModel
from utils.outline_limits import normalize_outline_payload


def test_normalize_outline_payload_unwraps_json_encoded_slides_response():
    payload = {
        "slides": '{"slides":[{"content":"## Intro\\nA valid outline"}]}'
    }

    normalized = normalize_outline_payload(payload, max_slides=10)
    outline = PresentationOutlineModel.model_validate(normalized)

    assert [slide.content for slide in outline.slides] == ["## Intro\nA valid outline"]


def test_normalize_outline_payload_accepts_json_encoded_slides_array():
    payload = {"slides": '[{"content":"## Intro"}]'}

    normalized = normalize_outline_payload(payload, max_slides=10)

    assert normalized["slides"] == [{"content": "## Intro"}]


def test_normalize_outline_payload_leaves_non_json_slides_for_validation():
    payload = {"slides": "not JSON"}

    assert normalize_outline_payload(payload, max_slides=10) == payload


def test_normalize_outline_payload_restores_markdown_written_on_one_line():
    payload = {
        "slides": [
            {
                "content": (
                    "## Tarnbrook Cycles: Cargo Bicycle Shipments, 2024–2026  "
                    "Tarnbrook Cycles builds cargo bicycles. Annual shipments rose "
                    "to 7,640 in 2026.  | Year | Bikes shipped | |---:|---:| "
                    "| 2024 | 5,900 | | 2025 | 6,800 | | 2026 | 7,640 |"
                )
            },
            {
                "content": (
                    "## Quarterly Team Review: Q4 2026 - Delivered onboarding "
                    "redesign two weeks early. - Reduced support backlog by 18%."
                )
            },
            {
                "content": (
                    "## Quarterly Team ReviewThe team closed the quarter with "
                    "strong results. Three releases shipped on schedule."
                )
            },
        ]
    }

    outline = PresentationOutlineModel.model_validate(
        normalize_outline_payload(payload, max_slides=10)
    )

    assert [slide.content for slide in outline.slides] == [
        "## Tarnbrook Cycles: Cargo Bicycle Shipments, 2024–2026\n\n"
        "Tarnbrook Cycles builds cargo bicycles. Annual shipments rose to 7,640 "
        "in 2026.\n\n"
        "| Year | Bikes shipped |\n|---:|---:|\n| 2024 | 5,900 |\n"
        "| 2025 | 6,800 |\n| 2026 | 7,640 |",
        "## Quarterly Team Review: Q4 2026\n\n"
        "- Delivered onboarding redesign two weeks early.\n"
        "- Reduced support backlog by 18%.",
        "## Quarterly Team Review\n\n"
        "The team closed the quarter with strong results. Three releases shipped "
        "on schedule.",
    ]


def test_normalize_outline_payload_keeps_multiline_markdown_unchanged():
    content = "## Pricing  \nPlans start at $10 - $20 - $30 per seat.\n\n| a | b |"
    payload = {"slides": [{"content": content}]}

    assert normalize_outline_payload(payload, max_slides=10)["slides"] == [
        {"content": content}
    ]


def test_normalize_outline_payload_drops_slide_count_commentary():
    payload = {
        "slides": [
            {
                "content": (
                    "## 2026 Annual Summary — Quillfeather Bakery, Osterveld "
                    "Observatory, Corrigan Tea House With only 3 slides, this would "
                    "be too long. Instead use: ## 2026 Annual Summary"
                )
            },
            {"content": "## Footprint\nWith only 3 stores, the bakery sold 24,100 loaves."},
        ]
    }

    normalized = normalize_outline_payload(payload, max_slides=10)

    assert [slide["content"] for slide in normalized["slides"]] == [
        "## 2026 Annual Summary — Quillfeather Bakery, Osterveld Observatory, "
        "Corrigan Tea House",
        "## Footprint\nWith only 3 stores, the bakery sold 24,100 loaves.",
    ]
