# Copyright (C) 2026 AGI Capital
"""
Strategy Metrics Tests
======================
*Created on 2026-12-23 by bari_is*
*Copyright (C) 2026 AGI Capital*
*For COPYING and LICENSE details, please refer to the LICENSE file*

Check annualized returns, concentration and directional profit and loss.
"""

from datetime import UTC, datetime, timedelta

import pandas_market_calendars as mcal
import polars as pl
import pytest
from agi.backtest import BacktestConfig, Strategy, StrategyContext
from raptorbt import BacktestResult
from raptorbt.strategy.orders import Market

from agi.engineer.metrics import StrategyMetrics
from agi.engineer.runtime import execute_strategies


class ScheduledTrades(Strategy):
    """Trade different position sizes, leaving February idle."""

    def on_bar(self, ctx: StrategyContext) -> None:
        """Close each position after one bar and leave the last entry open.

        Parameters
        ----------
        ctx : StrategyContext
            Current instrument and position state.
        """
        if ctx.idx in {0, 4, 28, 32, 36}:
            self.submit_order(Market(side="buy", quantity=20 if ctx.idx == 28 else 10))
        elif ctx.idx in {2, 26, 30, 34}:
            self.submit_order(Market(side="sell", quantity=10))
        elif not ctx.is_flat:
            self.close_position()


@pytest.fixture
def prices() -> pl.DataFrame:
    """Create eight completed round trips followed by a large open gain.

    Returns
    -------
    pl.DataFrame
        Daily prices with entries at 100 and varying exit prices.
    """
    days = mcal.get_calendar("NASDAQ").valid_days("2025-01-23", "2025-03-18")
    opens = [100] * len(days)
    opens[2:7:2] = [102, 101, 96]
    opens[28:37:2] = [95, 106, 103, 100, 92]
    closes = [*opens[:-1], 170]
    return pl.DataFrame({
        "symbol": "MSFT",
        "timestamp": days.to_pydatetime().tolist(),
        "open": opens,
        "high": closes,
        "low": opens,
        "close": closes,
        "volume": 10_000,
    })


def test_closed_trade_metrics_and_native_result(prices: pl.DataFrame) -> None:
    """Check mixed directions, a break-even trade and an empty calendar month.

    Parameters
    ----------
    prices : pl.DataFrame
        Three January exits and five March exits.
    """
    run, idle = execute_strategies(
        strategies=[ScheduledTrades(), Strategy()],
        prices=prices,
        start="2025-01-23",
        end="2025-03-18",
        config=BacktestConfig(fees=0, slippage=0, fill_timing="next_bar_open"),
    )
    assert isinstance(run.result, BacktestResult)
    metrics = run.metrics
    assert isinstance(metrics, StrategyMetrics)
    assert metrics.total_closed_trades == 8
    assert metrics.open_trade_pnl == 700
    assert metrics.total_return_pct == run.result.metrics.total_return_pct
    report = run.portfolio.full_report(prices["timestamp"].dt.timestamp("ns"))["report"]
    assert metrics.cagr_pct == pytest.approx(100 * report["annual_return_calendar"])
    assert metrics.annualized_return_pct == pytest.approx(100 * report["annual_return"])
    assert metrics.long_pnl == 100
    assert metrics.short_pnl == 90
    assert metrics.avg_long_profit == 70
    assert metrics.avg_long_loss == -40
    assert metrics.avg_short_profit == 65
    assert metrics.avg_short_loss == -20

    # Nonnegative returns [2, 5, 6, 0, 8], loss magnitudes [1, 4, 3], exits [3, 0, 5].
    assert metrics.hhi_positive_returns == pytest.approx(17 / 147)
    assert metrics.hhi_negative_returns == pytest.approx(0.109375)
    assert metrics.hhi_trade_time == pytest.approx(0.296875)
    assert metrics.effective_positive_trades == pytest.approx(441 / 129)
    assert metrics.effective_negative_trades == pytest.approx(64 / 26)
    summary = metrics.to_dict()
    assert summary["Total Trades"] == 9
    assert summary["CAGR [%]"] == metrics.cagr_pct
    assert summary["Annualized Return [%]"] == metrics.annualized_return_pct
    assert summary["Long PnL"] == 100
    assert summary["HHI Trade Time"] == metrics.hhi_trade_time

    assert idle.metrics.long_pnl == idle.metrics.short_pnl == 0
    assert idle.metrics.cagr_pct == idle.metrics.annualized_return_pct == 0
    assert idle.metrics.avg_long_profit is idle.metrics.avg_short_loss is None
    assert idle.metrics.hhi_trade_time is None
    assert idle.metrics.effective_positive_trades is idle.metrics.effective_negative_trades is None


def test_fees_and_small_samples(prices: pl.DataFrame) -> None:
    """Measure wins and losses after both entry and exit fees.

    Parameters
    ----------
    prices : pl.DataFrame
        Only the first long winner and short loser are used.
    """
    (run,) = execute_strategies(
        strategies=[ScheduledTrades()],
        prices=prices.head(5),
        start="2025-01-23",
        end="2025-01-29",
        config=BacktestConfig(fees=0.001, slippage=0, fill_timing="next_bar_open"),
    )
    metrics = run.metrics
    assert metrics.long_pnl == metrics.avg_long_profit == pytest.approx(17.98)
    assert metrics.short_pnl == metrics.avg_short_loss == pytest.approx(-12.01)
    assert metrics.avg_long_loss is metrics.avg_short_profit is None
    assert metrics.hhi_positive_returns is metrics.hhi_negative_returns is metrics.hhi_trade_time is None
    assert metrics.effective_positive_trades == metrics.effective_negative_trades == 1


def test_annualization_uses_equity_dates_and_configured_periods(prices: pl.DataFrame) -> None:
    """Use six return intervals over eight days, excluding the trailing weekend.

    Parameters
    ----------
    prices : pl.DataFrame
        Seven daily bars through Friday, January 31.
    """
    (run,) = execute_strategies(
        strategies=[ScheduledTrades()],
        prices=prices.head(7).reverse(),
        start="2025-01-23",
        end="2025-02-02",
        config=BacktestConfig(initial_capital=10_000, fees=0, slippage=0, periods_per_year=200, fill_timing="next_bar_open"),
    )
    assert run.metrics.cagr_pct == pytest.approx(100 * (0.997 ** (365.25 / 8) - 1))
    assert run.metrics.annualized_return_pct == pytest.approx(100 * (0.997 ** (200 / 6) - 1))


@pytest.mark.parametrize("session_minutes", [None, 390, 0])
def test_intraday_annualization_at_early_close(prices: pl.DataFrame, session_minutes: int | None) -> None:
    """Match the native report on a session with a half-hour final bar.

    Parameters
    ----------
    prices : pl.DataFrame
        Prices for the first round trip.
    session_minutes : int or None
        Inferred, fixed or continuous trading hours.
    """
    opening = datetime(2025, 11, 28, 14, 30, tzinfo=UTC)
    starts = [opening + timedelta(hours=i) for i in range(4)]
    closes = [*starts[1:], datetime(2025, 11, 28, 18, tzinfo=UTC)]
    (run,) = execute_strategies(
        strategies=[ScheduledTrades()],
        prices=prices.head(4).with_columns(pl.Series("timestamp", starts)),
        start=opening.date(),
        end=opening.date(),
        frequency="hourly",
        bar_stamp="open",
        config=BacktestConfig(initial_capital=10_000, fees=0, slippage=0, session_minutes=session_minutes, fill_timing="next_bar_open"),
    )
    report = run.result.full_report(pl.Series(closes).dt.timestamp("ns"), session_minutes=session_minutes)["report"]
    assert run.metrics.cagr_pct == pytest.approx(100 * report["annual_return_calendar"])
    assert run.metrics.annualized_return_pct == pytest.approx(100 * report["annual_return"])


def test_one_sample_has_no_annualized_returns(prices: pl.DataFrame) -> None:
    """Require elapsed time before reporting growth.

    Parameters
    ----------
    prices : pl.DataFrame
        Only the first session is used.
    """
    (run,) = execute_strategies(
        strategies=[Strategy()], prices=prices.head(1), start="2025-01-23", end="2025-01-23", config=BacktestConfig()
    )
    assert run.metrics.cagr_pct is run.metrics.annualized_return_pct is None
