# Copyright (C) 2026 AGI Capital
"""
Public API Compatibility Tests
==============================
*Created on 2026-12-22 by bari_is*
*Copyright (C) 2026 AGI Capital*
*For COPYING and LICENSE details, please refer to the LICENSE file*

Verify that AGI Engineer re-exports the upstream ML4T objects and
reports the installed upstream version.
"""

import ml4t.engineer as ml4t

from agi import engineer


def test_public_api_reexports_ml4t_objects() -> None:
    """Check that each exported name resolves to the original ML4T object."""
    assert set(engineer.__all__) == set(ml4t.__all__)
    for name in ml4t.__all__:
        assert getattr(engineer, name) is getattr(ml4t, name), name


def test_wrapper_reports_upstream_version() -> None:
    """Check the upstream version independently of the AGI package version."""
    assert engineer.__ml4t_version__ == ml4t.__version__
