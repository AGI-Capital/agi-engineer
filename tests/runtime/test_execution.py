# Copyright (C) 2026 AGI Capital
"""
Independent Strategy Execution Tests
====================================
*Created on 2026-12-23 by bari_is*
*Copyright (C) 2026 AGI Capital*
*For COPYING and LICENSE details, please refer to the LICENSE file*

Compare shared-data batches with individual native runs. Verify
symbol assignments, seeded replay, session timing and input validation.
"""

from datetime import UTC, date, datetime, timedelta

import numpy as np
import polars as pl
import pytest
from agi.backtest import BacktestConfig, Strategy, prepare_bars, run_strategies

from agi.engineer.runtime import execute_strategies
from agi.engineer.strategies import create_strategy, describe_strategy, list_strategies
from agi.engineer.strategies.other import Monkey
from agi.engineer.strategies.statarb import SevenFive

START = date(2025, 2, 3)
END = date(2025, 2, 14)


@pytest.fixture
def prices() -> pl.DataFrame:
    """Build a complete daily price series with deterministic trading signals.

    Returns
    -------
    pl.DataFrame
        Ten MSFT sessions with equal opening and closing prices on each bar.
    """
    close = np.array([100, 110, 118, 120, 120, 124, 130, 130, 130, 130])
    return pl.DataFrame({
        "symbol": "MSFT",
        "timestamp": [datetime(2025, 2, day, tzinfo=UTC) for day in (3, 4, 5, 6, 7, 10, 11, 12, 13, 14)],
        "open": close,
        "high": close + 1,
        "low": close - 1,
        "close": close,
        "volume": 10_000,
    })


def test_catalog_batch_matches_individual_native_runs(prices: pl.DataFrame) -> None:
    """Compare costs, returns, equity and fills with separate native runs.

    Parameters
    ----------
    prices : pl.DataFrame
        Complete daily MSFT bars for the test period.
    """
    assert {"statarb.sevenfive", "other.monkey"} <= set(list_strategies())
    description = describe_strategy("statarb.sevenfive")
    assert description.frequency == "daily"
    assert description.instruments == 1
    assert {p.name: p.default for p in description.parameters} == {"n_days": 20, "long": True, "short": True}
    config = BacktestConfig(initial_capital=10_000, fees=0.001, slippage=0.0005, fill_timing="next_bar_open")
    runs = execute_strategies(
        strategies=[create_strategy(description.id, n_days=n) for n in (3, 5)],
        prices=prices.reverse(),
        start=START,
        end=END,
        config=config,
    )
    bars = prepare_bars(prices, start=str(START), end=str(END))
    for run, n in zip(runs, (3, 5), strict=True):
        (native,) = run_strategies([SevenFive(n_days=n)], data=bars, config=config, bar_stamp="close")
        assert run.strategy_id == description.id
        assert run.parameters == {"n_days": n, "long": True, "short": True}
        assert run.symbols == ("MSFT",)
        assert run.config.fees == pytest.approx(0.001)
        assert run.result.metrics.total_fees_paid > 0
        assert run.result.metrics.total_return_pct == native.result.metrics.total_return_pct
        np.testing.assert_array_equal(run.result.equity_curve(), native.result.equity_curve())
        assert [(t.entry_idx, t.exit_idx, t.pnl) for t in run.result.trades()] == [
            (t.entry_idx, t.exit_idx, t.pnl) for t in native.result.trades()
        ]


def test_random_stream_is_independent_of_batch_order(prices: pl.DataFrame) -> None:
    """Check that each Monkey seed reproduces its own equity curve after reordering.

    Parameters
    ----------
    prices : pl.DataFrame
        Complete daily MSFT bars for the test period.
    """
    def batch(seeds: list[int]) -> dict[int, list[float]]:
        """Run the same accounts in the specified seed order.

        Parameters
        ----------
        seeds : list[int]
            Distinct random seeds in execution order.

        Returns
        -------
        dict[int, list[float]]
            Complete equity curve for each seed.
        """
        runs = execute_strategies(
            strategies=[create_strategy("other.monkey", seed=seed) for seed in seeds],
            prices=prices,
            start=START,
            end=END,
            config=BacktestConfig(fill_timing="next_bar_open"),
        )
        return {run.parameters["seed"]: list(run.result.equity_curve()) for run in runs}

    forward = batch([0, 42])
    assert forward[0] != forward[42]
    assert forward == batch([42, 0])


def test_strategy_symbol_selection_and_custom_python_strategy(prices: pl.DataFrame) -> None:
    """Verify per-strategy symbol selection alongside an unrestricted Python strategy.

    Parameters
    ----------
    prices : pl.DataFrame
        Complete daily MSFT bars for the test period.
    """
    both = prices.vstack(prices.with_columns(symbol=pl.lit("AAPL")))
    config = BacktestConfig()
    with pytest.raises(ValueError, match="exactly 1"):
        execute_strategies(strategies=[SevenFive()], prices=both, start=START, end=END, config=config)
    with pytest.raises(ValueError, match="distinct symbols"):
        execute_strategies(strategies=[(SevenFive(), ["MISSING"])], prices=both, start=START, end=END, config=config)
    first, second = execute_strategies(
        strategies=[(SevenFive(n_days=3), ["AAPL"]), Strategy()], prices=both, start=START, end=END, config=config
    )
    assert {trade.symbol for trade in first.result.trades()} == {"AAPL"}
    assert set(second.symbols) == {"MSFT", "AAPL"}
    assert second.result.metrics.total_trades == 0


def test_invalid_batches_and_calendar_coverage(prices: pl.DataFrame) -> None:
    """Reject shared strategy instances and gaps in the requested sessions.

    Parameters
    ----------
    prices : pl.DataFrame
        Complete daily MSFT bars for the test period.
    """
    strategy = SevenFive()
    config = BacktestConfig()
    with pytest.raises(ValueError, match="separate strategy instance"):
        execute_strategies(strategies=[strategy, strategy], prices=prices, start=START, end=END, config=config)
    with pytest.raises(ValueError, match="expected complete"):
        execute_strategies(strategies=[strategy], prices=prices.head(9), start=START, end=END, config=config)


def test_intraday_open_stamps_and_daily_strategy_requirement() -> None:
    """Check intraday fill times and enforce SevenFive's daily bar requirement."""
    opening = datetime(2025, 11, 28, 14, 30, tzinfo=UTC)
    prices = pl.DataFrame({
        "symbol": "MSFT",
        "timestamp": [opening + timedelta(minutes=i) for i in range(0, 210, 30)],
        "open": 100,
        "high": 105,
        "low": 99,
        "close": 102,
        "volume": 500,
    })
    config = BacktestConfig(fill_timing="next_bar_open")
    with pytest.raises(ValueError, match="requires daily"):
        execute_strategies(
            strategies=[SevenFive()],
            prices=prices,
            start=opening.date(),
            end=opening.date(),
            config=config,
            frequency="30minute",
            bar_stamp="open",
        )
    (run,) = execute_strategies(
        strategies=[Monkey(seed=1)],
        prices=prices,
        start=opening.date(),
        end=opening.date(),
        config=config,
        frequency="30minute",
        bar_stamp="open",
    )
    assert len(run.result.equity_curve()) == 7
    assert run.result.trades()[0].entry_time == int((opening + timedelta(hours=1)).timestamp()) * 1_000_000_000


def test_last_hourly_bar_is_capped_at_the_early_close() -> None:
    """Check that the last hourly exit occurs at the shortened NASDAQ session close."""
    opening = datetime(2025, 11, 28, 14, 30, tzinfo=UTC)
    prices = pl.DataFrame({
        "symbol": "MSFT",
        "timestamp": [opening + timedelta(hours=i) for i in range(4)],
        "open": 100,
        "high": 105,
        "low": 99,
        "close": 102,
        "volume": 500,
    })
    (run,) = execute_strategies(
        strategies=[Monkey(seed=1, exits=False)],
        prices=prices,
        start=opening.date(),
        end=opening.date(),
        frequency="hourly",
        bar_stamp="open",
        config=BacktestConfig(fill_timing="next_bar_open"),
    )
    close = datetime(2025, 11, 28, 18, tzinfo=UTC)
    assert run.result.trades()[0].exit_time == int(close.timestamp()) * 1_000_000_000


@pytest.mark.parametrize(
    ("strategy_id", "parameters", "message"),
    [
        ("bad.module", {}, "Unknown strategy"),
        ("statarb.sevenfive", {"days": 2}, "unknown_param"),
        ("statarb.sevenfive", {"n_days": True}, "expected int"),
        ("statarb.sevenfive", {"n_days": 1}, "minimum"),
        ("statarb.sevenfive", {"long": False, "short": False}, "at least one direction"),
        ("other.monkey", {"entries": "false"}, "expected bool"),
    ],
)
def test_invalid_catalog_requests(strategy_id: str, parameters: dict, message: str) -> None:
    """Validate diagnostics for unknown strategies and invalid constructor inputs.

    Parameters
    ----------
    strategy_id : str
        Catalog lookup to exercise.
    parameters : dict
        Keyword arguments passed to strategy construction.
    message : str
        Expected fragment of the validation error.
    """
    with pytest.raises(ValueError, match=message):
        create_strategy(strategy_id, **parameters)
