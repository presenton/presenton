import pytest

from services.template_presenter.count import presenter_layout_count


@pytest.mark.parametrize(
    "n,k",
    [(0, 3), (1, 3), (8, 3), (17, 3), (18, 4), (30, 6), (50, 10), (60, 10), (200, 10)],
)
def test_presenter_layout_count(n, k):
    assert presenter_layout_count(n) == k
