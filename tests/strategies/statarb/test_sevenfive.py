"""
SevenFive Strategy Tests
========================
*Created on 2026-12-23 by bari_is*
*Copyright (C) 2026*
*For COPYING and LICENSE details, please refer to the LICENSE file*

Check how SevenFive turns daily log returns into long and short trades.
Verify signal exits and next-open fills using the strategy runner.
"""

import numpy as np
import pytest
from agi.backtest import BacktestConfig, run_strategies

from agi.engineer.strategies.statarb import SevenFive


@pytest.mark.parametrize(
    ("long", "short", "prices", "expected"),
    [
        (True, True, [100, 110, 118, 120, 120, 124, 130, 130, 130, 130], [(1, 4, 6), (-1, 7, 8)]),
        (True, False, [100, 110, 118, 120, 120, 124, 130, 138], [(1, 4, 6)]),
        (False, True, [100, 110, 118, 120, 120, 124, 130, 130, 130], [(-1, 6, 8)]),
        (True, True, [100, 100, 100, 100, 100], []),
    ],
)
def test_sevenfive_signal_exits_with_next_open_fills(
    long: bool, short: bool, prices: list[int], expected: list[tuple[int, int, int]]
) -> None:
    """Check entries and signal exits when rising prices yield smaller returns.

    Parameters
    ----------
    long : bool
        Whether long entries are enabled.
    short : bool
        Whether short entries are enabled.
    prices : list[int]
        Daily prices used for both opens and closes.
    expected : list[tuple[int, int, int]]
        Direction and zero-based entry and exit fill indices for each trade.
    """
    close = np.array(prices, dtype=float)
    bars = {
        "timestamps": np.arange(len(close), dtype=np.int64) * 86_400_000_000_000,
        "open": close,
        "high": close + 1,
        "low": close - 1,
        "close": close,
        "volume": np.full_like(close, 10_000),
    }
    (run,) = run_strategies(
        strategies=[SevenFive(n_days=3, long=long, short=short)],
        data={"AAPL": bars},
        config=BacktestConfig(fill_timing="next_bar_open"),
        bar_stamp="close",
    )

    trades = run.result.trades()
    assert [(t.direction, t.entry_idx, t.exit_idx) for t in trades] == expected
    assert all(t.exit_reason == "Signal" for t in trades)
