"""
Seeded Monkey Backtests and Strategy Comparison
===============================================
*Created on 2026-12-23 by bari_is*
*Copyright (C) 2026*
*For COPYING and LICENSE details, please refer to the LICENSE file*

Summarize 100 random trading runs on daily MSFT prices from Yahoo.
Then compare two SevenFive lookbacks and a seeded Monkey strategy on
one synthetic price series with fees and slippage.
"""

from __future__ import annotations

from datetime import date
from statistics import mean, median

from agi.backtest import BacktestConfig
from agi.data.market import fetch_bars

from agi.engineer.runtime import execute_strategies
from agi.engineer.strategies.other import Monkey

symbol = "MSFT"
start = date(2020, 1, 1)
end = date(2026, 3, 31)
n_runs = 100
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
runs = execute_strategies(
    strategies=[Monkey(seed=seed) for seed in range(n_runs)],
    prices=prices,
    start=start,
    end=end,
    config=config,
)

returns = [run.result.metrics.total_return_pct for run in runs]
print(f"{symbol} | {len(runs)} Monkey runs | {start} to {end}")
print(f"Fees: {config.fees} | Slippage: {config.slippage}")
print(f"Total return | Mean: {mean(returns):.2f}% | Median: {median(returns):.2f}%")
print(f"Worst: {min(returns):.2f}% | Best: {max(returns):.2f}%")

from datetime import date

from agi.backtest import BacktestConfig
from agi.data import fetch_bars

from agi.engineer.runtime import execute_strategies
from agi.engineer.strategies import create_strategy, describe_strategy, list_strategies
from agi.engineer.strategies.other import Monkey

print(list_strategies())
print(describe_strategy("statarb.sevenfive"))

start = date(2025, 2, 18)
end = date(2025, 4, 17)
prices = fetch_bars("synthetic", ["MSFT"], start, end)
runs = execute_strategies(
    strategies=[
        create_strategy("statarb.sevenfive", n_days=20),
        create_strategy("statarb.sevenfive", n_days=30),
        Monkey(seed=42),
    ],
    prices=prices,
    start=start,
    end=end,
    calendar="NASDAQ",    
    config=BacktestConfig(
        initial_capital=10_000,
        fees=0.001,
        slippage=0.0005,
        apply_slippage=True,
        fill_timing="next_bar_open",
        periods_per_year=252,
    ),
)
for run in runs:
    print(run.strategy_id, run.parameters, run.result.metrics.total_return_pct)
