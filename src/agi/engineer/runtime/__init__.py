"""
Strategy Execution
==================
*Created on 2026-12-23 by bari_is*
*Copyright (C) 2026*
*For COPYING and LICENSE details, please refer to the LICENSE file*

Expose the batch execution function and the per-strategy result type
for backtests that share market data.
"""

from agi.engineer.metrics import StrategyMetrics

from .executor import execute_strategies
from .results import StrategyRun
