# Copyright (C) 2026 AGI Capital
"""
Shuffle Screening Tests
=======================
*Created on 2026-12-24 by AGI Capital*
*Copyright (C) 2026 AGI Capital*
*For COPYING and LICENSE details, please refer to the LICENSE file*

Check the bars delivered to strategies and compare seeded simulations
with independent backtests on known price permutations.
"""

from datetime import UTC, datetime, timedelta
from statistics import mean, stdev

import numpy as np
import polars as pl
import pytest
from agi.backtest import BacktestConfig, Strategy, StrategyConfig, StrategyContext

from agi.engineer.ensemble.screening import run_shuffle_strategy
from agi.engineer.runtime import execute_strategies
from agi.engineer.strategies.other import Monkey
from agi.engineer.strategies.statarb import SevenFive

START = "2025-02-03"
END = "2025-02-14"


@pytest.fixture
def prices() -> pl.DataFrame:
    """Build two complete weeks of distinct bars for two symbols.

    Returns
    -------
    pl.DataFrame
        Chronological bars grouped by symbol.
    """
    close = np.array([100, 103, 101, 109, 105, 107, 111, 106, 112, 110])
    bars = pl.DataFrame({
        "symbol": "MSFT",
        "timestamp": [datetime(2025, 2, day, tzinfo=UTC) for day in (3, 4, 5, 6, 7, 10, 11, 12, 13, 14)],
        "close": close,
        "volume": np.arange(10_000, 10_010),
    })
    other = bars.with_columns(symbol=pl.lit("AAPL"), close=300 - pl.col("close"), volume=2 * pl.col("volume"))
    return bars.vstack(other).with_columns(open=pl.col("close") - 1, high=pl.col("close") + 2, low=pl.col("close") - 3)


@pytest.mark.parametrize(
    ("method", "order"),
    [
        ("permutation", [5, 6, 0, 7, 3, 2, 4, 9, 1, 8]),
        ("block_shuffle", [9, 6, 7, 8, 3, 4, 5, 0, 1, 2]),
        ("bootstrap", [0, 7, 6, 4, 4, 8, 0, 6, 2, 0]),
        ("block_bootstrap", [0, 1, 2, 6, 7, 8, 5, 6, 7, 3]),
    ],
)
def test_whole_bars_move_together_on_the_original_clock(prices: pl.DataFrame, method: str, order: list[int]) -> None:
    """Inspect actual strategy callbacks on unsorted, multi-symbol input.

    Parameters
    ----------
    prices : pl.DataFrame
        Ten bars per symbol.
    method : str
        Resampling rule to exercise.
    order : list[int]
        Source rows for seed 42, including the partial block where applicable.
    """
    observers = []

    class Observe(Strategy):
        """Record all fields delivered by the native portfolio runner."""

        def __init__(self) -> None:
            """Keep separate histories for the actual and simulated accounts."""
            super().__init__()
            self.seen = {"MSFT": [], "AAPL": []}
            observers.append(self)

        def on_bar(self, ctx: StrategyContext) -> None:
            """Record a bar with its timestamp.

            Parameters
            ----------
            ctx : StrategyContext
                Current symbol and bar.
            """
            self.seen[ctx.symbol].append(ctx.bar)

    bars = prices.reverse()
    (run,) = execute_strategies(strategies=[Observe()], prices=bars, start=START, end=END, config=BacktestConfig())
    (result,) = run_shuffle_strategy(bars, START, END, actual_runs=run, method=method, block_size=3, nsim=1, seed=42)
    actual, simulated = observers
    for symbol in run.symbols:
        original, shuffled = actual.seen[symbol], simulated.seen[symbol]
        assert [bar.timestamp for bar in shuffled] == [bar.timestamp for bar in original]
        assert [bar[1:] for bar in shuffled] == [original[i][1:] for i in order]
    assert bars.equals(prices.reverse())
    assert result.simulations == result.exceedances == 1
    assert result.std_return_pct is None
    assert result.p_value == 1


def test_seeded_comparisons_match_independent_backtests(prices: pl.DataFrame) -> None:
    """Recompute signals and fills for each seed with the original settings.

    Parameters
    ----------
    prices : pl.DataFrame
        Shared input with a separate symbol per strategy.
    """
    config = BacktestConfig(initial_capital=10_000, fees=0.001, slippage=0.0005, fill_timing="next_bar_open")
    runs = execute_strategies(
        strategies=[(SevenFive(n_days=3, short=False), ["MSFT"]), (Monkey(seed=19, long=False), ["AAPL"])],
        prices=prices,
        start=START,
        end=END,
        config=config,
    )
    median = runs[0].strategy.median
    equity = runs[0].result.equity_curve().copy()
    results = run_shuffle_strategy(prices, START, END, actual_runs=runs, nsim=3, seed=7)
    assert runs[0].strategy.median is median
    np.testing.assert_array_equal(runs[0].result.equity_curve(), equity)
    assert run_shuffle_strategy(prices, START, END, actual_runs=runs[0], nsim=3, seed=7) == results[:1]

    expected = [[], []]
    for order in ([8, 0, 7, 1, 3, 6, 2, 4, 5, 9], [0, 7, 3, 6, 9, 5, 8, 1, 2, 4], [7, 2, 5, 9, 8, 3, 6, 4, 0, 1]):
        shuffled = prices[order + [10 + i for i in order]].with_columns(prices["timestamp"])
        baseline = execute_strategies(
            strategies=[(SevenFive(n_days=3, short=False), ["MSFT"]), (Monkey(seed=19, long=False), ["AAPL"])],
            prices=shuffled,
            start=START,
            end=END,
            config=config,
        )
        for sample, simulation in zip(expected, baseline, strict=True):
            sample.append(simulation.metrics.total_return_pct)
    for run, result, sample in zip(runs, results, expected, strict=True):
        assert result.strategy_return_pct == run.metrics.total_return_pct
        assert result.mean_return_pct == pytest.approx(mean(sample))
        assert result.std_return_pct == pytest.approx(stdev(sample))
        assert result.std_return_pct > 0
        assert result.exceedances == sum(value >= run.metrics.total_return_pct for value in sample)
        assert result.p_value == (result.exceedances + 1) / 4


def test_open_stamped_intraday_prices_use_the_original_session() -> None:
    """Keep the early closing time and each account's fill convention."""
    opening = datetime(2025, 11, 28, 14, 30, tzinfo=UTC)
    day = opening.date()
    prices = pl.DataFrame({
        "symbol": "MSFT",
        "timestamp": [opening + timedelta(hours=i) for i in range(4)],
        "open": [100, 102, 98, 103],
        "high": 105,
        "low": 95,
        "close": [99, 101, 102, 98],
        "volume": 500,
    })
    runs = []
    for timing in ("same_bar_close", "next_bar_open"):
        runs.extend(
            execute_strategies(
                strategies=[Monkey(seed=1, exits=False, short=False)],
                prices=prices,
                start=day,
                end=day,
                frequency="hourly",
                bar_stamp="open",
                config=BacktestConfig(fill_timing=timing),
            )
        )
    results = run_shuffle_strategy(prices, day, day, actual_runs=runs, frequency="hourly", bar_stamp="open", nsim=5)
    assert results[0].mean_return_pct != results[1].mean_return_pct
    for result, run in zip(results, runs, strict=True):
        assert [result] == run_shuffle_strategy(prices, day, day, actual_runs=run, frequency="hourly", bar_stamp="open", nsim=5)
    overridden = run_shuffle_strategy(prices, day, day, runs[0].config, actual_runs=runs, frequency="hourly", bar_stamp="open", nsim=5)
    assert overridden[1].mean_return_pct == results[0].mean_return_pct
    assert overridden[1].strategy_return_pct == results[1].strategy_return_pct


def test_missing_parameters_cannot_silently_change_the_strategy(prices: pl.DataFrame) -> None:
    """Reject an unregistered strategy when its nondefault inputs were lost.

    Parameters
    ----------
    prices : pl.DataFrame
        Valid input for the unregistered strategy.
    """

    class CustomSevenFive(SevenFive):
        """Inherit the constructor without registering in the strategy catalog."""

    (run,) = execute_strategies(
        strategies=[(CustomSevenFive(n_days=3), ["MSFT"])], prices=prices, start=START, end=END, config=BacktestConfig()
    )
    with pytest.raises(ValueError, match=r"CustomSevenFive.*n_days"):
        run_shuffle_strategy(prices, START, END, actual_runs=run, nsim=1)


def test_scheduled_monkey_keeps_its_trade_schedule(prices: pl.DataFrame) -> None:
    """Keep an empty schedule flat even when the seed would generate trades.

    Parameters
    ----------
    prices : pl.DataFrame
        Price changes that would affect a randomly trading account.
    """
    config = BacktestConfig(fill_timing="same_bar_close")
    scheduled = Monkey.from_holdings(holdings=(), bar_count=10, config=config, seed=1)
    runs = execute_strategies(strategies=[scheduled, Monkey(seed=1)], prices=prices.head(10), start=START, end=END, config=config)
    idle, active = run_shuffle_strategy(prices, START, END, actual_runs=runs, nsim=5)
    assert idle.strategy_return_pct == idle.mean_return_pct == idle.std_return_pct == 0
    assert active.std_return_pct > 0


def test_inherited_strategy_config_is_available_to_each_rerun(prices: pl.DataFrame) -> None:
    """Keep the backtest engine's strategy settings separate from account settings.

    Parameters
    ----------
    prices : pl.DataFrame
        Two weeks of changing prices.
    """

    class BuyOnce(Strategy):
        """Enter a position on a configured bar."""

        def on_bar(self, ctx: StrategyContext) -> None:
            """Use the inherited strategy configuration to time the entry.

            Parameters
            ----------
            ctx : StrategyContext
                Current bar in the backtest.
            """
            if ctx.idx == self.config.params["entry"]:
                self.enter_long(size_frac=0.5)

    strategy = BuyOnce(config=StrategyConfig(params={"entry": 2}))
    (run,) = execute_strategies(strategies=[strategy], prices=prices.head(10), start=START, end=END, config=BacktestConfig())
    (result,) = run_shuffle_strategy(prices, START, END, actual_runs=run, nsim=5)
    assert result.std_return_pct > 0


def test_invalid_or_incomparable_samples(prices: pl.DataFrame) -> None:
    """Reject missing runs, impossible blocks, and incompatible histories.

    Parameters
    ----------
    prices : pl.DataFrame
        Two full weeks for each symbol.
    """
    first = prices.head(5)
    (run,) = execute_strategies(strategies=[SevenFive()], prices=first, start=START, end="2025-02-07", config=BacktestConfig())
    with pytest.raises(ValueError, match="at least one"):
        run_shuffle_strategy(first, START, "2025-02-07", actual_runs=[])
    with pytest.raises(ValueError, match="nsim"):
        run_shuffle_strategy(first, START, "2025-02-07", actual_runs=run, nsim=0)
    with pytest.raises(ValueError, match="method"):
        run_shuffle_strategy(first, START, "2025-02-07", actual_runs=run, method="unknown", nsim=1)
    for method in ("block_shuffle", "block_bootstrap"):
        for size in (0, 5, 6):
            with pytest.raises(ValueError, match="block_size"):
                run_shuffle_strategy(first, START, "2025-02-07", actual_runs=run, method=method, block_size=size, nsim=1)
    with pytest.raises(ValueError, match="timestamps"):
        run_shuffle_strategy(prices.slice(5, 5), "2025-02-10", END, actual_runs=run, nsim=1)
    with pytest.raises(ValueError, match="MSFT"):
        run_shuffle_strategy(prices.slice(10, 5), START, "2025-02-07", actual_runs=run, nsim=1)
