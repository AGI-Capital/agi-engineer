# Copyright (C) 2026 AGI Capital
"""
Price Scaling Tests
===================
*Created on 2026-12-22 by bari_is*
*Copyright (C) 2026 AGI Capital*
*For COPYING and LICENSE details, please refer to the LICENSE file*

Verify that price transformations use the fitted training range and
reject requests made before fitting.
"""

import polars as pl
import pytest
from polars.testing import assert_frame_equal

from agi.engineer import MinMaxScaler, NotFittedError


def test_scaler_uses_training_range_on_new_prices() -> None:
    """Check that a new price above the training maximum scales above one."""
    scaler = MinMaxScaler(columns=["close"])
    scaler.fit(pl.DataFrame({"close": [10.0, 20.0]}))

    result = scaler.transform(pl.DataFrame({"close": [15.0, 30.0]}))

    assert_frame_equal(result, pl.DataFrame({"close": [0.5, 2.0]}))


def test_transform_requires_fitted_scaler() -> None:
    """Require a fitted training range before transforming prices."""
    scaler = MinMaxScaler(columns=["close"])
    with pytest.raises(NotFittedError):
        scaler.transform(pl.DataFrame({"close": [15.0]}))
