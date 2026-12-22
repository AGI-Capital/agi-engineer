# Copyright (C) 2026 AGI Capital

import ml4t.engineer as ml4t

from agi import engineer


def test_public_api_reexports_ml4t_objects() -> None:
    assert set(engineer.__all__) == set(ml4t.__all__)
    for name in ml4t.__all__:
        assert getattr(engineer, name) is getattr(ml4t, name), name


def test_wrapper_reports_upstream_version() -> None:
    assert engineer.__ml4t_version__ == ml4t.__version__
