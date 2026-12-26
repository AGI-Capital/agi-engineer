# Copyright (C) 2026 AGI Capital
"""
Shuffle Screening
=================
*Created on 2026-12-24 by AGI Capital*
*Copyright (C) 2026 AGI Capital*
*For COPYING and LICENSE details, please refer to the LICENSE file*

Compare completed strategies with fresh runs on resampled OHLCV bars.
"""

from collections.abc import Callable, Sequence
from copy import deepcopy
from datetime import date
from functools import partial
from math import ceil
from typing import Literal, get_args

import numpy as np
import polars as pl
from agi.backtest import BacktestConfig, Strategy, prepare_bars, run_strategies
from numpy.typing import NDArray

from agi.engineer.metrics import ReturnBenchmark, ReturnComparison
from agi.engineer.runtime import StrategyRun
from agi.engineer.strategies.catalog import constructor_parameters

ShuffleMethod = Literal["permutation", "block_shuffle", "bootstrap", "block_bootstrap"]


def sample_bar_indices(bar_count: int, *, method: ShuffleMethod, block_size: int, seed: int) -> NDArray[np.int64]:
    """Draw one chronological source index for each destination timestamp.

    Parameters
    ----------
    bar_count : int
        Number of bars per symbol.
    method : ShuffleMethod
        Sampling rule for individual bars or contiguous blocks.
    block_size : int
        Number of consecutive bars per block for the block methods.
    seed : int
        Seed for this draw.

    Returns
    -------
    NDArray[np.int64]
        Source indices shared by all symbols and OHLCV fields.

    Raises
    ------
    ValueError
        If the method is unknown or the block size precludes shuffling.
    """
    rng = np.random.default_rng(seed)
    if method == "permutation":
        return rng.permutation(bar_count)
    if method == "bootstrap":
        return rng.integers(bar_count, size=bar_count)
    if method not in {"block_shuffle", "block_bootstrap"}:
        raise ValueError(f"Unknown shuffle method {method!r}. Expected one of {get_args(ShuffleMethod)}.")
    if not 1 <= block_size < bar_count:
        raise ValueError(f"Expected block_size to be positive and smaller than the bar count ({bar_count}).")

    offsets = np.arange(block_size)
    if method == "block_shuffle":
        starts = rng.permutation(np.arange(0, bar_count, block_size))
        indices = starts[:, None] + offsets
        # A short final block can land anywhere in the permutation.
        return indices[indices < bar_count]
    starts = rng.integers(bar_count - block_size + 1, size=ceil(bar_count / block_size))
    return (starts[:, None] + offsets).ravel()[:bar_count]


def replay_factory(run: StrategyRun) -> Callable[[], Strategy]:
    """Recreate a strategy without carrying over indicators or account state.

    Parameters
    ----------
    run : StrategyRun
        Completed run with its original strategy and recorded parameters.

    Returns
    -------
    Callable[[], Strategy]
        Constructor for one independent simulation.

    Raises
    ------
    ValueError
        If the run lacks constructor settings needed to reproduce the strategy.
    """
    strategy = run.strategy
    if hasattr(strategy, "fresh_instance"):
        return strategy.fresh_instance
    cls = type(strategy)
    if cls.__init__ is Strategy.__init__:
        return lambda: cls(config=deepcopy(strategy.config))
    unrecorded = [p.name for p in constructor_parameters(cls) if p.name not in run.parameters]
    if unrecorded:
        raise ValueError(f"Cannot rerun {run.strategy_id}. Record parameters {unrecorded} in the catalog or implement fresh_instance().")
    return partial(cls, **run.parameters)


def run_shuffle_strategy(
    prices: pl.DataFrame,
    start: date | str,
    end: date | str,
    config: BacktestConfig | None = None,
    frequency: Literal["daily", "hourly", "30minute", "15minute", "5minute", "minute"] = "daily",
    calendar: str = "NASDAQ",
    bar_stamp: Literal["open", "close"] = "close",
    nsim: int = 500,
    seed: int = 42,
    *,
    actual_runs: StrategyRun | Sequence[StrategyRun],
    method: ShuffleMethod = "permutation",
    block_size: int = 5,
) -> list[ReturnComparison]:
    """Rank observed net returns against reruns on shuffled price histories.

    Each simulation applies the same order to all symbols, moving each bar's
    open, high, low, close and volume together. Timestamps stay fixed. Fresh
    strategy instances recompute signals and orders on the resampled data.

    Parameters
    ----------
    prices : pl.DataFrame
        Original timezone-aware OHLCV history.
    start, end : date or str
        Inclusive dates of the original backtest.
    config : BacktestConfig or None, default None
        Override simulation settings. By default each strategy uses its
        original account settings, including fees and fill timing.
    frequency : str, default "daily"
        Original bar interval.
    calendar : str, default "NASDAQ"
        Original exchange calendar.
    bar_stamp : {"open", "close"}, default "close"
        Timestamp convention of the original prices.
    nsim : int, default 500
        Number of shuffled histories per strategy.
    seed : int, default 42
        First shuffle seed. Each simulation increments it by one, leaving
        any seed recorded in the strategy parameters unchanged.
    actual_runs : StrategyRun or sequence of StrategyRun
        Completed runs from ``execute_strategies``. Strategies with settings
        outside their recorded constructor parameters can implement
        ``fresh_instance()`` to return a new, unstarted strategy for each draw.
    method : {"permutation", "block_shuffle", "bootstrap", "block_bootstrap"}, default "permutation"
        Permutation uses every bar once. Block shuffle permutes disjoint
        blocks, including a possible short final block. Bootstrap samples
        bars with replacement. Block bootstrap draws contiguous windows
        with replacement and trims the last draw to the original length.
    block_size : int, default 5
        Bars per block for either block method. Must be positive and
        smaller than the number of bars per symbol.

    Returns
    -------
    list[ReturnComparison]
        One comparison per input run in order. Exceedances include ties.

    Raises
    ------
    ValueError
        If there are no runs or simulations, the input bars do not match
        the runs, or constructor parameters were not recorded.
    """
    observed = [actual_runs] if isinstance(actual_runs, StrategyRun) else actual_runs
    if not observed:
        raise ValueError("Expected at least one completed strategy run.")
    if nsim < 1:
        raise ValueError("Expected nsim to be at least 1.")
    if frequency == "daily" and bar_stamp != "close":
        raise ValueError("Daily bars represent session dates. Use bar_stamp='close'.")

    bars = prepare_bars(
        prices,
        start=str(start),
        end=str(end),
        frequency=frequency,
        calendar=calendar,
        bar_stamp=bar_stamp,
        stamp_at_close=bar_stamp == "open",
    )
    timestamps = next(iter(bars.values()))["timestamps"]
    symbols = {symbol for run in observed for symbol in run.symbols}
    missing = symbols.difference(bars)
    if missing:
        raise ValueError(f"Expected prices for all strategy symbols. Missing {sorted(missing)}.")
    bars = {symbol: columns for symbol, columns in bars.items() if symbol in symbols}

    groups: dict[BacktestConfig, list[int]] = {}
    for index, run in enumerate(observed):
        if not np.array_equal(run.equity_timestamps, timestamps):
            raise ValueError("Expected shuffled prices and completed runs to use the same equity timestamps.")
        account = run.config if config is None else config
        groups.setdefault(account, []).append(index)

    factories = [replay_factory(run) for run in observed]
    returns: list[list[float]] = [[] for _ in observed]
    for simulation_seed in range(seed, seed + nsim):
        order = sample_bar_indices(len(timestamps), method=method, block_size=block_size, seed=simulation_seed)
        shuffled = {
            symbol: {field: values if field == "timestamps" else values[order] for field, values in columns.items()}
            for symbol, columns in bars.items()
        }
        for account, indices in groups.items():
            strategies = [(factories[i](), observed[i].symbols) for i in indices]
            portfolios = run_strategies(strategies=strategies, data=shuffled, config=account, bar_stamp="close", keep_curves=False)
            for index, portfolio in zip(indices, portfolios, strict=True):
                returns[index].append(portfolio.metrics.total_return_pct)

    return [ReturnBenchmark(sample).compare(run.portfolio.metrics.total_return_pct) for run, sample in zip(observed, returns, strict=True)]
