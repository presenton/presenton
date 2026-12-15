import pytest

from utils.outline_markdown import restore_flattened_markdown, split_heading_line


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        (
            "Challenges and Blockers — a review of the quarter's issues: support "
            "queue averaged 5.2 hours. Each issue has an owner.",
            (
                "Challenges and Blockers",
                "a review of the quarter's issues: support queue averaged 5.2 "
                "hours. Each issue has an owner.",
            ),
        ),
        (
            "Streets Transformed: Cyclists in Amsterdam, Copenhagen, and Paris In "
            "Amsterdam, cyclists cross the Amstel on dedicated bridges.",
            (
                "Streets Transformed: Cyclists in Amsterdam, Copenhagen, and Paris",
                "In Amsterdam, cyclists cross the Amstel on dedicated bridges.",
            ),
        ),
        (
            "From Hours to Light Curves The 2290 hours translate into coverage.",
            ("From Hours to Light Curves", "The 2290 hours translate into coverage."),
        ),
        (
            "Bloom and Pour Pour 60 g of water over the grounds and wait.",
            ("Bloom and Pour", "Pour 60 g of water over the grounds and wait."),
        ),
        ("Results: 5 - 10% Growth", ("Results: 5 - 10% Growth", "")),
        ("Where We Stand", ("Where We Stand", "")),
    ],
)
def test_split_heading_line(text, expected):
    assert split_heading_line(text) == expected


def test_restore_flattened_markdown_splits_inline_headings_and_numbered_lists():
    content = (
        "## Brewing Steps ## Method 1. Rinse the filter. 2. Add 20 g coffee. "
        "3. Pour in slow spirals."
    )

    assert restore_flattened_markdown(content) == (
        "## Brewing Steps\n\n## Method\n\n"
        "1. Rinse the filter.\n2. Add 20 g coffee.\n3. Pour in slow spirals."
    )


def test_restore_flattened_markdown_leaves_plain_paragraphs_alone():
    content = "Revenue grew 12% this quarter, from $4.2M to $4.5M."

    assert restore_flattened_markdown(content) == content



def test_strip_trailing_separators_is_linear_and_matches_old_behaviour():
    import time

    from utils.outline_markdown import _strip_trailing_separators

    assert _strip_trailing_separators("Q4 Review — | ") == "Q4 Review"
    assert _strip_trailing_separators("Report:\t;,-") == "Report"
    assert _strip_trailing_separators("Plain title") == "Plain title"
    started = time.perf_counter()
    _strip_trailing_separators("x" + "\t" * 200_000 + "x")
    _strip_trailing_separators("x" + " -" * 100_000)
    assert time.perf_counter() - started < 0.5
