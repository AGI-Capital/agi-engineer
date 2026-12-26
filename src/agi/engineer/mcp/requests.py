# Copyright (C) 2026 AGI Capital
"""
MCP Backtest Requests
=====================
*Created on 2026-12-23 by bari_is*
*Copyright (C) 2026 AGI Capital*
*For COPYING and LICENSE details, please refer to the LICENSE file*

Define the strategy selections and account settings accepted by
``backtest_run``. Repeated selections can use consecutive seeds for
reproducible comparisons.
"""

from typing import Literal

from agi.backtest import Strategy
from pydantic import BaseModel, Field

from agi.engineer.strategies import create_strategy
from agi.engineer.strategies.catalog import ParameterValue


class StrategyRequest(BaseModel, extra="forbid", strict=True):
    """Select a catalog strategy and specify how many instances to run.

    Attributes
    ----------
    id : str
        Strategy ID returned by ``strategy_list``.
    parameters : dict[str, ParameterValue]
        Constructor arguments validated against the strategy's parameter
        schema. An empty mapping uses the constructor defaults.
    symbols : list[str] or None
        Nonempty selection of dataset symbols, or None to use all symbols.
    repetitions : int
        Number of independent instances, at least one. Defaults to one.
    seed : int or None
        Nonnegative first seed for a strategy that accepts ``seed``.
        Supply it here or in ``parameters`` once. Each repetition adds one
        to the starting seed. Omission leaves seeding to the strategy.
    """

    id: str
    parameters: dict[str, ParameterValue] = Field(default_factory=dict)
    symbols: list[str] | None = Field(default=None, min_length=1)
    repetitions: int = Field(default=1, ge=1)
    seed: int | None = Field(default=None, ge=0)

    def instances(self) -> list[Strategy | tuple[Strategy, list[str]]]:
        """Expand one request without sharing mutable strategy or random state.

        Returns
        -------
        list[Strategy | tuple[Strategy, list[str]]]
            Fresh strategies in repetition order, each paired with the
            requested symbols when an explicit selection was supplied.

        Raises
        ------
        ValueError
            If the seed is supplied twice or is not a nonnegative integer.
        """
        parameters = self.parameters.copy()
        if self.seed is not None and "seed" in parameters:
            raise ValueError("Specify seed once, either on the request or in parameters.")
        seed = parameters.get("seed", self.seed)
        if seed is not None and (type(seed) is not int or seed < 0):
            raise ValueError("Expected a nonnegative integer seed.")
        entries = []
        for index in range(self.repetitions):
            if seed is not None:
                parameters["seed"] = seed + index
            strategy = create_strategy(self.id, **parameters)
            entries.append(strategy if self.symbols is None else (strategy, self.symbols))
        return entries


class ExecutionConfig(BaseModel, extra="forbid", strict=True, allow_inf_nan=False):
    """Specify the account settings shared by all runs in an MCP batch.

    Attributes
    ----------
    initial_capital : float
        Positive starting balance for each account. Defaults to 10,000.
    fees : float
        Nonnegative fee rate as a fraction of trade value. Defaults to zero.
    slippage : float
        Nonnegative fractional price adjustment. Defaults to zero.
    apply_slippage : bool
        Whether to apply the slippage rate. Defaults to True.
    fill_timing : {"next_bar_open", "same_bar_close"}
        Execute orders at the next open by default or at the signal bar's close.
    periods_per_year : int or None
        Positive number of periods used to annualize metrics. None leaves
        annualization to the backtest engine.
    risk_free_rate : float
        Risk-free rate supplied to the engine for risk-adjusted metrics.
        Defaults to zero.
    """

    initial_capital: float = Field(default=10_000, gt=0)
    fees: float = Field(default=0.0, ge=0)
    slippage: float = Field(default=0.0, ge=0)
    apply_slippage: bool = True
    fill_timing: Literal["next_bar_open", "same_bar_close"] = "next_bar_open"
    periods_per_year: int | None = Field(default=None, gt=0)
    risk_free_rate: float = 0.0
