# Copyright (C) 2026 AGI Capital
"""
Return Benchmark Statistics
===========================
*Created on 2026-12-23 by bari_is*
*Copyright (C) 2026 AGI Capital*
*For COPYING and LICENSE details, please refer to the LICENSE file*

Rank observed returns against a reusable sample of simulated returns.
"""

from bisect import bisect_left
from collections.abc import Sequence
from dataclasses import dataclass
from math import isfinite
from statistics import NormalDist, fmean, median, stdev


@dataclass(frozen=True)
class ReturnComparison:
    """Compare one strategy's net total return with a simulation distribution.

    Returns and sample standard deviation are in percentage points.
    The percentile is the percentage of simulations strictly below the
    observed return. Exceedances include ties. The one-sided Monte Carlo
    p-value is (exceedances + 1) / (simulations + 1).

    The Z-score measures distance from the mean in sample standard
    deviations. Sigma expresses the p-value as a Gaussian upper-tail
    quantile. It describes rarity under this benchmark only.
    """

    simulations: int
    strategy_return_pct: float
    mean_return_pct: float
    median_return_pct: float
    std_return_pct: float | None
    exceedances: int
    percentile: float
    z_score: float | None
    p_value: float
    sigma: float | None


class ReturnBenchmark:
    """Sort and summarize a sample once for comparisons with multiple strategies."""

    def __init__(self, returns_pct: Sequence[float]) -> None:
        """Build a benchmark from simulated net total returns.

        Parameters
        ----------
        returns_pct : Sequence[float]
            One percentage return per simulation.

        Raises
        ------
        ValueError
            If the sample is empty or contains a nonfinite return.
        """
        if not len(returns_pct):
            raise ValueError("Expected at least one simulated return.")
        if not all(isfinite(value) for value in returns_pct):
            raise ValueError("Expected finite simulated returns.")
        self._returns = sorted(returns_pct)
        self.mean_return_pct = fmean(self._returns)
        self.median_return_pct = median(self._returns)
        self.std_return_pct = stdev(self._returns) if len(self._returns) > 1 else None

    def compare(self, strategy_return_pct: float) -> ReturnComparison:
        """Count simulations that matched or exceeded one observed return.

        Parameters
        ----------
        strategy_return_pct : float
            Net total return in percent over the same trading period.

        Returns
        -------
        ReturnComparison
            The Z-score is unavailable for zero or undefined sample deviation.
            Sigma is unavailable when every simulation matched or beat the strategy.

        Raises
        ------
        ValueError
            If the observed return is nonfinite.
        """
        if not isfinite(strategy_return_pct):
            raise ValueError("Expected a finite strategy return.")
        n = len(self._returns)
        below = bisect_left(self._returns, strategy_return_pct)
        exceedances = n - below
        p_value = (exceedances + 1) / (n + 1)
        deviation = self.std_return_pct
        return ReturnComparison(
            simulations=n,
            strategy_return_pct=strategy_return_pct,
            mean_return_pct=self.mean_return_pct,
            median_return_pct=self.median_return_pct,
            std_return_pct=deviation,
            exceedances=exceedances,
            percentile=100 * below / n,
            z_score=(strategy_return_pct - self.mean_return_pct) / deviation if deviation else None,
            p_value=p_value,
            sigma=-NormalDist().inv_cdf(p_value) if p_value < 1 else None,
        )
