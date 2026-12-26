# Copyright (C) 2026 AGI Capital
"""
Backtest Annualization
======================
*Created on 2026-12-23 by bari_is*
*Copyright (C) 2026 AGI Capital*
*For COPYING and LICENSE details, please refer to the LICENSE file*

Derive the annualization basis from validated bar timestamps and
compute annual growth for a calendar or trading period.
"""

from math import isfinite

import numpy as np
from agi.backtest import BacktestConfig
from numpy.typing import NDArray

DAY_NS = 86_400_000_000_000


def annualization_basis(timestamps: NDArray[np.int64], config: BacktestConfig) -> float | None:
    """Resolve the number of return periods per year for a batch.

    Parameters
    ----------
    timestamps : NDArray[np.int64]
        Chronological, distinct equity timestamps in nanoseconds.
    config : BacktestConfig
        An explicit period count overrides session and spacing inference.

    Returns
    -------
    float or None
        Annual period count, unavailable without a return interval.
    """
    if len(timestamps) < 2:
        return None
    if config.periods_per_year is not None and config.periods_per_year > 0:
        return config.periods_per_year

    # Match raptorbt's interval and weekend rules, which have no Python binding.
    spacing = float(np.median(np.diff(timestamps)))
    minutes = config.session_minutes
    if minutes is not None and minutes <= 0:
        return 365 * DAY_NS / spacing
    if spacing >= DAY_NS:
        days_per_year = 365
        if spacing < 1.5 * DAY_NS and len(timestamps) >= 6:
            weekdays = np.bincount(timestamps // DAY_NS % 7, minlength=7)
            quietest_pair = (weekdays + np.roll(weekdays, 1)).min()
            allowed = max(0.05 * len(timestamps), 1 if len(timestamps) >= 7 else 0)
            if quietest_pair <= allowed:
                days_per_year = 252
        return days_per_year * DAY_NS / spacing
    if minutes is not None:
        return 252 * max(1.0, minutes * 60_000_000_000 / spacing)
    days = (timestamps + (config.session_tz_offset_ns or 0)) // DAY_NS
    _, counts = np.unique(days, return_counts=True)
    return 252 * float(np.median(counts))


def compound_return_pct(growth: float, years: float) -> float | None:
    """Express compounded growth as an annual percentage.

    Parameters
    ----------
    growth : float
        Final equity divided by initial equity.
    years : float
        Elapsed calendar years or return intervals divided by periods per year.

    Returns
    -------
    float or None
        Annual growth in percent, or None for undefined or overflowing rates.
    """
    if years <= 0 or growth <= 0:
        return None
    try:
        rate = (growth ** (1 / years) - 1) * 100
    except OverflowError:
        return None
    return rate if isfinite(rate) else None
