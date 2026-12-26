"""
Median Indicator Tests
======================
*Created on 2026-12-22 by bari_is*
*Copyright (C) 2026*
*For COPYING and LICENSE details, please refer to the LICENSE file*

Verify the rolling median of closes and log returns during warm-up
and after the window fills. Check invalid window sizes and prices.
"""

from math import isnan, log

import pytest

from agi.engineer.indicators.statistics import Median


@pytest.mark.parametrize(
    ("period", "expected"),
    [(1, [9, 2, 4, 1]), (2, [None, 5.5, 3, 2.5]), (3, [None, None, 4, 2])],
)
def test_median_tracks_trailing_closes(period: int, expected: list[float | None]) -> None:
    """Check warm-up and eviction of old closes.

    Parameters
    ----------
    period : int
        Window length in closes.
    expected : list[float | None]
        Median after each bar, with None marking warm-up.
    """
    indicator = Median(period=period)
    for close, value in zip([9, 2, 4, 1], expected, strict=True):
        indicator.update_bar(5, 10, 0, close)
        if value is None:
            assert not indicator.initialized
            assert isnan(indicator.value)
        else:
            assert indicator.initialized
            assert indicator.value == value


def test_median_rejects_empty_window() -> None:
    """Reject a window with no observations."""
    with pytest.raises(ValueError, match="period must be at least 1"):
        Median(period=0)


def test_log_return_median_uses_one_extra_close() -> None:
    """Check the baseline, natural logarithm and rolling two-return median."""
    indicator = Median(period=2, log_returns=True)
    indicator.update_bar(100, 100, 100, 100)
    assert isnan(indicator.latest)
    indicator.update_bar(200, 200, 200, 200)
    assert indicator.latest == pytest.approx(log(2))
    assert not indicator.initialized
    assert isnan(indicator.value)

    indicator.update_bar(100, 100, 100, 100)
    assert indicator.initialized
    assert indicator.latest == pytest.approx(-log(2))
    assert indicator.value == pytest.approx(0)
    indicator.update_bar(100, 100, 100, 100)
    assert indicator.value == pytest.approx(-log(2) / 2)


@pytest.mark.parametrize("close", [0.0, -1.0])
def test_log_returns_require_positive_closes(close: float) -> None:
    """Reject invalid prices before computing a return.

    Parameters
    ----------
    close : float
        Nonpositive closing price.
    """
    indicator = Median(log_returns=True)
    with pytest.raises(ValueError, match="positive closing prices"):
        indicator.update_bar(close, close, close, close)
