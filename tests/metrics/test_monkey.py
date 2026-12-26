# Copyright (C) 2026 AGI Capital
"""
Monkey Comparison Tests
=======================
*Created on 2026-12-23 by bari_is*
*Copyright (C) 2026 AGI Capital*
*For COPYING and LICENSE details, please refer to the LICENSE file*

Check one-sided ranks, ties and finite simulation limits.
"""

from math import nan

import pytest

from agi.engineer.metrics import MonkeyBenchmark


def test_ties_count_against_the_strategy() -> None:
    """Distinguish a raw Z-score from the Gaussian equivalent of the rank."""
    benchmark = MonkeyBenchmark([7, 2, 1, 2])
    result = benchmark.compare(strategy_return_pct=2)
    assert result.simulations == 4
    assert result.strategy_return_pct == 2
    assert result.mean_return_pct == 3
    assert result.median_return_pct == 2
    assert result.std_return_pct == pytest.approx(2.7080128015)
    assert result.exceedances == 3
    assert result.percentile == 25
    assert result.z_score == pytest.approx(-0.369274473)
    assert result.p_value == pytest.approx(0.8)
    assert result.sigma == pytest.approx(-0.841621234)


def test_no_exceedances_and_flat_benchmark() -> None:
    """Keep the one-sided probability positive even for a perfect rank."""
    benchmark = MonkeyBenchmark([0.0] * 100)
    best = benchmark.compare(1)
    assert best.exceedances == 0
    assert best.percentile == 100
    assert best.p_value == pytest.approx(1 / 101)
    assert best.sigma == pytest.approx(2.330078923)
    assert best.std_return_pct == 0
    assert best.z_score is None

    tied = benchmark.compare(0)
    assert tied.exceedances == 100
    assert tied.percentile == 0
    assert tied.p_value == 1
    assert tied.sigma is None


def test_invalid_returns_cannot_earn_a_rank() -> None:
    """Reject missing samples and nonfinite returns before ranking."""
    with pytest.raises(ValueError, match="at least one"):
        MonkeyBenchmark([])
    with pytest.raises(ValueError, match="finite"):
        MonkeyBenchmark([0, nan])
    with pytest.raises(ValueError, match="finite"):
        MonkeyBenchmark([0, 1]).compare(nan)
