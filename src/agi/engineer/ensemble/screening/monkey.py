# Copyright (C) 2026 AGI Capital
"""
Monkey Screening
================
*Created on 2026-12-23 by bari_is*
*Copyright (C) 2026*
*For COPYING and LICENSE details, please refer to the LICENSE file*

Compare completed strategy runs with random trading on the same bars.
"""

from collections.abc import Sequence
from datetime import date
from functools import partial
from typing import Literal

import numpy as np
import polars as pl
from agi.backtest import BacktestConfig

from agi.engineer.metrics import MonkeyBenchmark, MonkeyTestResult
from agi.engineer.runtime import StrategyRun, execute_strategies
from agi.engineer.strategies.other import Monkey
from agi.engineer.strategies.other.holding_periods import Holding, trade_holdings


def run_monkey_strategy(
    prices: pl.DataFrame,
    start: date | str,
    end: date | str,
    config: BacktestConfig | None = None,
    frequency: Literal["daily", "hourly", "30minute", "15minute", "5minute", "minute"] = "daily",
    calendar: str = "NASDAQ",
    bar_stamp: Literal["open", "close"] = "close",
    nsim: int = 500,
    long: bool | None = None,
    short: bool | None = None,
    seed: int = 42,
    *,
    actual_runs: StrategyRun | Sequence[StrategyRun],
    match_holding_period: bool = True,
) -> list[MonkeyTestResult]:
    """Rank completed strategies against random trading on the same bars.

    By default, trades still held at the end stay anchored to the last
    bar. Other trades are shuffled and placed without overlap on each
    symbol. Both modes use half the account per entry.

    Parameters
    ----------
    prices : pl.DataFrame
        Same OHLCV history used for the completed runs.
    start, end : date or str
        Inclusive dates of the original backtest.
    config : BacktestConfig or None, default None
        Override the simulation settings. By default each comparison uses
        its completed run's account and execution settings.
    frequency : str, default "daily"
        Original bar interval.
    calendar : str, default "NASDAQ"
        Original exchange calendar.
    bar_stamp : {"open", "close"}, default "close"
        Timestamp convention of the input prices.
    nsim : int, default 500
        Number of random accounts per benchmark.
    long, short : bool or None, default None
        Matched trades keep their executed directions. Unmatched trades
        use the strategy's allowed directions, defaulting to both when
        unspecified. Disabling one side forces the other.
    seed : int, default 42
        First seed. Each subsequent simulation increments it by one.
    actual_runs : StrategyRun or sequence of StrategyRun
        One or more completed accounts returned by ``execute_strategies``.
        Only the Monkey strategies run during screening.
    match_holding_period : bool, default True
        Match each run's trade count and individual durations in trading
        bars per symbol. Set to False to draw entries and exits independently
        on eligible bars, allowing both count and duration to vary.

    Returns
    -------
    list[MonkeyTestResult]
        One comparison of total return per input run in the same order.
        Runs with the same config object, symbols and trading constraints
        share a benchmark. The p-values have no selection adjustment.

    Raises
    ------
    ValueError
        If the input is empty, the simulation count is nonpositive, both
        directions are disabled, timestamps differ or the executed trades
        cannot reproduce the requested holding periods.
    """
    observed = [actual_runs] if isinstance(actual_runs, StrategyRun) else actual_runs
    if not observed:
        raise ValueError("Expected at least one completed strategy run.")
    if nsim < 1:
        raise ValueError("Expected nsim to be at least 1.")
    if long is False and short is False:
        raise ValueError("Enable at least one Monkey direction with long=True or short=True.")
    direction = None
    if long is False:
        direction = -1
    elif short is False:
        direction = 1
    timestamps = observed[0].equity_timestamps
    if timestamps is None or any(not np.array_equal(run.equity_timestamps, timestamps) for run in observed[1:]):
        raise ValueError("Expected completed runs with the same equity timestamps from execute_strategies.")

    benchmarks: dict[tuple[BacktestConfig, tuple[str, ...], tuple[Holding, ...] | tuple[bool, bool]], MonkeyBenchmark] = {}
    results = []
    for run in observed:
        account = run.config if config is None else config
        if match_holding_period:
            holdings = trade_holdings(run.result.trades(), direction=direction)
            create_monkey = partial(Monkey.from_holdings, holdings=holdings, bar_count=len(timestamps), config=account)
            key = (account, run.symbols, holdings)
        else:
            holdings = None
            if direction is None:
                allow_long = getattr(run.strategy, "long", True) if long is None else long
                allow_short = getattr(run.strategy, "short", True) if short is None else short
            else:
                allow_long, allow_short = direction == 1, direction == -1
            create_monkey = partial(Monkey, long=allow_long, short=allow_short)
            key = (account, run.symbols, (allow_long, allow_short))
        if key not in benchmarks:
            # Retain only returns between batches, even for thousands of simulations.
            returns = []
            batch_size = 500
            for offset in range(0, nsim, batch_size):
                seeds = range(seed + offset, seed + min(offset + batch_size, nsim))
                simulations = execute_strategies(
                    strategies=[(create_monkey(seed=i), run.symbols) for i in seeds],
                    prices=prices,
                    start=start,
                    end=end,
                    calendar=calendar,
                    config=account,
                    frequency=frequency,
                    bar_stamp=bar_stamp,
                )
                if not np.array_equal(simulations[0].equity_timestamps, timestamps):
                    raise ValueError("Expected Monkey simulations and completed runs to use the same equity timestamps.")
                for simulation_seed, simulation in zip(seeds, simulations, strict=True):
                    if holdings is not None and trade_holdings(simulation.result.trades()) != holdings:
                        raise ValueError(
                            f"Monkey seed {simulation_seed} failed to match the observed trades and holding periods. "
                            "Check order rejections, risk exits and fill settings."
                        )
                    returns.append(simulation.portfolio.metrics.total_return_pct)
                del simulations
            benchmarks[key] = MonkeyBenchmark(returns)
        results.append(benchmarks[key].compare(run.portfolio.metrics.total_return_pct))
    return results
