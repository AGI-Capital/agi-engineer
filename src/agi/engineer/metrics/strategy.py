# Copyright (C) 2026 AGI Capital
"""
Strategy Metrics
================
*Created on 2026-12-23 by bari_is*
*Copyright (C) 2026 AGI Capital*
*For COPYING and LICENSE details, please refer to the LICENSE file*

Combine native backtest metrics with annualized returns, closed-trade
concentration and long and short profit and loss.
"""

from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from math import fsum
from statistics import fmean
from typing import Self

import numpy as np
from raptorbt import BacktestMetrics, BacktestResult

from .annualization import compound_return_pct


def concentration(values: Sequence[float]) -> tuple[float | None, float | None]:
    """Measure concentration within one return group or across months.

    Parameters
    ----------
    values : Sequence[float]
        Nonnegative return magnitudes or monthly exit counts.

    Returns
    -------
    tuple[float | None, float | None]
        Normalized HHI from AFML snippet 14.3 and reciprocal raw HHI.
        Normalization requires three observations. Both require a positive sum.
    """
    total = fsum(values)
    if not total:
        return None, None
    n = len(values)
    raw = fsum((value / total) ** 2 for value in values)
    normalized = max(0.0, (n * raw - 1) / (n - 1)) if n >= 3 else None
    return normalized, 1 / raw


def directional_pnl(pnls: list[float]) -> tuple[float, float | None, float | None]:
    """Summarize closed trades on one side of the market.

    Parameters
    ----------
    pnls : list[float]
        Signed trade results after fees in account currency.

    Returns
    -------
    tuple[float, float | None, float | None]
        Total P&L, mean profit and mean signed loss. Break-even trades
        contribute to neither mean. An empty group has no mean.
    """
    profits = [pnl for pnl in pnls if pnl > 0]
    losses = [pnl for pnl in pnls if pnl < 0]
    return fsum(pnls), fmean(profits) if profits else None, fmean(losses) if losses else None


@dataclass(frozen=True)
class StrategyMetrics:
    """Expose native metrics, annualized returns and closed-trade statistics.

    Native attributes such as ``sharpe_ratio`` remain directly accessible.
    Both annual returns compound the growth from first to last equity.
    ``cagr_pct`` uses 365.25-day years. ``annualized_return_pct`` uses
    the configured or inferred number of return periods per year.
    Directional totals and averages use net P&L in account currency.
    Losses retain their negative sign. Return concentration uses trade
    percentages, including break-even trades in the nonnegative group.
    Effective counts measure the number of equally weighted contributors.
    Time concentration counts exits per UTC calendar month, including
    empty months between the first and last closed trade.
    """

    native: BacktestMetrics
    long_pnl: float
    short_pnl: float
    avg_long_profit: float | None
    avg_long_loss: float | None
    avg_short_profit: float | None
    avg_short_loss: float | None
    hhi_positive_returns: float | None
    hhi_negative_returns: float | None
    hhi_trade_time: float | None
    effective_positive_trades: float | None
    effective_negative_trades: float | None
    cagr_pct: float | None = None
    annualized_return_pct: float | None = None

    @classmethod
    def from_result(cls, result: BacktestResult, *, elapsed_days: float | None = None, periods_per_year: float | None = None) -> Self:
        """Calculate the additional metrics from one account's equity and trades.

        Parameters
        ----------
        result : BacktestResult
            Native account result with trade timestamps in nanoseconds.
        elapsed_days : float or None, default None
            Calendar span of the equity curve. Required for CAGR.
        periods_per_year : float or None, default None
            Number of return intervals per year. Required for period-based annualization.

        Returns
        -------
        StrategyMetrics
            Combined metrics for the account.
        """
        cagr_pct = annualized_return_pct = None
        equity = result.equity_curve()
        if len(equity) >= 2 and equity[0] > 0:
            growth = float(equity[-1]) / float(equity[0])
            if elapsed_days is not None:
                cagr_pct = compound_return_pct(growth, elapsed_days / 365.25)
            if periods_per_year is not None and periods_per_year > 0:
                # The native report omits intervals that start at zero equity.
                intervals = np.count_nonzero(equity[:-1])
                annualized_return_pct = compound_return_pct(growth, intervals / periods_per_year)

        closed = [trade for trade in result.trades() if trade.exit_reason != "EndOfData"]
        long_pnl, long_profit, long_loss = directional_pnl([trade.pnl for trade in closed if trade.direction == 1])
        short_pnl, short_profit, short_loss = directional_pnl([trade.pnl for trade in closed if trade.direction == -1])
        positive, effective_positive = concentration([trade.return_pct for trade in closed if trade.return_pct >= 0])
        negative, effective_negative = concentration([-trade.return_pct for trade in closed if trade.return_pct < 0])

        exits: Counter[int] = Counter()
        for trade in closed:
            date = datetime.fromtimestamp(trade.exit_time // 1_000_000_000, UTC)
            exits[date.year * 12 + date.month] += 1
        counts = [exits[month] for month in range(min(exits), max(exits) + 1)] if exits else []
        time_hhi, _ = concentration(counts)
        return cls(
            native=result.metrics,
            cagr_pct=cagr_pct,
            annualized_return_pct=annualized_return_pct,
            long_pnl=long_pnl,
            short_pnl=short_pnl,
            avg_long_profit=long_profit,
            avg_long_loss=long_loss,
            avg_short_profit=short_profit,
            avg_short_loss=short_loss,
            hhi_positive_returns=positive,
            hhi_negative_returns=negative,
            hhi_trade_time=time_hhi,
            effective_positive_trades=effective_positive,
            effective_negative_trades=effective_negative,
        )

    def __getattr__(self, name: str) -> float | int | None:
        """Read an existing metric from the native backtest.

        Parameters
        ----------
        name : str
            Native metric name.

        Returns
        -------
        float | int | None
            The value reported by the engine.
        """
        return getattr(self.native, name)

    def __dir__(self) -> list[str]:
        """Include native metric names in interactive completion.

        Returns
        -------
        list[str]
            Combined attribute names.
        """
        return sorted(set(super().__dir__()) | set(dir(self.native)))

    def to_dict(self) -> dict[str, float | int | None]:
        """Extend the native summary with annualized returns and trade metrics.

        Returns
        -------
        dict[str, float | int | None]
            Human-readable metric labels and their values.
        """
        return self.native.to_dict() | {
            "CAGR [%]": self.cagr_pct,
            "Annualized Return [%]": self.annualized_return_pct,
            "Long PnL": self.long_pnl,
            "Short PnL": self.short_pnl,
            "Avg Long Profit": self.avg_long_profit,
            "Avg Long Loss": self.avg_long_loss,
            "Avg Short Profit": self.avg_short_profit,
            "Avg Short Loss": self.avg_short_loss,
            "HHI Positive Returns": self.hhi_positive_returns,
            "HHI Negative Returns": self.hhi_negative_returns,
            "HHI Trade Time": self.hhi_trade_time,
            "Effective Positive Trades": self.effective_positive_trades,
            "Effective Negative Trades": self.effective_negative_trades,
        }
