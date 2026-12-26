"""
Monkey Test
===========
*Created on 2026-12-22 by bari_is*
*Copyright (C) 2026*
*For COPYING and LICENSE details, please refer to the LICENSE file*

Generate random entries and exits for a trading baseline. Repeating the
backtest with different seeds shows how often random trades match a
strategy's results under the same conditions.
"""

from __future__ import annotations

import random
import secrets
from typing import Self

from agi.backtest import BacktestConfig, Strategy, StrategyContext

from .holding_periods import Holding, random_actions


class Monkey(Strategy):
    """Trade randomly on each bar or follow a randomized holding schedule.

    Use ``Monkey()`` for independent entry and exit decisions or
    ``Monkey.from_holdings()`` to preserve observed trade durations.

    Attributes
    ----------
    entries : bool
        Whether the strategy can open positions at random.
    exits : bool
        Whether the strategy can close positions at random.
    long : bool
        Whether long entries are allowed.
    short : bool
        Whether short entries are allowed.
    seed : int
        Seed used by this instance, including when generated automatically.
    rng : random.Random
        Random number generator dedicated to this strategy instance.
    """

    def __init__(self, *, entries: bool = True, exits: bool = True, long: bool = True, short: bool = True, seed: int | None = None) -> None:
        """Select which random actions and trade directions to allow.

        Parameters
        ----------
        entries : bool, default True
            If disabled, the strategy stays flat when started without a position.
        exits : bool, default True
            If disabled, the strategy never requests a close.
        long : bool, default True
            Allow long entries.
        short : bool, default True
            Allow short entries.
        seed : int or None, default None
            Replay this random sequence or generate a fresh seed when omitted.

        Raises
        ------
        AssertionError
            If both actions or both directions are disabled.
        """
        super().__init__()
        if not entries and not exits:
            raise AssertionError("You need to determine if the entries AND/OR the exits are random. Both are False now.")

        if not long and not short:
            raise AssertionError("You need to allow Long AND/OR Short position for this strategy. Both legs are False.")

        self.entries = entries
        self.exits = exits

        self.long = long
        self.short = short
        self.seed = secrets.randbits(32) if seed is None else seed
        self.rng = random.Random(self.seed)
        self._actions: dict[tuple[str, int], int] | None = None

    @classmethod
    def from_holdings(cls, *, holdings: tuple[Holding, ...], bar_count: int, config: BacktestConfig, seed: int | None = None) -> Self:
        """Randomize entry times while preserving each trade's side and duration.

        Parameters
        ----------
        holdings : tuple[Holding, ...]
            Positions from ``trade_holdings(run.result.trades())``. An empty
            tuple keeps the account flat.
        bar_count : int
            Number of bars per symbol in the original run.
        config : BacktestConfig
            Execution settings used for the simulation.
        seed : int or None, default None
            Replay a schedule or draw a fresh seed when omitted.

        Returns
        -------
        Self
            A Monkey with fixed order times for the supplied history.
        """
        monkey = cls(seed=seed)
        monkey._actions = random_actions(holdings, bar_count=bar_count, config=config, rng=monkey.rng)
        return monkey

    def fresh_instance(self) -> Self:
        """Create an independent account with the same seed and optional schedule.

        Returns
        -------
        Self
            A new Monkey that repeats the original trading decisions on
            the same bar indices when a holding schedule was supplied.
        """
        monkey: Self = type(self)(entries=self.entries, exits=self.exits, long=self.long, short=self.short, seed=self.seed)
        if self._actions is not None:
            monkey._actions = self._actions.copy()
        return monkey

    def on_start(self, _ctx: StrategyContext) -> None:
        """Restart this strategy's random sequence for each execution.

        Parameters
        ----------
        _ctx : StrategyContext
            Runner context. Reseeding is independent of the current account and bars.
        """
        self.rng.seed(self.seed)

    def on_bar(self, ctx: StrategyContext) -> None:
        """Execute a scheduled order or draw a random action on this bar.

        Without a schedule, each enabled action has a 50% chance per
        eligible bar. Both modes use ``size_frac=0.5`` for entries.

        Parameters
        ----------
        ctx : StrategyContext
            Backtest context providing the current position state.
        """
        if self._actions is not None:
            action = self._actions.get((ctx.symbol, ctx.idx))
        elif ctx.is_flat:
            if not self.entries or self.rng.random() >= 0.5:
                return
            action = 1 if self.long and (not self.short or self.rng.random() < 0.5) else -1
        elif self.exits and self.rng.random() < 0.5:
            action = 0
        else:
            return

        if action == 1:
            self.enter_long(size_frac=0.5)
        elif action == -1:
            self.enter_short(size_frac=0.5)
        elif action == 0:
            self.close_position()
