# Copyright (C) 2026 AGI Capital
"""
Monkey Test Statistics
======================
*Created on 2026-12-23 by bari_is*
*Copyright (C) 2026 AGI Capital*
*For COPYING and LICENSE details, please refer to the LICENSE file*

Expose the shared return statistics under their original Monkey test names.
"""

from .benchmark import ReturnBenchmark as MonkeyBenchmark
from .benchmark import ReturnComparison as MonkeyTestResult

__all__ = ["MonkeyBenchmark", "MonkeyTestResult"]
