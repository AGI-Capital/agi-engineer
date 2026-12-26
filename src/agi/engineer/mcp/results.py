# Copyright (C) 2026 AGI Capital
"""
MCP Backtest Results
====================
*Created on 2026-12-23 by bari_is*
*Copyright (C) 2026 AGI Capital*
*For COPYING and LICENSE details, please refer to the LICENSE file*

Describe the metrics, return distributions, trades and equity values
that clients can retrieve from a completed backtest.
"""

from datetime import date

from pydantic import BaseModel

from agi.engineer.strategies.catalog import ParameterValue

from .requests import ExecutionConfig


class RunSummary(BaseModel):
    """Report the performance of one independent account.

    Attributes
    ----------
    run_id : str
        Identifier scoped to the batch. Pair it with ``backtest_id`` for
        trade or equity requests.
    strategy : str
        Catalog ID of the executed strategy.
    parameters : dict[str, ParameterValue]
        Recorded inputs, including the actual seed for Monkey.
    symbols : tuple[str, ...]
        Instruments available to this instance.
    total_return_pct : float
        Account return over the full backtest, in percent.
    sharpe_ratio : float or None
        Engine Sharpe ratio, or None when undefined.
    max_drawdown_pct : float
        Largest peak-to-trough decline in account equity, in percent.
    total_fees_paid : float
        Fees paid in account currency.
    trades : int
        Total number of trades reported by the engine.
    """

    run_id: str
    strategy: str
    parameters: dict[str, ParameterValue]
    symbols: tuple[str, ...]
    total_return_pct: float
    sharpe_ratio: float | None
    max_drawdown_pct: float
    total_fees_paid: float
    trades: int


class ReturnDistribution(BaseModel):
    """Summarize percentage returns for a repeated strategy selection.

    Attributes
    ----------
    strategy : str
        Catalog ID shared by these repetitions.
    first_run_id : str
        First run in this group, distinguishing requests for the same strategy.
    repetitions : int
        Number of consecutive runs included in the statistics.
    mean_pct : float
        Arithmetic mean of the runs' total returns.
    median_pct : float
        Median total return.
    min_pct : float
        Lowest total return.
    max_pct : float
        Highest total return.
    """

    strategy: str
    first_run_id: str
    repetitions: int
    mean_pct: float
    median_pct: float
    min_pct: float
    max_pct: float


class BacktestSummary(BaseModel):
    """Describe a completed backtest and a page of its run metrics.

    Attributes
    ----------
    backtest_id : str
        Handle for retrieving this batch while it remains cached.
    dataset_id : str
        Handle of the source OHLCV dataset.
    provider : str
        Source provider of the cached bars.
    start : date
        First requested calendar date, inclusive.
    end : date
        Last requested calendar date, inclusive.
    frequency : str
        Bar interval shared by the instruments.
    calendar : str
        Exchange calendar used to check coverage and close times.
    bar_stamp : str
        Whether source timestamps identify interval opens or closes.
    config : ExecutionConfig
        Settings applied to each independent account.
    runs : int
        Total number of runs across all pages.
    summary : list[RunSummary]
        Run metrics on this page, in request and repetition order.
    distributions : list[ReturnDistribution]
        Full-batch statistics for selections with multiple repetitions.
    next_offset : int or None
        Starting index for the next page, or None after the final run.
    """

    backtest_id: str
    dataset_id: str
    provider: str
    start: date
    end: date
    frequency: str
    calendar: str
    bar_stamp: str
    config: ExecutionConfig
    runs: int
    summary: list[RunSummary]
    distributions: list[ReturnDistribution]
    next_offset: int | None = None

    def page(self, offset: int, limit: int) -> "BacktestSummary":
        """Select a page from the complete batch without changing run IDs.

        Parameters
        ----------
        offset : int
            Zero-based index of the first run to return.
        limit : int
            Maximum number of runs to include.

        Returns
        -------
        BacktestSummary
            Requested slice of runs with the statistics for the complete batch.
        """
        stop = offset + limit
        return self.model_copy(update={"summary": self.summary[offset:stop], "next_offset": stop if stop < self.runs else None})


class Trade(BaseModel):
    """Describe a trade using the engine's bar indices and timestamps.

    Attributes
    ----------
    symbol : str
        Traded instrument.
    direction : int
        Position direction, 1 for long and -1 for short.
    size : float
        Quantity traded.
    entry_idx : int
        Zero-based entry bar index.
    exit_idx : int
        Zero-based exit bar index.
    entry_time : int
        Entry timestamp in nanoseconds since the Unix epoch.
    exit_time : int
        Exit timestamp in nanoseconds since the Unix epoch.
    entry_price : float
        Execution price at entry.
    exit_price : float
        Execution price at exit.
    pnl : float
        Profit or loss in account currency.
    fees : float
        Fees charged for the trade.
    return_pct : float
        Trade return in percent.
    exit_reason : str
        Engine label identifying why the position closed.
    """

    symbol: str
    direction: int
    size: float
    entry_idx: int
    exit_idx: int
    entry_time: int
    exit_time: int
    entry_price: float
    exit_price: float
    pnl: float
    fees: float
    return_pct: float
    exit_reason: str


class TradePage(BaseModel):
    """Return one page of a run's trades in execution order.

    Attributes
    ----------
    trades : list[Trade]
        Trade records in the requested slice.
    total_rows : int
        Number of trades across all pages for this run.
    next_offset : int or None
        Starting trade index for the next page, or None at the end.
    """

    trades: list[Trade]
    total_rows: int
    next_offset: int | None


class EquityPage(BaseModel):
    """Return account equity in chronological bar order.

    Attributes
    ----------
    offset : int
        Zero-based bar index of the first requested observation.
    equity : list[float]
        Account values in bar order. Add each local index to ``offset``
        to compare it with a trade's entry or exit index.
    total_rows : int
        Number of observations in the complete run.
    next_offset : int or None
        First bar index of the next page, or None at the end.
    """

    offset: int
    equity: list[float]
    total_rows: int
    next_offset: int | None
