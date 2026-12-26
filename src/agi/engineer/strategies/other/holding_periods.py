# Copyright (C) 2026 AGI Capital
"""
Random Trade Timing
===================
*Created on 2026-12-23 by bari_is*
*Copyright (C) 2026 AGI Capital*
*For COPYING and LICENSE details, please refer to the LICENSE file*

Place observed holding periods at random non-overlapping times per symbol.
"""

from dataclasses import dataclass
from itertools import groupby
from operator import attrgetter
from random import Random

from agi.backtest import BacktestConfig
from raptorbt import Trade


@dataclass(frozen=True, order=True)
class Holding:
    """Describe one position independently of its entry date and profit."""

    symbol: str
    direction: int
    bars: int
    terminal_exit: str


def trade_holdings(trades: list[Trade], *, direction: int | None = None) -> tuple[Holding, ...]:
    """Extract the holding periods used by the engine's average.

    Parameters
    ----------
    trades : list[Trade]
        Executed trades including positions marked at the end of the run.
    direction : int or None, default None
        Force long (1) or short (-1) for a one-sided benchmark.

    Returns
    -------
    tuple[Holding, ...]
        Positions sorted by symbol and characteristics, independent of order.
    """
    return tuple(
        sorted(
            Holding(
                trade.symbol,
                trade.direction if direction is None else direction,
                trade.exit_idx - trade.entry_idx,
                trade.exit_reason if trade.exit_reason in {"EndOfData", "WindowEnd"} else "",
            )
            for trade in trades
        )
    )


def random_actions(holdings: tuple[Holding, ...], *, bar_count: int, config: BacktestConfig, rng: Random) -> dict[tuple[str, int], int]:
    """Place trades on non-overlapping bars before seeing any prices.

    Parameters
    ----------
    holdings : tuple[Holding, ...]
        Sorted positions from ``trade_holdings``.
    bar_count : int
        Number of bars per symbol in the shared history.
    config : BacktestConfig
        Determines which signal bars can produce fills.
    rng : Random
        Generator for trade order and placement.

    Returns
    -------
    dict[tuple[str, int], int]
        Long (1), short (-1) or close (0) signals by symbol and bar.

    Raises
    ------
    ValueError
        If single-position market orders cannot reproduce the holdings.
    """
    next_open = config.fill_timing == "next_bar_open" or (config.fill_timing is None and not config.upon_bar_close)
    actions: dict[tuple[str, int], int] = {}
    for symbol, group in groupby(holdings, key=attrgetter("symbol")):
        available = bar_count - int(next_open)
        closed = []
        terminal = []
        for holding in group:
            if holding.terminal_exit:
                terminal.append(holding)
            else:
                closed.append(holding)
        if len(terminal) > 1 or any(holding.bars < 1 for holding in closed):
            raise ValueError(f"{symbol} requires at least one bar per closed trade and at most one position at the end.")
        if terminal:
            # The engine marks or liquidates the remaining position at the final bar.
            available -= terminal[0].bars + 1
            actions[symbol, available] = terminal[0].direction

        # Compress each round trip to its entry, sample distinct slots
        # uniformly, then expand each slot by the duration of its trade.
        slots = available - sum(holding.bars for holding in closed)
        if slots < len(closed):
            raise ValueError(f"{symbol} has too few bars for non-overlapping trades with these holding periods.")
        rng.shuffle(closed)
        starts = sorted(rng.sample(range(slots), len(closed)))
        offset = 0
        for start, holding in zip(starts, closed, strict=True):
            actions[symbol, start + offset] = holding.direction
            offset += holding.bars
            actions[symbol, start + offset] = 0
    return actions
