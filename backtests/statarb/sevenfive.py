"""
Long-Only SevenFive Backtest
============================
*Created on 2026-12-23 by bari_is*
*Copyright (C) 2026*
*For COPYING and LICENSE details, please refer to the LICENSE file*

Run SevenFive on daily MSFT prices with a 50-return window and
next-open fills. Print the strategy settings, costs and performance metrics.
"""

from __future__ import annotations

from datetime import date

from agi.backtest import BacktestConfig
from agi.data.market import fetch_bars

from agi.engineer.ensemble.screening.monkey import run_monkey_strategy
from agi.engineer.runtime import execute_strategies
from agi.engineer.strategies.statarb import SevenFive

symbol = "MSFT"
start = date(2020, 1, 1)
end = date(2026, 3, 31)
prices = fetch_bars(provider="yahoo", symbols=[symbol], start=start, end=end)

config = BacktestConfig(
    initial_capital=10_000,
    fees=0.0,
    slippage=0.0,
    apply_slippage=False,
    fill_timing="next_bar_open",
    periods_per_year=252,
    risk_free_rate=0.0,
)
(run,) = execute_strategies(strategies=[SevenFive(n_days=50, short=False)], prices=prices, start=start, end=end, config=config)

print(f"{symbol} | {run.parameters} | Fees: {config.fees} | Slippage: {config.slippage}")
print(run.result.metrics)


run_monkey_strategy(prices=prices, start=start, end=end, config=config, frequency="daily", nsim=100, long=True, short=True, actual_runs=run)
