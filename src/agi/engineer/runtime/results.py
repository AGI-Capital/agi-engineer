# Copyright (C) 2026 AGI Capital
"""
Strategy Run Results
====================
*Created on 2026-12-23 by bari_is*
*Copyright (C) 2026 AGI Capital*
*For COPYING and LICENSE details, please refer to the LICENSE file*

Associate each strategy with the instruments, parameters and account
settings used to produce its native portfolio result.
"""

from dataclasses import dataclass, field
from functools import cached_property

import numpy as np
from agi.backtest import BacktestConfig, Strategy
from numpy.typing import NDArray
from raptorbt import BacktestResult, PortfolioResult

from agi.engineer.metrics import StrategyMetrics
from agi.engineer.strategies.catalog import ParameterValue


@dataclass(frozen=True)
class StrategyRun:
    """Associate an independent account result with its strategy and inputs.

    Attributes
    ----------
    strategy : Strategy
        Original instance after the engine has processed the batch.
    strategy_id : str
        Catalog ID or the class name for an unregistered Python strategy.
    parameters : dict[str, ParameterValue]
        Values recorded before execution for discoverable parameters.
        Unregistered strategies have an empty mapping.
    symbols : tuple[str, ...]
        Instruments assigned to this strategy.
    config : BacktestConfig
        Account and execution settings supplied to the batch.
    portfolio : PortfolioResult
        Native portfolio result, including instrument summaries and order rejections.
    elapsed_days : float or None
        Calendar days between the first and last equity samples, including partial days.
    periods_per_year : float or None
        Configured or inferred annualization basis for portfolio returns.
    equity_timestamps : NDArray[np.int64] or None
        Read-only bar timestamps in nanoseconds shared across the batch.
    """

    strategy: Strategy
    strategy_id: str
    parameters: dict[str, ParameterValue]
    symbols: tuple[str, ...]
    config: BacktestConfig
    portfolio: PortfolioResult
    elapsed_days: float | None = None
    periods_per_year: float | None = None
    equity_timestamps: NDArray[np.int64] | None = field(default=None, repr=False, compare=False)

    @property
    def result(self) -> BacktestResult:
        """Access the account's native backtest result.

        Returns
        -------
        BacktestResult
            Metrics, trades, orders and equity for this strategy's account.
        """
        return self.portfolio.result

    @cached_property
    def metrics(self) -> StrategyMetrics:
        """Combine native metrics and closed-trade statistics once per run.

        Returns
        -------
        StrategyMetrics
            Account performance, return concentration and directional P&L.
        """
        return StrategyMetrics.from_result(self.result, elapsed_days=self.elapsed_days, periods_per_year=self.periods_per_year)
