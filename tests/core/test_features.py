# Copyright (C) 2026 AGI Capital
"""
Grouped Feature Tests
=====================
*Created on 2026-12-22 by bari_is*
*Copyright (C) 2026 AGI Capital*
*For COPYING and LICENSE details, please refer to the LICENSE file*

Check that moving averages follow each instrument's own price history
when rows for different instruments are interleaved.
"""

import polars as pl
from polars.testing import assert_frame_equal

from agi.engineer import compute_features


def test_moving_average_keeps_interleaved_assets_separate() -> None:
    """Check the first valid two-bar average for each interleaved symbol."""
    prices = pl.DataFrame(
        {
            "symbol": ["A", "B", "A", "B"],
            "open": [9.0, 99.0, 10.0, 100.0],
            "high": [11.0, 102.0, 15.0, 121.0],
            "low": [8.0, 98.0, 9.0, 99.0],
            "close": [10.0, 100.0, 14.0, 120.0],
            "volume": [100, 200, 150, 300],
        },
    )

    result = compute_features(
        prices,
        [{"name": "sma", "params": {"period": 2}, "output": "sma_2"}],
        group_col="symbol",
        calendar=None,
    )

    expected = prices.with_columns(pl.Series("sma_2", [None, None, 12.0, 110.0]))
    assert_frame_equal(result, expected)
