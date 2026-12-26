"""
Rolling Median of Closes or Log Returns
=======================================
*Created on 2026-12-22 by bari_is*
*Copyright (C) 2026*
*For COPYING and LICENSE details, please refer to the LICENSE file*

Calculate the trailing median of closing prices or their log returns.
The indicator exposes both the newest observation and the median so
strategies can compare them once the window is full.
"""

from collections import deque
from math import log, nan

import numpy as np


class Median:
    """Track the median of closes or log returns through the current bar.

    Attributes
    ----------
    latest : float
        Current close or log return. NaN until the first observation.
    value : float
        Rolling median, or NaN until the window is full. For an even window
        size, the median is the mean of the two middle observations in sorted order.
    """

    def __init__(self, period: int = 20, *, log_returns: bool = False) -> None:
        """Start with an empty observation window.

        Parameters
        ----------
        period : int, default 20
            Number of observations in the window.
        log_returns : bool, default False
            Use the natural logarithm of each close divided by the previous
            close. A full window then requires ``period + 1`` positive closes.

        Raises
        ------
        ValueError
            If ``period`` is less than one.
        """
        if period < 1:
            raise ValueError("period must be at least 1.")
        self._values: deque[float] = deque(maxlen=period)
        self._log_returns = log_returns
        self._previous_close: float | None = None
        self.latest = nan
        self.value = nan

    @property
    def initialized(self) -> bool:
        """Report whether the observation window is full.

        Returns
        -------
        bool
            True once the window contains ``period`` closes or log returns.
        """
        return len(self._values) == self._values.maxlen

    def update_bar(self, open: float, high: float, low: float, close: float) -> None:
        """Record the latest observation and update the median when ready.

        Parameters
        ----------
        open : float
            Opening price, unused by this indicator.
        high : float
            Highest price, unused by this indicator.
        low : float
            Lowest price, unused by this indicator.
        close : float
            Closing price. The first close in log-return mode establishes
            the baseline without adding a return to the window.

        Raises
        ------
        ValueError
            If the close is nonpositive in log-return mode.
        """
        if self._log_returns:
            if close <= 0:
                raise ValueError("Log returns require positive closing prices.")
            previous = self._previous_close
            self._previous_close = close
            if previous is None:
                return
            self.latest = log(close / previous)
        else:
            self.latest = close
        self._values.append(self.latest)
        if self.initialized:
            self.value = float(np.median(self._values))
