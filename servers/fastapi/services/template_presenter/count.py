import math

MIN_PRESENTER_LAYOUTS = 3
MAX_PRESENTER_LAYOUTS = 10


def presenter_layout_count(slide_count: int) -> int:
    """How many presenter layouts to design for a deck of `slide_count` slides.

    20% of the slides, rounded half up (not banker's rounding), clamped to 3..10.
    """
    return min(
        MAX_PRESENTER_LAYOUTS,
        max(MIN_PRESENTER_LAYOUTS, math.floor(0.2 * slide_count + 0.5)),
    )
