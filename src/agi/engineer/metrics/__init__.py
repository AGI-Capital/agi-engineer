# Copyright (C) 2026 AGI Capital
"""
Backtest Metrics
================
*Created on 2026-12-23 by bari_is*
*Copyright (C) 2026 AGI Capital*
*For COPYING and LICENSE details, please refer to the LICENSE file*

Expose strategy performance metrics and comparisons with simulated returns.
"""

from .benchmark import ReturnBenchmark, ReturnComparison
from .monkey import MonkeyBenchmark, MonkeyTestResult
from .strategy import StrategyMetrics
