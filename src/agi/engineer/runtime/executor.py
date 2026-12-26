# Copyright (C) 2026 AGI Capital
"""
Independent Strategy Execution
==============================
*Created on 2026-12-23 by bari_is*
*Copyright (C) 2026 AGI Capital*
*For COPYING and LICENSE details, please refer to the LICENSE file*

Run multiple trading strategies against the same exchange sessions.
Each strategy receives a separate account and can trade a selected
subset of the available instruments.
"""

from collections.abc import Sequence
from datetime import date
from typing import Literal

import polars as pl
from agi.backtest import BacktestConfig, Strategy, prepare_bars, run_strategies

from agi.engineer.metrics.annualization import DAY_NS, annualization_basis
from agi.engineer.strategies.catalog import describe_strategy, discover_strategies

from .results import StrategyRun


def execute_strategies(
    *,
    strategies: Sequence[Strategy | tuple[Strategy, Sequence[str]]],
    prices: pl.DataFrame,
    start: date | str,
    end: date | str,
    config: BacktestConfig,
    frequency: Literal["daily", "hourly", "30minute", "15minute", "5minute", "minute"] = "daily",
    calendar: str = "NASDAQ",
    bar_stamp: Literal["open", "close"] = "close",
) -> list[StrategyRun]:
    """Run strategies on complete, timezone-aware OHLCV data for inclusive dates.

    Parameters
    ----------
    strategies : Sequence[Strategy | tuple[Strategy, Sequence[str]]]
        Supply a fresh instance per entry. A bare instance receives all
        symbols. Pair an instance with a nonempty sequence of distinct
        symbols to restrict the instruments it can trade.
    prices : pl.DataFrame
        Shared OHLCV rows with a symbol and a timezone-aware timestamp.
        Each symbol must cover every expected bar in the selected sessions.
    start : date or str
        First calendar date to include, as a date or ``YYYY-MM-DD``.
    end : date or str
        Last calendar date to include, as a date or ``YYYY-MM-DD``.
    config : BacktestConfig
        Capital, costs and execution rules for each independent account.
    frequency : {"daily", "hourly", "30minute", "15minute", "5minute", "minute"}, default "daily"
        Interval shared by the batch. Each catalog strategy must allow it.
    calendar : str, default "NASDAQ"
        Exchange calendar used to check session dates and intraday intervals.
    bar_stamp : {"open", "close"}, default "close"
        Edge identified by the input timestamps. Use ``"close"`` for daily
        session dates. Intraday opening times are converted to exchange
        closing times, including the last interval of a shortened session.

    Returns
    -------
    list[StrategyRun]
        Native results in input order. Registered strategies retain effective
        constructor parameters. Each run also exposes the original instance.

    Raises
    ------
    ValueError
        If the batch is empty, instances are reused, or prices, symbols
        or bar frequency do not meet the strategy and calendar requirements.
    """
    if not strategies:
        raise ValueError("Expected at least one strategy.")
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
    catalog = {strategy: strategy_id for strategy_id, strategy in discover_strategies().items()}
    entries = []
    inputs = []
    seen = set()
    for item in strategies:
        strategy, symbols = item if isinstance(item, tuple) else (item, tuple(bars))
        if id(strategy) in seen:
            raise ValueError("Supply a separate strategy instance for each run.")
        seen.add(id(strategy))
        if isinstance(symbols, str) or not symbols or len(set(symbols)) != len(symbols) or set(symbols).difference(bars):
            raise ValueError(f"Expected a nonempty list of distinct symbols from {list(bars)}.")
        strategy_id = catalog.get(type(strategy))
        parameters = {}
        if strategy_id:
            description = describe_strategy(strategy_id)
            if description.frequency and frequency != description.frequency:
                raise ValueError(f"{description.name} requires {description.frequency} bars.")
            if description.instruments is not None and len(symbols) != description.instruments:
                raise ValueError(f"{description.name} requires exactly {description.instruments} instrument(s) per run.")
            for spec in description.parameters:
                if spec.name in strategy.config.params:
                    parameters[spec.name] = strategy.config.params[spec.name]
                elif hasattr(strategy, spec.name):
                    parameters[spec.name] = getattr(strategy, spec.name)
        inputs.append((strategy_id or type(strategy).__name__, parameters))
        entries.append((strategy, tuple(symbols)))

    portfolios = run_strategies(strategies=entries, data=bars, config=config, bar_stamp="close")
    # prepare_bars validates every symbol against the same exchange schedule.
    timestamps = next(iter(bars.values()))["timestamps"]
    timestamps.setflags(write=False)
    elapsed_days = (int(timestamps[-1]) - int(timestamps[0])) / DAY_NS
    periods_per_year = annualization_basis(timestamps, config)
    runs = []
    for (strategy, symbols), (strategy_id, parameters), portfolio in zip(entries, inputs, portfolios, strict=True):
        runs.append(
            StrategyRun(
                strategy=strategy,
                strategy_id=strategy_id,
                parameters=parameters,
                symbols=symbols,
                config=config,
                portfolio=portfolio,
                elapsed_days=elapsed_days,
                periods_per_year=periods_per_year,
                equity_timestamps=timestamps,
            )
        )
    return runs
