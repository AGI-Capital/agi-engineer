# Copyright (C) 2026 AGI Capital
"""
Monkey Screening Tests
======================
*Created on 2026-12-23 by bari_is*
*Copyright (C) 2026 AGI Capital*
*For COPYING and LICENSE details, please refer to the LICENSE file*

Compare completed strategies with independently seeded Monkey backtests.
"""

from datetime import UTC, datetime
from statistics import mean

import polars as pl
import pytest
from agi.backtest import BacktestConfig, Strategy, StrategyContext

from agi.engineer.ensemble.screening import run_monkey_strategy
from agi.engineer.metrics import MonkeyBenchmark, MonkeyTestResult
from agi.engineer.runtime import execute_strategies
from agi.engineer.strategies.other import Monkey
from agi.engineer.strategies.other.holding_periods import trade_holdings
from agi.engineer.strategies.statarb import SevenFive

START = "2025-02-03"
END = "2025-02-14"


class TwoTrades(Strategy):
    """Make two long trades lasting two bars and one bar."""

    def on_bar(self, ctx: StrategyContext) -> None:
        """Send orders on fixed bars.

        Parameters
        ----------
        ctx : StrategyContext
            Current instrument and bar.
        """
        if ctx.idx in {0, 5}:
            self.enter_long(size_frac=0.5)
        elif ctx.idx in {2, 6}:
            self.close_position()


@pytest.fixture
def prices() -> pl.DataFrame:
    """Make two symbols with opposite price movements.

    Returns
    -------
    pl.DataFrame
        Ten daily sessions per symbol.
    """
    bars = pl.DataFrame({
        "symbol": "MSFT",
        "timestamp": [datetime(2025, 2, day, tzinfo=UTC) for day in (3, 4, 5, 6, 7, 10, 11, 12, 13, 14)],
        "close": [100, 110, 118, 120, 120, 124, 130, 130, 130, 130],
        "volume": 10_000,
    })
    other = bars.with_columns(symbol=pl.lit("AAPL"), close=200 - pl.col("close"))
    return bars.vstack(other).with_columns(open=pl.col("close"), high=pl.col("close") + 1, low=pl.col("close") - 1)


@pytest.mark.parametrize("fill_timing", ["next_bar_open", "same_bar_close"])
def test_constant_growth_rewards_equal_time_in_the_market(prices: pl.DataFrame, fill_timing: str) -> None:
    """Make drift identical at every possible entry so only exposure matters.

    Parameters
    ----------
    prices : pl.DataFrame
        Ten daily sessions.
    fill_timing : str
        Whether orders fill immediately or on the following bar.
    """
    growth = [100 * 2**i for i in range(10)]
    bars = prices.head(10).with_columns(pl.Series(name, growth) for name in ("open", "high", "low", "close"))
    config = BacktestConfig(initial_capital=10_000, fees=0, slippage=0, fill_timing=fill_timing)
    actual = execute_strategies(strategies=[TwoTrades(), Strategy()], prices=bars, start=START, end=END, config=config)
    active, idle = run_monkey_strategy(bars, START, END, actual_runs=actual, nsim=20, short=False)
    assert actual[0].metrics.total_trades == 2
    assert actual[0].metrics.avg_holding_period == pytest.approx(1.5)
    assert active.mean_return_pct == active.strategy_return_pct
    assert active.std_return_pct == 0
    assert active.exceedances == active.simulations
    assert idle.mean_return_pct == idle.strategy_return_pct == 0
    assert idle.p_value == 1


def test_completed_runs_use_their_own_symbols_and_directions(prices: pl.DataFrame) -> None:
    """Check multiple lookbacks, both sides and a single completed run.

    Parameters
    ----------
    prices : pl.DataFrame
        Shared prices including symbols outside each strategy's universe.
    """
    config = BacktestConfig(initial_capital=10_000, fees=0.001, slippage=0.0005, fill_timing="next_bar_open")
    actual = execute_strategies(
        strategies=[
            (SevenFive(n_days=3, short=False), ["MSFT"]),
            (SevenFive(n_days=5, short=False), ["MSFT"]),
            (SevenFive(n_days=3, long=False), ["AAPL"]),
        ],
        prices=prices,
        start=START,
        end=END,
        config=config,
    )
    results = run_monkey_strategy(prices, START, END, actual_runs=actual, nsim=8, seed=7)
    for run, result in zip(actual, results, strict=True):
        holdings = trade_holdings(run.result.trades())
        baseline = execute_strategies(
            strategies=[(Monkey.from_holdings(holdings=holdings, bar_count=10, config=config, seed=i), run.symbols) for i in range(7, 15)],
            prices=prices,
            start=START,
            end=END,
            config=config,
        )
        for simulation in baseline:
            assert simulation.strategy_id == "other.monkey"
            assert simulation.metrics.total_trades == run.metrics.total_trades
            assert simulation.metrics.total_open_trades == run.metrics.total_open_trades
            assert simulation.metrics.avg_holding_period == run.metrics.avg_holding_period
            assert sorted((t.symbol, t.direction, t.exit_idx - t.entry_idx) for t in simulation.result.trades()) == sorted(
                (t.symbol, t.direction, t.exit_idx - t.entry_idx) for t in run.result.trades()
            )
        returns = [simulation.result.metrics.total_return_pct for simulation in baseline]
        assert isinstance(result, MonkeyTestResult)
        assert result.strategy_return_pct == run.metrics.total_return_pct
        assert result.simulations == 8
        assert result.mean_return_pct == pytest.approx(mean(returns))
        assert result.exceedances == sum(value >= run.metrics.total_return_pct for value in returns)

    single = run_monkey_strategy(prices, START, END, config, actual_runs=actual[0], nsim=8, seed=7)
    assert single == results[:1]
    assert results[0].std_return_pct > 0
    assert results[1].std_return_pct == 0  # Only an open trade, fixed to the last bar.


def test_unmatched_screening_uses_random_entries_and_exits(prices: pl.DataFrame) -> None:
    """Compare both directions with independent, freely trading Monkeys.

    Parameters
    ----------
    prices : pl.DataFrame
        Ten daily sessions for a shared instrument.
    """
    bars = prices.head(10)
    config = BacktestConfig(fees=0, slippage=0, fill_timing="next_bar_open")
    actual = execute_strategies(
        strategies=[SevenFive(n_days=20, short=False), SevenFive(n_days=3, long=False)],
        prices=bars,
        start=START,
        end=END,
        config=config,
    )
    results = run_monkey_strategy(bars, START, END, actual_runs=actual, nsim=8, seed=7, match_holding_period=False)
    assert actual[0].metrics.total_trades == 0
    for run, result in zip(actual, results, strict=True):
        baseline = execute_strategies(
            strategies=[Monkey(long=run.strategy.long, short=run.strategy.short, seed=i) for i in range(7, 15)],
            prices=bars,
            start=START,
            end=END,
            config=config,
        )
        assert len({item.metrics.total_trades for item in baseline}) > 1
        assert len({item.metrics.avg_holding_period for item in baseline}) > 1
        benchmark = MonkeyBenchmark([item.metrics.total_return_pct for item in baseline])
        assert result == benchmark.compare(run.metrics.total_return_pct)
    assert results[0].mean_return_pct > 0 > results[1].mean_return_pct
    (forced_short,) = run_monkey_strategy(bars, START, END, actual_runs=actual[0], nsim=8, seed=7, long=False, match_holding_period=False)
    assert forced_short.mean_return_pct == results[1].mean_return_pct


def test_seed_sequence_continues_across_batches(prices: pl.DataFrame) -> None:
    """Compare a short-only override against one uninterrupted seed range.

    Parameters
    ----------
    prices : pl.DataFrame
        Shared prices for the strategy and the simulations.
    """
    bars = prices.filter(pl.col("symbol") == "MSFT")
    config = BacktestConfig(fees=0, slippage=0, fill_timing="next_bar_open")
    (run,) = execute_strategies(strategies=[SevenFive(n_days=3)], prices=bars, start=START, end=END, config=config)
    (result,) = run_monkey_strategy(bars, START, END, actual_runs=run, long=False, nsim=503, seed=10)
    holdings = trade_holdings(run.result.trades(), direction=-1)
    reference = execute_strategies(
        strategies=[Monkey.from_holdings(holdings=holdings, bar_count=10, config=config, seed=seed) for seed in range(10, 513)],
        prices=bars,
        start=START,
        end=END,
        config=config,
    )
    benchmark = MonkeyBenchmark([item.result.metrics.total_return_pct for item in reference])
    assert result == benchmark.compare(run.metrics.total_return_pct)


def test_rejected_entries_cannot_change_the_benchmark(prices: pl.DataFrame) -> None:
    """Fail screening if order limits prevent the requested number of fills.

    Parameters
    ----------
    prices : pl.DataFrame
        Valid prices for a strategy with two trades.
    """
    bars = prices.head(10)
    (run,) = execute_strategies(strategies=[TwoTrades()], prices=bars, start=START, end=END, config=BacktestConfig())
    with pytest.raises(ValueError, match=r"seed 42.*holding periods"):
        run_monkey_strategy(bars, START, END, config=BacktestConfig(max_order_qty=1), actual_runs=run, nsim=2)


def test_invalid_screening_inputs(prices: pl.DataFrame) -> None:
    """Reject empty comparisons and empty simulation batches.

    Parameters
    ----------
    prices : pl.DataFrame
        Valid input for the completed run.
    """
    with pytest.raises(ValueError, match="at least one"):
        run_monkey_strategy(prices, START, END, actual_runs=[])
    (run,) = execute_strategies(strategies=[(SevenFive(), ["MSFT"])], prices=prices, start=START, end=END, config=BacktestConfig())
    with pytest.raises(ValueError, match="nsim"):
        run_monkey_strategy(prices, START, END, actual_runs=run, nsim=0)


def test_different_weeks_with_equal_lengths_are_not_comparable(prices: pl.DataFrame) -> None:
    """Reject the same number of bars drawn from a different trading week.

    Parameters
    ----------
    prices : pl.DataFrame
        Two full weeks of sessions.
    """
    bars = prices.filter(pl.col("symbol") == "MSFT")
    (run,) = execute_strategies(
        strategies=[SevenFive(n_days=3)], prices=bars.head(5), start=START, end="2025-02-07", config=BacktestConfig()
    )
    with pytest.raises(ValueError, match="timestamps"):
        run_monkey_strategy(bars.tail(5), "2025-02-10", END, actual_runs=run, nsim=2)
