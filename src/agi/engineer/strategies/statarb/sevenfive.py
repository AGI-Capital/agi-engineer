"""
SevenFive
=========
*Created on 2026-12-22 by bari_is*
*Copyright (C) 2026*
*For COPYING and LICENSE details, please refer to the LICENSE file*

Trade one instrument on daily bars by comparing its latest log return
with the rolling median. Long and short entries can be enabled separately.
"""

from __future__ import annotations

from typing import ClassVar

from agi.backtest import Strategy, StrategyContext

from agi.engineer.indicators.statistics import Median


class SevenFive(Strategy):
    """Compare today's log return with its rolling median on daily bars.

    Attributes
    ----------
    required_frequency : str
        Daily bar requirement reported by the strategy catalog.
    required_instruments : int
        Number of instruments per run, fixed at one.
    parameter_minimums : dict[str, int]
        Lower bound of two returns for the median window.
    n_days : int
        Number of daily log returns in the window, including today's return.
    long : bool
        Whether the strategy may open long positions.
    short : bool
        Whether the strategy may open short positions.
    median : Median
        Rolling median of log returns registered when the backtest starts.
    """

    required_frequency = "daily"
    required_instruments = 1
    parameter_minimums: ClassVar = {"n_days": 2}

    def __init__(self, *, n_days: int = 20, long: bool = True, short: bool = True) -> None:
        """Set the lookback and allowed entry directions.

        Parameters
        ----------
        n_days : int, default 20
            Number of log returns per window. The first signal requires
            ``n_days + 1`` positive daily closes.
        long : bool, default True
            Allow long entries below the median.
        short : bool, default True
            Allow short entries above the median.

        Raises
        ------
        ValueError
            If ``n_days`` is less than two or both entry directions are disabled.
        """
        super().__init__()
        minimum_days = self.parameter_minimums["n_days"]
        if n_days < minimum_days:
            raise ValueError(f"n_days must be at least {minimum_days} for the log return to differ from the median.")
        if not long and not short:
            raise ValueError("Enable at least one direction with long=True or short=True.")

        self.n_days = n_days
        self.long = long
        self.short = short

    def on_start(self, ctx: StrategyContext) -> None:
        """Register a fresh median for the engine to update before each decision.

        Parameters
        ----------
        ctx : StrategyContext
            Backtest context supplied at the start of the run.

        Raises
        ------
        ValueError
            If the portfolio runner supplies more than one instrument.
        """
        symbol = None
        if hasattr(ctx, "symbols"):
            if len(ctx.symbols) != 1:
                raise ValueError("SevenFive requires exactly one instrument per run.")
            symbol = ctx.symbols[0]
        self.median = self.register_indicator(Median(period=self.n_days, log_returns=True), symbol=symbol)

    def on_bar(self, ctx: StrategyContext) -> None:
        """Buy when the log return is below its median and sell when above.

        While flat, request an allowed entry with ``size_frac=0.5``. An
        opposite signal closes an open position even when entries in that
        direction are disabled. The strategy evaluates new entries on the
        next bar. A log return equal to the median leaves the position unchanged.

        Parameters
        ----------
        ctx : StrategyContext
            Backtest context providing the latest close and position state.
        """
        if not self.median.initialized:
            return

        if self.median.latest < self.median.value:
            if ctx.is_net_short:
                self.close_position()
            elif ctx.is_flat and self.long:
                self.enter_long(size_frac=0.5)
        elif self.median.latest > self.median.value:
            if ctx.is_net_long:
                self.close_position()
            elif ctx.is_flat and self.short:
                self.enter_short(size_frac=0.5)
